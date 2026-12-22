# Domain-слой (INV-G01): чистые сущности, без импортов фреймворков и БД.

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


@dataclass(frozen=True, slots=True)
class User:
    id: UUID
    username: str
    email: str
    hashed_password: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class UserProfile:
    """Профиль проживания: страна, регион, республика, город, часовой пояс."""

    user_id: UUID
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    time_zone: str | None
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ApiKey:
    """Длинный API-ключ (принцип wger `Token <key>`)."""

    user_id: UUID
    key_hash: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class OutstandingToken:
    """Учтённый refresh-токен (аналог SimpleJWT OutstandingToken)."""

    user_id: UUID
    jti: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class BlacklistedToken:
    jti: str
    expires_at: datetime


class AccessType(StrEnum):
    """Тип доступности события (FEAT-001)."""

    OPEN = "OPEN"
    REGISTRATION = "REGISTRATION"
    COMPETITION = "COMPETITION"
    PARTNER_SEARCH = "PARTNER_SEARCH"


class ParticipantStatus(StrEnum):
    """Статус отклика пользователя на событие."""

    GOING = "GOING"
    CANCELLED = "CANCELLED"


class EventSortField(StrEnum):
    """Поле сортировки списка событий."""

    STARTS_AT = "starts_at"
    CREATED_AT = "created_at"


class SortOrder(StrEnum):
    """Направление сортировки списков."""

    ASC = "asc"
    DESC = "desc"


@dataclass(frozen=True, slots=True)
class SportType:
    """Вид спорта или тип события."""

    id: UUID
    code: str
    name: str
    is_active: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class Event:
    """Событие на карте: тренировка, прогулка, соревнование или поиск партнёра."""

    id: UUID
    author_id: UUID
    name: str
    description: str
    sport_type_id: UUID
    access_type: AccessType
    starts_at: datetime
    ends_at: datetime
    time_zone: str | None
    place_name: str | None
    address: str
    latitude: float
    longitude: float
    equipment: str | None
    restrictions: str | None
    max_participants: int | None
    created_at: datetime
    updated_at: datetime
    community_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class EventParticipant:
    """Отклик пользователя на событие."""

    id: UUID
    event_id: UUID
    user_id: UUID
    status: ParticipantStatus
    created_at: datetime
    updated_at: datetime


class NotificationKind(StrEnum):
    """Тип in-app уведомления."""

    PARTICIPANT_JOINED = "PARTICIPANT_JOINED"
    EVENT_UPDATED = "EVENT_UPDATED"
    EVENT_REMINDER = "EVENT_REMINDER"


@dataclass(frozen=True, slots=True)
class Notification:
    """In-app уведомление пользователя."""

    id: UUID
    user_id: UUID
    kind: NotificationKind
    event_id: UUID | None
    payload: dict[str, object]
    dedup_key: str | None
    read_at: datetime | None
    created_at: datetime


class CommunityKind(StrEnum):
    """Вид сообщества."""

    GROUP = "GROUP"
    COMMUNITY = "COMMUNITY"
    FEDERATION = "FEDERATION"


class CommunityRole(StrEnum):
    """Роль участника сообщества."""

    OWNER = "OWNER"
    ADMIN = "ADMIN"
    MEMBER = "MEMBER"


@dataclass(frozen=True, slots=True)
class Community:
    """Группа, сообщество или федерация."""

    id: UUID
    name: str
    description: str | None
    kind: CommunityKind
    owner_id: UUID
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CommunityMember:
    """Участие пользователя в сообществе."""

    id: UUID
    community_id: UUID
    user_id: UUID
    role: CommunityRole
    created_at: datetime
    updated_at: datetime


class WorkoutKind(StrEnum):
    """Вид тренировки."""

    RUNNING = "RUNNING"
    GYM = "GYM"


@dataclass(frozen=True, slots=True)
class Workout:
    """Тренировка пользователя."""

    id: UUID
    user_id: UUID
    kind: WorkoutKind
    started_at: datetime
    duration_minutes: int
    calories: int | None
    distance_km: float | None
    total_volume_kg: float | None
    details: dict[str, object]
    notes: str | None
    created_at: datetime
    updated_at: datetime


class RatingScope(StrEnum):
    """Область рейтинга."""

    GLOBAL = "global"
    CITY = "city"
    REGION = "region"
    REPUBLIC = "republic"
    COMMUNITY = "community"
