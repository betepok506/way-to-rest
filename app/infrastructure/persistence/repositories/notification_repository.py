# In-app уведомления: весь SQL и маппинг в DTO.

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.dtos import NotificationDTO, ReminderTargetDTO
from app.application.pagination import NotificationCursor
from app.domain.entities import Notification, NotificationKind, ParticipantStatus
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import (
    EventORM,
    EventParticipantORM,
    NotificationORM,
    UserORM,
)

logger = get_logger(__name__)


def _to_domain(orm: NotificationORM) -> Notification:
    return Notification(
        id=orm.id,
        user_id=orm.user_id,
        kind=NotificationKind(orm.kind),
        event_id=orm.event_id,
        payload=orm.payload,
        dedup_key=orm.dedup_key,
        read_at=orm.read_at,
        created_at=orm.created_at,
    )


def _to_dto(orm: NotificationORM) -> NotificationDTO:
    return NotificationDTO(
        id=orm.id,
        kind=NotificationKind(orm.kind),
        event_id=orm.event_id,
        payload=orm.payload,
        read_at=orm.read_at,
        created_at=orm.created_at,
    )


class SqlNotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, notification: Notification) -> bool:
        logger.info(
            "notification_repository.add.entering",
            notification_id=str(notification.id),
            kind=notification.kind.value,
        )
        stmt = (
            pg_insert(NotificationORM)
            .values(
                id=notification.id,
                user_id=notification.user_id,
                kind=notification.kind.value,
                event_id=notification.event_id,
                payload=notification.payload,
                dedup_key=notification.dedup_key,
                read_at=notification.read_at,
                created_at=notification.created_at,
            )
            .on_conflict_do_nothing(constraint="uq_notifications_user_dedup")
            .returning(NotificationORM.id)
        )
        async with write_transaction(self._session):
            result = await self._session.execute(stmt)
            inserted = result.scalar_one_or_none() is not None
        logger.info(
            "notification_repository.add.completed",
            notification_id=str(notification.id),
            inserted=inserted,
        )
        return inserted

    async def get_for_update(self, notification_id: UUID) -> Notification | None:
        logger.info(
            "notification_repository.get_for_update.entering",
            notification_id=str(notification_id),
        )
        result = await self._session.execute(
            select(NotificationORM).where(NotificationORM.id == notification_id).with_for_update()
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "notification_repository.get_for_update.completed",
            notification_id=str(notification_id),
            found=orm is not None,
        )
        return _to_domain(orm) if orm is not None else None

    async def save(self, notification: Notification) -> None:
        logger.info(
            "notification_repository.save.entering",
            notification_id=str(notification.id),
        )
        async with write_transaction(self._session):
            orm = await self._session.get(NotificationORM, notification.id)
            if orm is not None:
                orm.read_at = notification.read_at
        logger.info(
            "notification_repository.save.completed",
            notification_id=str(notification.id),
        )

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        unread_only: bool,
        after: NotificationCursor | None,
        limit: int,
    ) -> list[NotificationDTO]:
        logger.info(
            "notification_repository.list_for_user.entering",
            user_id=str(user_id),
            limit=limit,
            unread_only=unread_only,
        )
        stmt = select(NotificationORM).where(NotificationORM.user_id == user_id)
        if unread_only:
            stmt = stmt.where(NotificationORM.read_at.is_(None))
        if after is not None:
            stmt = stmt.where(
                or_(
                    NotificationORM.created_at < after.created_at,
                    and_(
                        NotificationORM.created_at == after.created_at,
                        NotificationORM.id < after.id,
                    ),
                )
            )
        result = await self._session.execute(
            stmt.order_by(NotificationORM.created_at.desc(), NotificationORM.id.desc()).limit(limit)
        )
        rows = [_to_dto(orm) for orm in result.scalars().all()]
        logger.info(
            "notification_repository.list_for_user.completed",
            user_id=str(user_id),
            result_count=len(rows),
        )
        return rows

    async def count_unread(self, user_id: UUID) -> int:
        logger.info(
            "notification_repository.count_unread.entering",
            user_id=str(user_id),
        )
        result = await self._session.execute(
            select(func.count())
            .select_from(NotificationORM)
            .where(
                NotificationORM.user_id == user_id,
                NotificationORM.read_at.is_(None),
            )
        )
        count = int(result.scalar_one())
        logger.info(
            "notification_repository.count_unread.completed",
            user_id=str(user_id),
            count=count,
        )
        return count

    async def mark_all_read(self, user_id: UUID, *, read_at: datetime) -> int:
        logger.info(
            "notification_repository.mark_all_read.entering",
            user_id=str(user_id),
        )
        async with write_transaction(self._session):
            result = await self._session.execute(
                update(NotificationORM)
                .where(
                    NotificationORM.user_id == user_id,
                    NotificationORM.read_at.is_(None),
                )
                .values(read_at=read_at)
            )
            rowcount = int(getattr(result, "rowcount", 0) or 0)
        logger.info(
            "notification_repository.mark_all_read.completed",
            user_id=str(user_id),
            updated=rowcount,
        )
        return rowcount

    async def list_reminder_targets(
        self,
        now: datetime,
        deadline: datetime,
    ) -> list[ReminderTargetDTO]:
        logger.info(
            "notification_repository.list_reminder_targets.entering",
            deadline=deadline.isoformat(),
        )
        stmt = (
            select(
                EventORM.id,
                EventParticipantORM.user_id,
                EventORM.starts_at,
            )
            .join(EventParticipantORM, EventParticipantORM.event_id == EventORM.id)
            .join(UserORM, UserORM.id == EventParticipantORM.user_id)
            .where(
                EventORM.starts_at > now,
                EventORM.starts_at <= deadline,
                EventORM.ends_at > now,
                EventParticipantORM.status == ParticipantStatus.GOING.value,
                UserORM.is_active.is_(True),
            )
        )
        result = await self._session.execute(stmt)
        rows = [
            ReminderTargetDTO(event_id=row[0], user_id=row[1], starts_at=row[2])
            for row in result.all()
        ]
        logger.info(
            "notification_repository.list_reminder_targets.completed",
            result_count=len(rows),
        )
        return rows
