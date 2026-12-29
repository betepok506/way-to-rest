# In-app уведомления: схемы ответов и query-параметров.

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain.entities import NotificationKind


class NotificationListParams(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=False)

    unread_only: bool = False
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)


class NotificationResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: UUID
    kind: NotificationKind
    event_id: UUID | None
    payload: dict[str, object]
    read_at: datetime | None
    created_at: datetime


class NotificationPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[NotificationResponse]
    next_cursor: str | None
    has_more: bool


class UnreadCountResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    unread_count: int


class MarkAllNotificationsResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    updated: int
