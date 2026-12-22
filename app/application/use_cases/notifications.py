# Уведомления: in-app inbox и напоминания.

from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

from app.application.dtos import NotificationDTO, NotificationPageDTO
from app.application.observability import Logger, Tracer
from app.application.pagination import (
    decode_notification_cursor,
    encode_notification_cursor,
)
from app.application.ports import NotificationRepository, UnitOfWork
from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.domain.entities import Notification, NotificationKind


def _validate_limit(limit: int) -> None:
    if not 1 <= limit <= 100:
        raise DomainError(
            "VALIDATION_ERROR",
            "Ошибка валидации данных",
            422,
            {"errors": [{"loc": ["query", "limit"], "msg": "Допустимое значение: 1–100"}]},
        )


def _to_dto(notification: Notification) -> NotificationDTO:
    return NotificationDTO(
        id=notification.id,
        kind=notification.kind,
        event_id=notification.event_id,
        payload=notification.payload,
        read_at=notification.read_at,
        created_at=notification.created_at,
    )


class ListNotificationsUseCase:
    def __init__(
        self,
        notifications: NotificationRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._notifications = notifications
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        user_id: UUID,
        *,
        unread_only: bool,
        cursor: str | None,
        limit: int,
    ) -> NotificationPageDTO:
        self._logger.info(
            "list_notifications.entering",
            user_id=str(user_id),
            limit=limit,
            unread_only=unread_only,
        )
        with self._tracer.start_as_current_span("use_case.list_notifications"):
            result = await self._execute(
                user_id,
                unread_only=unread_only,
                cursor=cursor,
                limit=limit,
            )
        self._logger.info(
            "list_notifications.completed",
            user_id=str(user_id),
            result_count=len(result.items),
            has_more=result.has_more,
        )
        return result

    async def _execute(
        self,
        user_id: UUID,
        *,
        unread_only: bool,
        cursor: str | None,
        limit: int,
    ) -> NotificationPageDTO:
        _validate_limit(limit)
        after = decode_notification_cursor(cursor) if cursor is not None else None
        if after is not None and after.unread_only != unread_only:
            raise DomainError("INVALID_CURSOR", "Неверный курсор", 400)
        rows = await self._notifications.list_for_user(
            user_id,
            unread_only=unread_only,
            after=after,
            limit=limit + 1,
        )
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = (
            encode_notification_cursor(
                unread_only,
                items[-1].created_at,
                items[-1].id,
            )
            if has_more and items
            else None
        )
        return NotificationPageDTO(items=items, next_cursor=next_cursor, has_more=has_more)


class GetUnreadNotificationCountUseCase:
    def __init__(
        self,
        notifications: NotificationRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._notifications = notifications
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID) -> int:
        self._logger.info("get_unread_notifications.entering", user_id=str(user_id))
        with self._tracer.start_as_current_span("use_case.get_unread_notifications"):
            count = await self._notifications.count_unread(user_id)
        self._logger.info(
            "get_unread_notifications.completed",
            user_id=str(user_id),
            count=count,
        )
        return count


class MarkNotificationReadUseCase:
    def __init__(
        self,
        notifications: NotificationRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._notifications = notifications
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, notification_id: UUID) -> NotificationDTO:
        self._logger.info(
            "mark_notification_read.entering",
            user_id=str(user_id),
            notification_id=str(notification_id),
        )
        with self._tracer.start_as_current_span("use_case.mark_notification_read"):
            async with self._uow.transaction():
                notification = await self._notifications.get_for_update(notification_id)
                if notification is None or notification.user_id != user_id:
                    raise DomainError(
                        "NOTIFICATION_NOT_FOUND",
                        "Уведомление не найдено",
                        404,
                    )
                if notification.read_at is None:
                    notification = replace(notification, read_at=now_utc())
                    await self._notifications.save(notification)
        result = _to_dto(notification)
        self._logger.info(
            "mark_notification_read.completed",
            user_id=str(user_id),
            notification_id=str(notification_id),
        )
        return result


class MarkAllNotificationsReadUseCase:
    def __init__(
        self,
        notifications: NotificationRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._notifications = notifications
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID) -> int:
        self._logger.info("mark_all_notifications_read.entering", user_id=str(user_id))
        with self._tracer.start_as_current_span("use_case.mark_all_notifications_read"):
            async with self._uow.transaction():
                updated = await self._notifications.mark_all_read(
                    user_id,
                    read_at=now_utc(),
                )
        self._logger.info(
            "mark_all_notifications_read.completed",
            user_id=str(user_id),
            updated=updated,
        )
        return updated


class SendEventRemindersUseCase:
    def __init__(
        self,
        notifications: NotificationRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._notifications = notifications
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self) -> int:
        self._logger.info("send_event_reminders.entering")
        with self._tracer.start_as_current_span("use_case.send_event_reminders"):
            async with self._uow.transaction():
                now = now_utc()
                deadline = now + timedelta(hours=24)
                targets = await self._notifications.list_reminder_targets(now, deadline)
                inserted = 0
                for target in targets:
                    notification = Notification(
                        id=uuid4(),
                        user_id=target.user_id,
                        kind=NotificationKind.EVENT_REMINDER,
                        event_id=target.event_id,
                        payload={"starts_at": target.starts_at.isoformat()},
                        dedup_key=(
                            f"reminder:{target.event_id}:{target.user_id}:"
                            f"{target.starts_at.isoformat()}"
                        ),
                        read_at=None,
                        created_at=now,
                    )
                    if await self._notifications.add(notification):
                        inserted += 1
        self._logger.info(
            "send_event_reminders.completed",
            target_count=len(targets),
            event_count=len({target.event_id for target in targets}),
            inserted_count=inserted,
        )
        return inserted
