# FEAT-001: use cases событий, участников и справочника видов спорта.

from dataclasses import asdict, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.application.dtos import (
    CreateEventCommand,
    EventDTO,
    EventFilters,
    EventPageDTO,
    EventParticipantDTO,
    EventParticipantPageDTO,
    JoinEventResult,
    ListEventsQuery,
    ParticipationDTO,
    UpdateEventCommand,
)
from app.application.fingerprint import filters_fingerprint
from app.application.observability import Logger, Tracer
from app.application.pagination import (
    decode_event_cursor,
    decode_participant_cursor,
    encode_event_cursor,
    encode_participant_cursor,
)
from app.application.ports import (
    CommunityRepository,
    EventRepository,
    NotificationRepository,
    SportTypeRepository,
    UnitOfWork,
    UserRepository,
)
from app.core.exceptions import DomainError, InfraError
from app.core.geo import haversine_km
from app.core.time import now_utc
from app.core.validation import sanitize_string
from app.domain.entities import (
    Event,
    EventParticipant,
    EventSortField,
    Notification,
    NotificationKind,
    ParticipantStatus,
)

_REQUIRED_EVENT_FIELDS = (
    "name",
    "description",
    "sport_type_id",
    "access_type",
    "starts_at",
    "ends_at",
    "address",
    "latitude",
    "longitude",
)

_EVENT_NOTIFICATION_FIELDS = (
    "name",
    "description",
    "sport_type_id",
    "access_type",
    "starts_at",
    "ends_at",
    "time_zone",
    "place_name",
    "address",
    "latitude",
    "longitude",
    "equipment",
    "restrictions",
    "max_participants",
)


def _validation_error(field: str, message: str, *, location: str = "body") -> DomainError:
    return DomainError(
        "VALIDATION_ERROR",
        "Ошибка валидации данных",
        422,
        {"errors": [{"loc": [location, field], "msg": message}]},
    )


def _require_utc(value: datetime, field: str, *, location: str = "body") -> datetime:
    if value.tzinfo is None:
        raise _validation_error(
            field,
            "Дата и время должны содержать часовой пояс",
            location=location,
        )
    return value.astimezone(UTC)


def _sanitize_required(value: str, field: str, max_length: int) -> str:
    cleaned = sanitize_string(value, max_length)
    if not cleaned:
        raise _validation_error(field, "Поле не должно быть пустым")
    return cleaned


def _sanitize_optional(value: str | None, max_length: int) -> str | None:
    if value is None:
        return None
    cleaned = sanitize_string(value, max_length)
    return cleaned or None


def _validate_time_zone(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = sanitize_string(value, 64)
    if not cleaned:
        raise DomainError(
            "INVALID_TIME_ZONE",
            "Некорректный часовой пояс",
            422,
            {"field": "time_zone"},
        )
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise DomainError(
            "INVALID_TIME_ZONE",
            "Некорректный часовой пояс",
            422,
            {"field": "time_zone"},
        ) from exc
    return cleaned


def _validate_time_range(
    starts_at: datetime,
    ends_at: datetime,
    *,
    location: str = "body",
    start_field: str = "starts_at",
    end_field: str = "ends_at",
) -> None:
    if starts_at >= ends_at:
        raise _validation_error(
            end_field,
            f"{end_field} должно быть больше {start_field}",
            location=location,
        )


def _validate_max_participants(value: int | None) -> int | None:
    if value is not None and not 1 <= value <= 10000:
        raise _validation_error("max_participants", "Допустимое значение: 1–10000")
    return value


def _validate_latitude(value: float) -> float:
    if not -90 <= value <= 90:
        raise _validation_error("latitude", "Допустимое значение: -90–90")
    return value


def _validate_longitude(value: float) -> float:
    if not -180 <= value <= 180:
        raise _validation_error("longitude", "Допустимое значение: -180–180")
    return value


def _validate_limit(limit: int) -> None:
    if not 1 <= limit <= 100:
        raise _validation_error("limit", "Допустимое значение: 1–100", location="query")


async def _ensure_active_sport_type(
    sport_types: SportTypeRepository,
    sport_type_id: UUID,
) -> None:
    sport_type = await sport_types.get_by_id(sport_type_id)
    if sport_type is None or not sport_type.is_active:
        raise DomainError(
            "SPORT_TYPE_NOT_FOUND",
            "Вид спорта не найден или отключён",
            404,
            {"field": "sport_type_id"},
        )


def _validate_event_filters(filters: EventFilters) -> EventFilters:
    q = None
    if filters.q is not None:
        q = sanitize_string(filters.q, 100) or None

    time_from = (
        _require_utc(filters.time_from, "time_from", location="query")
        if filters.time_from is not None
        else None
    )
    time_to = (
        _require_utc(filters.time_to, "time_to", location="query")
        if filters.time_to is not None
        else None
    )
    if time_from is not None and time_to is not None:
        _validate_time_range(
            time_from,
            time_to,
            location="query",
            start_field="time_from",
            end_field="time_to",
        )

    circle_values = (filters.latitude, filters.longitude, filters.radius_km)
    bbox_values = (
        filters.min_latitude,
        filters.min_longitude,
        filters.max_latitude,
        filters.max_longitude,
    )
    has_circle = any(value is not None for value in circle_values)
    has_bbox = any(value is not None for value in bbox_values)
    if has_circle and not all(value is not None for value in circle_values):
        raise _validation_error(
            "latitude",
            "latitude, longitude и radius_km задаются вместе",
            location="query",
        )
    if has_bbox and not all(value is not None for value in bbox_values):
        raise _validation_error(
            "min_latitude",
            "Границы bbox задаются вместе",
            location="query",
        )
    if has_circle and has_bbox:
        raise _validation_error(
            "min_latitude",
            "Геофильтр circle и bbox нельзя задавать одновременно",
            location="query",
        )
    latitude = _validate_latitude(filters.latitude) if filters.latitude is not None else None
    longitude = _validate_longitude(filters.longitude) if filters.longitude is not None else None
    if filters.radius_km is not None and not 0.1 <= filters.radius_km <= 500:
        raise _validation_error(
            "radius_km",
            "Допустимое значение: 0.1–500",
            location="query",
        )
    min_latitude = (
        _validate_latitude(filters.min_latitude) if filters.min_latitude is not None else None
    )
    max_latitude = (
        _validate_latitude(filters.max_latitude) if filters.max_latitude is not None else None
    )
    min_longitude = (
        _validate_longitude(filters.min_longitude) if filters.min_longitude is not None else None
    )
    max_longitude = (
        _validate_longitude(filters.max_longitude) if filters.max_longitude is not None else None
    )
    if min_latitude is not None and max_latitude is not None and min_latitude >= max_latitude:
        raise _validation_error(
            "max_latitude",
            "max_latitude должен быть больше min_latitude",
            location="query",
        )
    if min_longitude is not None and max_longitude is not None and min_longitude >= max_longitude:
        raise _validation_error(
            "max_longitude",
            "max_longitude должен быть больше min_longitude",
            location="query",
        )

    return replace(
        filters,
        q=q,
        time_from=time_from,
        time_to=time_to,
        latitude=latitude,
        longitude=longitude,
        min_latitude=min_latitude,
        min_longitude=min_longitude,
        max_latitude=max_latitude,
        max_longitude=max_longitude,
    )


def _event_details_or_error(details: EventDTO | None) -> EventDTO:
    if details is None:
        raise InfraError(details={"event": "missing_after_write"})
    return details


class CreateEventUseCase:
    def __init__(
        self,
        events: EventRepository,
        sport_types: SportTypeRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
        communities: CommunityRepository | None = None,
    ) -> None:
        self._events = events
        self._sport_types = sport_types
        self._uow = uow
        self._logger = logger
        self._tracer = tracer
        self._communities = communities

    async def execute(self, user_id: UUID, cmd: CreateEventCommand) -> EventDTO:
        self._logger.info("create_event.entering", user_id=str(user_id))
        with self._tracer.start_as_current_span("use_case.create_event"):
            async with self._uow.transaction():
                result = await self._execute(user_id, cmd)
        self._logger.info(
            "create_event.completed",
            user_id=str(user_id),
            event_id=str(result.id),
        )
        return result

    async def _execute(self, user_id: UUID, cmd: CreateEventCommand) -> EventDTO:
        await _ensure_active_sport_type(self._sport_types, cmd.sport_type_id)
        starts_at = _require_utc(cmd.starts_at, "starts_at")
        ends_at = _require_utc(cmd.ends_at, "ends_at")
        _validate_time_range(starts_at, ends_at)
        if cmd.community_id is not None and self._communities is None:
            raise InfraError(details={"community": "repository_missing"})
        if cmd.community_id is not None and self._communities is not None:
            community = await self._communities.get_for_update(cmd.community_id)
            if community is None:
                raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
            member = await self._communities.get_member(cmd.community_id, user_id)
            if member is None:
                raise DomainError(
                    "FORBIDDEN",
                    "Создавать событие сообщества может только его участник",
                    403,
                )

        now = now_utc()
        event = Event(
            id=uuid4(),
            author_id=user_id,
            name=_sanitize_required(cmd.name, "name", 150),
            description=_sanitize_required(cmd.description, "description", 2000),
            sport_type_id=cmd.sport_type_id,
            access_type=cmd.access_type,
            starts_at=starts_at,
            ends_at=ends_at,
            time_zone=_validate_time_zone(cmd.time_zone),
            place_name=_sanitize_optional(cmd.place_name, 200),
            address=_sanitize_required(cmd.address, "address", 500),
            latitude=_validate_latitude(cmd.latitude),
            longitude=_validate_longitude(cmd.longitude),
            equipment=_sanitize_optional(cmd.equipment, 1000),
            restrictions=_sanitize_optional(cmd.restrictions, 1000),
            max_participants=_validate_max_participants(cmd.max_participants),
            community_id=cmd.community_id,
            created_at=now,
            updated_at=now,
        )
        await self._events.add(event)
        return _event_details_or_error(await self._events.get_details(event.id))


class GetEventUseCase:
    def __init__(self, events: EventRepository, logger: Logger, tracer: Tracer) -> None:
        self._events = events
        self._logger = logger
        self._tracer = tracer

    async def execute(self, event_id: UUID) -> EventDTO:
        self._logger.info("get_event.entering", event_id=str(event_id))
        with self._tracer.start_as_current_span("use_case.get_event"):
            details = await self._events.get_details(event_id)
        if details is None:
            raise DomainError("EVENT_NOT_FOUND", "Событие не найдено", 404)
        self._logger.info("get_event.completed", event_id=str(event_id))
        return details


class ListEventsUseCase:
    def __init__(self, events: EventRepository, logger: Logger, tracer: Tracer) -> None:
        self._events = events
        self._logger = logger
        self._tracer = tracer

    async def execute(self, query: ListEventsQuery) -> EventPageDTO:
        has_time_filter = query.filters.time_from is not None or query.filters.time_to is not None
        has_bbox_filter = query.filters.min_latitude is not None
        self._logger.info(
            "list_events.entering",
            limit=query.limit,
            sort=query.sort.value,
            order=query.order.value,
            has_time_filter=has_time_filter,
            has_geo_filter=query.filters.latitude is not None or has_bbox_filter,
            has_bbox_filter=has_bbox_filter,
        )
        with self._tracer.start_as_current_span("use_case.list_events"):
            result = await self._execute(query)
        self._logger.info(
            "list_events.completed",
            limit=query.limit,
            result_count=len(result.items),
            has_more=result.has_more,
        )
        return result

    async def _execute(self, query: ListEventsQuery) -> EventPageDTO:
        _validate_limit(query.limit)
        filters = _validate_event_filters(query.filters)
        filters_hash = filters_fingerprint(asdict(filters))
        if filters.time_from is None and filters.time_to is None:
            filters = replace(filters, time_from=now_utc())
        after = decode_event_cursor(query.cursor) if query.cursor is not None else None
        if after is not None and (
            after.sort != query.sort
            or after.order != query.order
            or after.filters_hash != filters_hash
        ):
            raise DomainError("INVALID_CURSOR", "Неверный курсор", 400)
        rows = await self._events.list_events(
            filters,
            after=after,
            limit=query.limit + 1,
            sort=query.sort,
            order=query.order,
        )
        has_more = len(rows) > query.limit
        items = rows[: query.limit]
        if has_more and items:
            last = items[-1]
            key = last.created_at if query.sort == EventSortField.CREATED_AT else last.starts_at
            next_cursor: str | None = encode_event_cursor(
                query.sort,
                query.order,
                key,
                last.id,
                filters_hash,
            )
        else:
            next_cursor = None
        if filters.latitude is not None and filters.longitude is not None:
            items = [
                replace(
                    item,
                    distance_km=haversine_km(
                        filters.latitude,
                        filters.longitude,
                        item.latitude,
                        item.longitude,
                    ),
                )
                for item in items
            ]
        return EventPageDTO(items=items, next_cursor=next_cursor, has_more=has_more)


class UpdateEventUseCase:
    def __init__(
        self,
        events: EventRepository,
        sport_types: SportTypeRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
        notifications: NotificationRepository | None = None,
    ) -> None:
        self._events = events
        self._sport_types = sport_types
        self._uow = uow
        self._logger = logger
        self._tracer = tracer
        self._notifications = notifications

    async def execute(
        self,
        user_id: UUID,
        event_id: UUID,
        cmd: UpdateEventCommand,
    ) -> EventDTO:
        self._logger.info(
            "update_event.entering",
            user_id=str(user_id),
            event_id=str(event_id),
            changed_fields=sorted(cmd.fields_set),
        )
        with self._tracer.start_as_current_span("use_case.update_event"):
            async with self._uow.transaction():
                result = await self._execute(user_id, event_id, cmd)
        self._logger.info(
            "update_event.completed",
            user_id=str(user_id),
            event_id=str(event_id),
        )
        return result

    async def _execute(
        self,
        user_id: UUID,
        event_id: UUID,
        cmd: UpdateEventCommand,
    ) -> EventDTO:
        event = await self._events.get_for_update(event_id)
        if event is None:
            raise DomainError("EVENT_NOT_FOUND", "Событие не найдено", 404)
        if event.author_id != user_id:
            raise DomainError("FORBIDDEN", "Изменять событие может только автор", 403)
        if not cmd.fields_set:
            return _event_details_or_error(await self._events.get_details(event_id))

        for field in _REQUIRED_EVENT_FIELDS:
            if field in cmd.fields_set and getattr(cmd, field) is None:
                raise _validation_error(field, "Поле обязательно")

        new_name = event.name
        if "name" in cmd.fields_set:
            if cmd.name is None:
                raise _validation_error("name", "Поле обязательно")
            new_name = _sanitize_required(cmd.name, "name", 150)

        new_description = event.description
        if "description" in cmd.fields_set:
            if cmd.description is None:
                raise _validation_error("description", "Поле обязательно")
            new_description = _sanitize_required(cmd.description, "description", 2000)

        new_sport_type_id = event.sport_type_id
        if "sport_type_id" in cmd.fields_set:
            if cmd.sport_type_id is None:
                raise _validation_error("sport_type_id", "Поле обязательно")
            new_sport_type_id = cmd.sport_type_id
            await _ensure_active_sport_type(self._sport_types, new_sport_type_id)

        new_access_type = event.access_type
        if "access_type" in cmd.fields_set:
            if cmd.access_type is None:
                raise _validation_error("access_type", "Поле обязательно")
            new_access_type = cmd.access_type

        new_starts_at = event.starts_at
        if "starts_at" in cmd.fields_set:
            if cmd.starts_at is None:
                raise _validation_error("starts_at", "Поле обязательно")
            new_starts_at = _require_utc(cmd.starts_at, "starts_at")

        new_ends_at = event.ends_at
        if "ends_at" in cmd.fields_set:
            if cmd.ends_at is None:
                raise _validation_error("ends_at", "Поле обязательно")
            new_ends_at = _require_utc(cmd.ends_at, "ends_at")
        _validate_time_range(new_starts_at, new_ends_at)

        new_address = event.address
        if "address" in cmd.fields_set:
            if cmd.address is None:
                raise _validation_error("address", "Поле обязательно")
            new_address = _sanitize_required(cmd.address, "address", 500)

        new_latitude = event.latitude
        if "latitude" in cmd.fields_set:
            if cmd.latitude is None:
                raise _validation_error("latitude", "Поле обязательно")
            new_latitude = _validate_latitude(cmd.latitude)

        new_longitude = event.longitude
        if "longitude" in cmd.fields_set:
            if cmd.longitude is None:
                raise _validation_error("longitude", "Поле обязательно")
            new_longitude = _validate_longitude(cmd.longitude)

        new_time_zone = event.time_zone
        if "time_zone" in cmd.fields_set:
            new_time_zone = _validate_time_zone(cmd.time_zone)

        new_place_name = event.place_name
        if "place_name" in cmd.fields_set:
            new_place_name = _sanitize_optional(cmd.place_name, 200)

        new_equipment = event.equipment
        if "equipment" in cmd.fields_set:
            new_equipment = _sanitize_optional(cmd.equipment, 1000)

        new_restrictions = event.restrictions
        if "restrictions" in cmd.fields_set:
            new_restrictions = _sanitize_optional(cmd.restrictions, 1000)

        new_max_participants = event.max_participants
        if "max_participants" in cmd.fields_set:
            new_max_participants = _validate_max_participants(cmd.max_participants)

        updated = replace(
            event,
            name=new_name,
            description=new_description,
            sport_type_id=new_sport_type_id,
            access_type=new_access_type,
            starts_at=new_starts_at,
            ends_at=new_ends_at,
            time_zone=new_time_zone,
            place_name=new_place_name,
            address=new_address,
            latitude=new_latitude,
            longitude=new_longitude,
            equipment=new_equipment,
            restrictions=new_restrictions,
            max_participants=new_max_participants,
            updated_at=now_utc(),
        )
        if new_max_participants is not None and "max_participants" in cmd.fields_set:
            count = await self._events.count_active_participants(event_id)
            if count > new_max_participants:
                raise DomainError(
                    "EVENT_CAPACITY_CONFLICT",
                    "Максимум меньше числа активных участников",
                    409,
                    {"participants_count": count},
                )
        changed_fields = [
            field
            for field in _EVENT_NOTIFICATION_FIELDS
            if getattr(event, field) != getattr(updated, field)
        ]
        await self._events.save(updated)
        if changed_fields and self._notifications is not None:
            recipient_ids = await self._events.list_active_participant_user_ids(
                event_id,
                exclude_user_id=user_id,
            )
            created_at = now_utc()
            for recipient_id in recipient_ids:
                await self._notifications.add(
                    Notification(
                        id=uuid4(),
                        user_id=recipient_id,
                        kind=NotificationKind.EVENT_UPDATED,
                        event_id=event_id,
                        payload={"changed_fields": changed_fields},
                        dedup_key=None,
                        read_at=None,
                        created_at=created_at,
                    )
                )
        return _event_details_or_error(await self._events.get_details(event_id))


class DeleteEventUseCase:
    def __init__(
        self,
        events: EventRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._events = events
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, event_id: UUID) -> None:
        self._logger.info(
            "delete_event.entering",
            user_id=str(user_id),
            event_id=str(event_id),
        )
        with self._tracer.start_as_current_span("use_case.delete_event"):
            async with self._uow.transaction():
                event = await self._events.get_for_update(event_id)
                if event is None:
                    raise DomainError("EVENT_NOT_FOUND", "Событие не найдено", 404)
                if event.author_id != user_id:
                    raise DomainError("FORBIDDEN", "Удалять событие может только автор", 403)
                await self._events.delete(event_id)
        self._logger.info(
            "delete_event.completed",
            user_id=str(user_id),
            event_id=str(event_id),
        )


class JoinEventUseCase:
    def __init__(
        self,
        events: EventRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
        notifications: NotificationRepository | None = None,
        users: UserRepository | None = None,
    ) -> None:
        self._events = events
        self._uow = uow
        self._logger = logger
        self._tracer = tracer
        self._notifications = notifications
        self._users = users

    async def execute(self, user_id: UUID, event_id: UUID) -> JoinEventResult:
        self._logger.info(
            "join_event.entering",
            user_id=str(user_id),
            event_id=str(event_id),
        )
        with self._tracer.start_as_current_span("use_case.join_event"):
            async with self._uow.transaction():
                result = await self._execute(user_id, event_id)
        self._logger.info(
            "join_event.completed",
            user_id=str(user_id),
            event_id=str(event_id),
            participants_count=result.participation.participants_count,
        )
        return result

    async def _execute(self, user_id: UUID, event_id: UUID) -> JoinEventResult:
        event = await self._events.get_for_update(event_id)
        if event is None:
            raise DomainError("EVENT_NOT_FOUND", "Событие не найдено", 404)
        participant = await self._events.get_participant(event_id, user_id)
        if participant is not None and participant.status == ParticipantStatus.GOING:
            count = await self._events.count_active_participants(event_id)
            return JoinEventResult(
                participation=ParticipationDTO(
                    event_id=event_id,
                    user_id=user_id,
                    status=ParticipantStatus.GOING,
                    participants_count=count,
                    created_at=participant.created_at,
                    updated_at=participant.updated_at,
                ),
                created=False,
            )

        now = now_utc()
        if event.ends_at <= now:
            raise DomainError("EVENT_ENDED", "Событие уже завершено", 409)
        count = await self._events.count_active_participants(event_id)
        if event.max_participants is not None and count >= event.max_participants:
            raise DomainError(
                "EVENT_FULL",
                "Достигнут максимум участников",
                409,
                {"max_participants": event.max_participants},
            )

        transitioned = participant is None or participant.status == ParticipantStatus.CANCELLED
        created = participant is None
        if participant is None:
            participant = EventParticipant(
                id=uuid4(),
                event_id=event_id,
                user_id=user_id,
                status=ParticipantStatus.GOING,
                created_at=now,
                updated_at=now,
            )
        else:
            participant = replace(
                participant,
                status=ParticipantStatus.GOING,
                updated_at=now,
            )
        await self._events.save_participant(participant)
        if (
            transitioned
            and self._notifications is not None
            and self._users is not None
            and event.author_id != user_id
        ):
            author = await self._users.get_by_id(event.author_id)
            if author is not None and author.is_active:
                await self._notifications.add(
                    Notification(
                        id=uuid4(),
                        user_id=event.author_id,
                        kind=NotificationKind.PARTICIPANT_JOINED,
                        event_id=event_id,
                        payload={"participant_user_id": str(user_id)},
                        dedup_key=(
                            f"participant_join:{event_id}:{user_id}:"
                            f"{participant.updated_at.isoformat()}"
                        ),
                        read_at=None,
                        created_at=now,
                    )
                )
        return JoinEventResult(
            participation=ParticipationDTO(
                event_id=event_id,
                user_id=user_id,
                status=ParticipantStatus.GOING,
                participants_count=count + 1,
                created_at=participant.created_at,
                updated_at=participant.updated_at,
            ),
            created=created,
        )


class LeaveEventUseCase:
    def __init__(
        self,
        events: EventRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._events = events
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, event_id: UUID) -> ParticipationDTO:
        self._logger.info(
            "leave_event.entering",
            user_id=str(user_id),
            event_id=str(event_id),
        )
        with self._tracer.start_as_current_span("use_case.leave_event"):
            async with self._uow.transaction():
                result = await self._execute(user_id, event_id)
        self._logger.info(
            "leave_event.completed",
            user_id=str(user_id),
            event_id=str(event_id),
            participants_count=result.participants_count,
        )
        return result

    async def _execute(self, user_id: UUID, event_id: UUID) -> ParticipationDTO:
        event = await self._events.get_for_update(event_id)
        if event is None:
            raise DomainError("EVENT_NOT_FOUND", "Событие не найдено", 404)
        now = now_utc()
        if event.ends_at <= now:
            raise DomainError("EVENT_ENDED", "Событие уже завершено", 409)
        participant = await self._events.get_participant(event_id, user_id)
        if participant is None or participant.status != ParticipantStatus.GOING:
            raise DomainError("PARTICIPATION_NOT_FOUND", "Активный отклик не найден", 404)
        count = await self._events.count_active_participants(event_id)
        cancelled = replace(
            participant,
            status=ParticipantStatus.CANCELLED,
            updated_at=now,
        )
        await self._events.save_participant(cancelled)
        return ParticipationDTO(
            event_id=event_id,
            user_id=user_id,
            status=ParticipantStatus.CANCELLED,
            participants_count=max(0, count - 1),
            created_at=participant.created_at,
            updated_at=now,
        )


class ListEventParticipantsUseCase:
    def __init__(self, events: EventRepository, logger: Logger, tracer: Tracer) -> None:
        self._events = events
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        event_id: UUID,
        *,
        cursor: str | None,
        limit: int,
    ) -> EventParticipantPageDTO:
        self._logger.info(
            "list_event_participants.entering",
            event_id=str(event_id),
            limit=limit,
        )
        with self._tracer.start_as_current_span("use_case.list_event_participants"):
            result = await self._execute(event_id, cursor, limit)
        self._logger.info(
            "list_event_participants.completed",
            event_id=str(event_id),
            result_count=len(result.items),
            has_more=result.has_more,
        )
        return result

    async def _execute(
        self,
        event_id: UUID,
        cursor: str | None,
        limit: int,
    ) -> EventParticipantPageDTO:
        _validate_limit(limit)
        event = await self._events.get_by_id(event_id)
        if event is None:
            raise DomainError("EVENT_NOT_FOUND", "Событие не найдено", 404)
        after = decode_participant_cursor(cursor) if cursor is not None else None
        rows = await self._events.list_active_participants(
            event_id,
            after=after,
            limit=limit + 1,
        )
        has_more = len(rows) > limit
        items: list[EventParticipantDTO] = rows[:limit]
        next_cursor = (
            encode_participant_cursor(items[-1].created_at, items[-1].id)
            if has_more and items
            else None
        )
        return EventParticipantPageDTO(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )
