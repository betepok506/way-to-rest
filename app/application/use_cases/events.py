# FEAT-001: use cases событий, участников и справочника видов спорта.

from dataclasses import asdict, replace
from uuid import UUID, uuid4

from app.application.dtos import (
    CreateEventCommand,
    EventDTO,
    EventPageDTO,
    ListEventsQuery,
    UpdateEventCommand,
)
from app.application.fingerprint import filters_fingerprint
from app.application.observability import Logger, Tracer
from app.application.pagination import (
    decode_event_cursor,
    encode_event_cursor,
)
from app.application.ports import (
    CommunityRepository,
    EventRepository,
    NotificationRepository,
    SportTypeRepository,
    UnitOfWork,
)
from app.application.use_cases.common import (
    require_utc,
    sanitize_optional,
    sanitize_required,
    validate_limit,
    validation_error,
)
from app.application.use_cases.event_notifications import notify_event_updated
from app.application.use_cases.event_rules import (
    ensure_active_sport_type,
    event_details_or_error,
    validate_event_filters,
    validate_latitude,
    validate_longitude,
    validate_max_participants,
    validate_time_range,
    validate_time_zone,
)
from app.core.exceptions import DomainError, InfraError
from app.core.geo import haversine_km
from app.core.time import now_utc
from app.domain.entities import (
    Event,
    EventSortField,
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
        await ensure_active_sport_type(self._sport_types, cmd.sport_type_id)
        starts_at = require_utc(cmd.starts_at, "starts_at")
        ends_at = require_utc(cmd.ends_at, "ends_at")
        validate_time_range(starts_at, ends_at)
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
            name=sanitize_required(cmd.name, "name", 150),
            description=sanitize_required(cmd.description, "description", 2000),
            sport_type_id=cmd.sport_type_id,
            access_type=cmd.access_type,
            starts_at=starts_at,
            ends_at=ends_at,
            time_zone=validate_time_zone(cmd.time_zone),
            place_name=sanitize_optional(cmd.place_name, 200),
            address=sanitize_required(cmd.address, "address", 500),
            latitude=validate_latitude(cmd.latitude),
            longitude=validate_longitude(cmd.longitude),
            equipment=sanitize_optional(cmd.equipment, 1000),
            restrictions=sanitize_optional(cmd.restrictions, 1000),
            max_participants=validate_max_participants(cmd.max_participants),
            community_id=cmd.community_id,
            created_at=now,
            updated_at=now,
        )
        await self._events.add(event)
        return event_details_or_error(await self._events.get_details(event.id))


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
        validate_limit(query.limit)
        filters = validate_event_filters(query.filters)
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
            return event_details_or_error(await self._events.get_details(event_id))

        for field in _REQUIRED_EVENT_FIELDS:
            if field in cmd.fields_set and getattr(cmd, field) is None:
                raise validation_error(field, "Поле обязательно")

        new_name = event.name
        if "name" in cmd.fields_set:
            if cmd.name is None:
                raise validation_error("name", "Поле обязательно")
            new_name = sanitize_required(cmd.name, "name", 150)

        new_description = event.description
        if "description" in cmd.fields_set:
            if cmd.description is None:
                raise validation_error("description", "Поле обязательно")
            new_description = sanitize_required(cmd.description, "description", 2000)

        new_sport_type_id = event.sport_type_id
        if "sport_type_id" in cmd.fields_set:
            if cmd.sport_type_id is None:
                raise validation_error("sport_type_id", "Поле обязательно")
            new_sport_type_id = cmd.sport_type_id
            await ensure_active_sport_type(self._sport_types, new_sport_type_id)

        new_access_type = event.access_type
        if "access_type" in cmd.fields_set:
            if cmd.access_type is None:
                raise validation_error("access_type", "Поле обязательно")
            new_access_type = cmd.access_type

        new_starts_at = event.starts_at
        if "starts_at" in cmd.fields_set:
            if cmd.starts_at is None:
                raise validation_error("starts_at", "Поле обязательно")
            new_starts_at = require_utc(cmd.starts_at, "starts_at")

        new_ends_at = event.ends_at
        if "ends_at" in cmd.fields_set:
            if cmd.ends_at is None:
                raise validation_error("ends_at", "Поле обязательно")
            new_ends_at = require_utc(cmd.ends_at, "ends_at")
        validate_time_range(new_starts_at, new_ends_at)

        new_address = event.address
        if "address" in cmd.fields_set:
            if cmd.address is None:
                raise validation_error("address", "Поле обязательно")
            new_address = sanitize_required(cmd.address, "address", 500)

        new_latitude = event.latitude
        if "latitude" in cmd.fields_set:
            if cmd.latitude is None:
                raise validation_error("latitude", "Поле обязательно")
            new_latitude = validate_latitude(cmd.latitude)

        new_longitude = event.longitude
        if "longitude" in cmd.fields_set:
            if cmd.longitude is None:
                raise validation_error("longitude", "Поле обязательно")
            new_longitude = validate_longitude(cmd.longitude)

        new_time_zone = event.time_zone
        if "time_zone" in cmd.fields_set:
            new_time_zone = validate_time_zone(cmd.time_zone)

        new_place_name = event.place_name
        if "place_name" in cmd.fields_set:
            new_place_name = sanitize_optional(cmd.place_name, 200)

        new_equipment = event.equipment
        if "equipment" in cmd.fields_set:
            new_equipment = sanitize_optional(cmd.equipment, 1000)

        new_restrictions = event.restrictions
        if "restrictions" in cmd.fields_set:
            new_restrictions = sanitize_optional(cmd.restrictions, 1000)

        new_max_participants = event.max_participants
        if "max_participants" in cmd.fields_set:
            new_max_participants = validate_max_participants(cmd.max_participants)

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
            await notify_event_updated(
                self._notifications,
                self._events,
                event_id=event_id,
                changed_fields=changed_fields,
                exclude_user_id=user_id,
            )
        return event_details_or_error(await self._events.get_details(event_id))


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
