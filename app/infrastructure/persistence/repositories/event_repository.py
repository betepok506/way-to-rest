# FEAT-001: репозиторий событий и откликов. Весь SQL — здесь.

import math
from uuid import UUID

from geoalchemy2.elements import WKTElement
from sqlalchemy import CursorResult, Select, and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.application.dtos import EventDTO, EventFilters, EventParticipantDTO
from app.application.pagination import EventCursor, ParticipantCursor
from app.core.exceptions import DomainError
from app.core.geo import EARTH_RADIUS_KM, bounding_box
from app.domain.entities import (
    AccessType,
    Event,
    EventParticipant,
    EventSortField,
    ParticipantStatus,
    SortOrder,
)
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import (
    EventORM,
    EventParticipantORM,
    UserORM,
)

logger = get_logger(__name__)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _location_point(latitude: float, longitude: float) -> WKTElement:
    return WKTElement(f"POINT({longitude} {latitude})", srid=4326)


def _to_domain_event(orm: EventORM) -> Event:
    return Event(
        id=orm.id,
        author_id=orm.author_id,
        name=orm.name,
        description=orm.description,
        sport_type_id=orm.sport_type_id,
        access_type=AccessType(orm.access_type),
        starts_at=orm.starts_at,
        ends_at=orm.ends_at,
        time_zone=orm.time_zone,
        place_name=orm.place_name,
        address=orm.address,
        latitude=orm.latitude,
        longitude=orm.longitude,
        equipment=orm.equipment,
        restrictions=orm.restrictions,
        max_participants=orm.max_participants,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
        community_id=orm.community_id,
    )


def _to_event_dto(orm: EventORM) -> EventDTO:
    return EventDTO(
        id=orm.id,
        author_id=orm.author_id,
        author_username=orm.author.username,
        name=orm.name,
        description=orm.description,
        sport_type_id=orm.sport_type_id,
        sport_type_code=orm.sport_type.code,
        sport_type_name=orm.sport_type.name,
        access_type=AccessType(orm.access_type),
        starts_at=orm.starts_at,
        ends_at=orm.ends_at,
        time_zone=orm.time_zone,
        place_name=orm.place_name,
        address=orm.address,
        latitude=orm.latitude,
        longitude=orm.longitude,
        equipment=orm.equipment,
        restrictions=orm.restrictions,
        max_participants=orm.max_participants,
        participants_count=orm.participants_count,
        distance_km=None,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
        community_id=orm.community_id,
        community_name=orm.community.name if orm.community is not None else None,
    )


def _to_domain_participant(orm: EventParticipantORM) -> EventParticipant:
    return EventParticipant(
        id=orm.id,
        event_id=orm.event_id,
        user_id=orm.user_id,
        status=ParticipantStatus(orm.status),
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_participant_dto(orm: EventParticipantORM) -> EventParticipantDTO:
    return EventParticipantDTO(
        id=orm.id,
        user_id=orm.user_id,
        username=orm.user.username,
        status=ParticipantStatus(orm.status),
        created_at=orm.created_at,
    )


def _details_select() -> Select[EventORM]:
    return select(EventORM).options(
        joinedload(EventORM.author),
        joinedload(EventORM.sport_type),
        joinedload(EventORM.community),
    )


class SqlEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, event: Event) -> None:
        logger.info(
            "event_repository.add.entering",
            event_id=str(event.id),
            author_id=str(event.author_id),
        )
        async with write_transaction(self._session):
            self._session.add(
                EventORM(
                    id=event.id,
                    author_id=event.author_id,
                    name=event.name,
                    description=event.description,
                    sport_type_id=event.sport_type_id,
                    access_type=event.access_type.value,
                    starts_at=event.starts_at,
                    ends_at=event.ends_at,
                    time_zone=event.time_zone,
                    place_name=event.place_name,
                    address=event.address,
                    latitude=event.latitude,
                    longitude=event.longitude,
                    location=_location_point(event.latitude, event.longitude),
                    equipment=event.equipment,
                    restrictions=event.restrictions,
                    max_participants=event.max_participants,
                    community_id=event.community_id,
                    created_at=event.created_at,
                    updated_at=event.updated_at,
                )
            )
        logger.info("event_repository.add.completed", event_id=str(event.id))

    async def get_by_id(self, event_id: UUID) -> Event | None:
        logger.info("event_repository.get_by_id.entering", event_id=str(event_id))
        result = await self._session.execute(select(EventORM).where(EventORM.id == event_id))
        orm = result.scalar_one_or_none()
        logger.info(
            "event_repository.get_by_id.completed",
            event_id=str(event_id),
            found=orm is not None,
        )
        return _to_domain_event(orm) if orm is not None else None

    async def get_details(self, event_id: UUID) -> EventDTO | None:
        logger.info("event_repository.get_details.entering", event_id=str(event_id))
        result = await self._session.execute(_details_select().where(EventORM.id == event_id))
        orm = result.unique().scalar_one_or_none()
        logger.info(
            "event_repository.get_details.completed",
            event_id=str(event_id),
            found=orm is not None,
        )
        return _to_event_dto(orm) if orm is not None else None

    async def list_events(
        self,
        filters: EventFilters,
        *,
        after: EventCursor | None,
        limit: int,
        sort: EventSortField,
        order: SortOrder,
    ) -> list[EventDTO]:
        logger.info(
            "event_repository.list_events.entering",
            limit=limit,
            has_text_filter=filters.q is not None,
            has_time_filter=filters.time_from is not None or filters.time_to is not None,
            has_geo_filter=(filters.latitude is not None or filters.min_latitude is not None),
            has_bbox_filter=filters.min_latitude is not None,
            sort=sort.value,
            order=order.value,
        )
        stmt = _details_select()
        if filters.q is not None:
            stmt = stmt.where(
                EventORM.name.ilike(
                    f"%{_escape_like(filters.q)}%",
                    escape="\\",
                )
            )
        if filters.sport_type_id is not None:
            stmt = stmt.where(EventORM.sport_type_id == filters.sport_type_id)
        if filters.access_type is not None:
            stmt = stmt.where(EventORM.access_type == filters.access_type.value)
        if filters.author_id is not None:
            stmt = stmt.where(EventORM.author_id == filters.author_id)
        if filters.community_id is not None:
            stmt = stmt.where(EventORM.community_id == filters.community_id)
        if filters.time_from is not None:
            stmt = stmt.where(EventORM.ends_at > filters.time_from)
        if filters.time_to is not None:
            stmt = stmt.where(EventORM.starts_at < filters.time_to)
        sort_column = (
            EventORM.created_at if sort == EventSortField.CREATED_AT else EventORM.starts_at
        )
        if after is not None:
            if order == SortOrder.ASC:
                stmt = stmt.where(
                    or_(
                        sort_column > after.key,
                        and_(sort_column == after.key, EventORM.id > after.id),
                    )
                )
            else:
                stmt = stmt.where(
                    or_(
                        sort_column < after.key,
                        and_(sort_column == after.key, EventORM.id < after.id),
                    )
                )
        if (
            filters.latitude is not None
            and filters.longitude is not None
            and filters.radius_km is not None
        ):
            box = bounding_box(filters.latitude, filters.longitude, filters.radius_km)
            stmt = stmt.where(EventORM.latitude.between(box.min_latitude, box.max_latitude))
            stmt = stmt.where(
                or_(*[EventORM.longitude.between(low, high) for low, high in box.longitude_ranges])
            )
            latitude_radians = math.radians(filters.latitude)
            haversine = func.power(
                func.sin(func.radians(EventORM.latitude - filters.latitude) / 2),
                2,
            ) + math.cos(latitude_radians) * func.cos(func.radians(EventORM.latitude)) * func.power(
                func.sin(func.radians(EventORM.longitude - filters.longitude) / 2),
                2,
            )
            distance = 2 * EARTH_RADIUS_KM * func.asin(func.sqrt(func.least(1.0, haversine)))
            stmt = stmt.where(distance <= filters.radius_km)
        if (
            filters.min_latitude is not None
            and filters.min_longitude is not None
            and filters.max_latitude is not None
            and filters.max_longitude is not None
        ):
            envelope = func.ST_MakeEnvelope(
                filters.min_longitude,
                filters.min_latitude,
                filters.max_longitude,
                filters.max_latitude,
                4326,
            )
            stmt = stmt.where(func.ST_Intersects(EventORM.location, envelope))
        order_by = (
            (sort_column.asc(), EventORM.id.asc())
            if order == SortOrder.ASC
            else (sort_column.desc(), EventORM.id.desc())
        )
        result = await self._session.execute(stmt.order_by(*order_by).limit(limit))
        rows = [_to_event_dto(orm) for orm in result.unique().scalars().all()]
        logger.info(
            "event_repository.list_events.completed",
            limit=limit,
            result_count=len(rows),
        )
        return rows

    async def save(self, event: Event) -> None:
        logger.info("event_repository.save.entering", event_id=str(event.id))
        async with write_transaction(self._session):
            orm = await self._session.get(EventORM, event.id)
            if orm is None:
                raise DomainError("EVENT_NOT_FOUND", "Событие не найдено", 404)
            orm.author_id = event.author_id
            orm.name = event.name
            orm.description = event.description
            orm.sport_type_id = event.sport_type_id
            orm.access_type = event.access_type.value
            orm.starts_at = event.starts_at
            orm.ends_at = event.ends_at
            orm.time_zone = event.time_zone
            orm.place_name = event.place_name
            orm.address = event.address
            orm.latitude = event.latitude
            orm.longitude = event.longitude
            orm.location = _location_point(event.latitude, event.longitude)
            orm.equipment = event.equipment
            orm.restrictions = event.restrictions
            orm.max_participants = event.max_participants
            orm.community_id = event.community_id
            orm.updated_at = event.updated_at
        logger.info("event_repository.save.completed", event_id=str(event.id))

    async def delete(self, event_id: UUID) -> None:
        logger.info("event_repository.delete.entering", event_id=str(event_id))
        async with write_transaction(self._session) as session:
            result = await session.execute(delete(EventORM).where(EventORM.id == event_id))
        deleted = isinstance(result, CursorResult) and result.rowcount > 0
        logger.info(
            "event_repository.delete.completed",
            event_id=str(event_id),
            deleted=deleted,
        )

    async def get_for_update(self, event_id: UUID) -> Event | None:
        logger.info("event_repository.get_for_update.entering", event_id=str(event_id))
        result = await self._session.execute(
            select(EventORM).where(EventORM.id == event_id).with_for_update()
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "event_repository.get_for_update.completed",
            event_id=str(event_id),
            found=orm is not None,
        )
        return _to_domain_event(orm) if orm is not None else None

    async def count_active_participants(self, event_id: UUID) -> int:
        logger.info(
            "event_repository.count_active_participants.entering",
            event_id=str(event_id),
        )
        result = await self._session.execute(
            select(func.count())
            .select_from(EventParticipantORM)
            .where(
                EventParticipantORM.event_id == event_id,
                EventParticipantORM.status == ParticipantStatus.GOING.value,
            )
        )
        count = int(result.scalar_one())
        logger.info(
            "event_repository.count_active_participants.completed",
            event_id=str(event_id),
            count=count,
        )
        return count

    async def get_participant(
        self,
        event_id: UUID,
        user_id: UUID,
    ) -> EventParticipant | None:
        logger.info(
            "event_repository.get_participant.entering",
            event_id=str(event_id),
            user_id=str(user_id),
        )
        result = await self._session.execute(
            select(EventParticipantORM).where(
                EventParticipantORM.event_id == event_id,
                EventParticipantORM.user_id == user_id,
            )
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "event_repository.get_participant.completed",
            event_id=str(event_id),
            user_id=str(user_id),
            found=orm is not None,
        )
        return _to_domain_participant(orm) if orm is not None else None

    async def save_participant(self, participant: EventParticipant) -> None:
        logger.info(
            "event_repository.save_participant.entering",
            event_id=str(participant.event_id),
            user_id=str(participant.user_id),
        )
        async with write_transaction(self._session):
            orm = await self._session.get(EventParticipantORM, participant.id)
            if orm is None:
                self._session.add(
                    EventParticipantORM(
                        id=participant.id,
                        event_id=participant.event_id,
                        user_id=participant.user_id,
                        status=participant.status.value,
                        created_at=participant.created_at,
                        updated_at=participant.updated_at,
                    )
                )
            else:
                orm.status = participant.status.value
                orm.updated_at = participant.updated_at
        logger.info(
            "event_repository.save_participant.completed",
            event_id=str(participant.event_id),
            user_id=str(participant.user_id),
        )

    async def list_active_participants(
        self,
        event_id: UUID,
        *,
        after: ParticipantCursor | None,
        limit: int,
    ) -> list[EventParticipantDTO]:
        logger.info(
            "event_repository.list_active_participants.entering",
            event_id=str(event_id),
            limit=limit,
        )
        stmt = (
            select(EventParticipantORM)
            .options(joinedload(EventParticipantORM.user))
            .where(
                EventParticipantORM.event_id == event_id,
                EventParticipantORM.status == ParticipantStatus.GOING.value,
            )
        )
        if after is not None:
            stmt = stmt.where(
                or_(
                    EventParticipantORM.created_at > after.created_at,
                    and_(
                        EventParticipantORM.created_at == after.created_at,
                        EventParticipantORM.id > after.id,
                    ),
                )
            )
        result = await self._session.execute(
            stmt.order_by(EventParticipantORM.created_at, EventParticipantORM.id).limit(limit)
        )
        rows = [_to_participant_dto(orm) for orm in result.unique().scalars().all()]
        logger.info(
            "event_repository.list_active_participants.completed",
            event_id=str(event_id),
            limit=limit,
            result_count=len(rows),
        )
        return rows

    async def list_active_participant_user_ids(
        self,
        event_id: UUID,
        *,
        exclude_user_id: UUID | None = None,
    ) -> list[UUID]:
        logger.info(
            "event_repository.list_active_participant_user_ids.entering",
            event_id=str(event_id),
        )
        stmt = (
            select(EventParticipantORM.user_id)
            .join(UserORM, UserORM.id == EventParticipantORM.user_id)
            .where(
                EventParticipantORM.event_id == event_id,
                EventParticipantORM.status == ParticipantStatus.GOING.value,
                UserORM.is_active.is_(True),
            )
        )
        if exclude_user_id is not None:
            stmt = stmt.where(EventParticipantORM.user_id != exclude_user_id)
        result = await self._session.execute(stmt)
        user_ids = list(result.scalars().all())
        logger.info(
            "event_repository.list_active_participant_user_ids.completed",
            event_id=str(event_id),
            result_count=len(user_ids),
        )
        return user_ids
