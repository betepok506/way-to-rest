# FEAT-001: use cases откликов и списка участников события.

from dataclasses import replace
from uuid import UUID, uuid4

from app.application.dtos import (
    EventParticipantDTO,
    EventParticipantPageDTO,
    JoinEventResult,
    ParticipationDTO,
)
from app.application.observability import Logger, Tracer
from app.application.pagination import (
    decode_participant_cursor,
    encode_participant_cursor,
)
from app.application.ports import (
    EventRepository,
    NotificationRepository,
    UnitOfWork,
    UserRepository,
)
from app.application.use_cases.common import validate_limit
from app.application.use_cases.event_notifications import notify_participant_joined
from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.domain.entities import EventParticipant, ParticipantStatus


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
        if transitioned and self._notifications is not None and self._users is not None:
            await notify_participant_joined(
                self._notifications,
                self._users,
                event=event,
                participant=participant,
                actor_user_id=user_id,
                created_at=now,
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
        validate_limit(limit)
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
