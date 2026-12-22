# Роутер in-app уведомлений.

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app.application.dtos import NotificationDTO
from app.presentation.api.dependencies import (
    GetUnreadNotificationCountUseCaseDep,
    ListNotificationsUseCaseDep,
    MarkAllNotificationsReadUseCaseDep,
    MarkNotificationReadUseCaseDep,
    PrincipalDep,
)
from app.presentation.schemas.notifications import (
    MarkAllNotificationsResponse,
    NotificationListParams,
    NotificationPageResponse,
    NotificationResponse,
    UnreadCountResponse,
)

router = APIRouter(prefix="/api/v2/notifications", tags=["notifications"])


def _notification_response(notification: NotificationDTO) -> NotificationResponse:
    return NotificationResponse(
        id=notification.id,
        kind=notification.kind,
        event_id=notification.event_id,
        payload=notification.payload,
        read_at=notification.read_at,
        created_at=notification.created_at,
    )


@router.get(
    "",
    response_model=NotificationPageResponse,
    summary="Список уведомлений пользователя",
)
async def list_notifications(
    params: Annotated[NotificationListParams, Query()],
    principal: PrincipalDep,
    use_case: ListNotificationsUseCaseDep,
) -> NotificationPageResponse:
    page = await use_case.execute(
        principal.user_id,
        unread_only=params.unread_only,
        cursor=params.cursor,
        limit=params.limit,
    )
    return NotificationPageResponse(
        items=[_notification_response(item) for item in page.items],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


@router.get(
    "/unread-count",
    response_model=UnreadCountResponse,
    summary="Количество непрочитанных уведомлений",
)
async def get_unread_count(
    principal: PrincipalDep,
    use_case: GetUnreadNotificationCountUseCaseDep,
) -> UnreadCountResponse:
    count = await use_case.execute(principal.user_id)
    return UnreadCountResponse(unread_count=count)


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationResponse,
    summary="Отметить уведомление прочитанным",
)
async def mark_notification_read(
    notification_id: UUID,
    principal: PrincipalDep,
    use_case: MarkNotificationReadUseCaseDep,
) -> NotificationResponse:
    notification = await use_case.execute(principal.user_id, notification_id)
    return _notification_response(notification)


@router.post(
    "/read-all",
    response_model=MarkAllNotificationsResponse,
    summary="Отметить все уведомления прочитанными",
)
async def mark_all_notifications_read(
    principal: PrincipalDep,
    use_case: MarkAllNotificationsReadUseCaseDep,
) -> MarkAllNotificationsResponse:
    updated = await use_case.execute(principal.user_id)
    return MarkAllNotificationsResponse(updated=updated)
