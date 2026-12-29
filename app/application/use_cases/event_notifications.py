"""FEAT-001/FEAT-003: создание уведомлений о событиях.

Вынесено из use cases, чтобы бизнес-сценарии не смешивали управление
событием и fan-out уведомлений.
"""

from datetime import datetime
from uuid import UUID, uuid4

from app.application.ports import (
    EventRepository,
    NotificationRepository,
    UserRepository,
)
from app.core.time import now_utc
from app.domain.entities import (
    Event,
    EventParticipant,
    Notification,
    NotificationKind,
)


async def notify_event_updated(
    notifications: NotificationRepository,
    events: EventRepository,
    *,
    event_id: UUID,
    changed_fields: list[str],
    exclude_user_id: UUID,
) -> None:
    """Уведомить активных участников об изменении события."""
    if not changed_fields:
        return
    recipient_ids = await events.list_active_participant_user_ids(
        event_id,
        exclude_user_id=exclude_user_id,
    )
    created_at = now_utc()
    for recipient_id in recipient_ids:
        await notifications.add(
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


async def notify_participant_joined(
    notifications: NotificationRepository,
    users: UserRepository,
    *,
    event: Event,
    participant: EventParticipant,
    actor_user_id: UUID,
    created_at: datetime,
) -> None:
    """Уведомить автора события о новом отклике."""
    if event.author_id == actor_user_id:
        return
    author = await users.get_by_id(event.author_id)
    if author is None or not author.is_active:
        return
    await notifications.add(
        Notification(
            id=uuid4(),
            user_id=event.author_id,
            kind=NotificationKind.PARTICIPANT_JOINED,
            event_id=event.id,
            payload={"participant_user_id": str(actor_user_id)},
            dedup_key=(
                f"participant_join:{event.id}:{actor_user_id}:{participant.updated_at.isoformat()}"
            ),
            read_at=None,
            created_at=created_at,
        )
    )
