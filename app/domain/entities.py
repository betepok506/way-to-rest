# Domain-слой (INV-G01): чистые сущности, без импортов фреймворков и БД.

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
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
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    category_id: UUID | None = None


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
    CYCLING = "CYCLING"
    SWIMMING = "SWIMMING"
    WALKING = "WALKING"
    HIKING = "HIKING"
    OTHER = "OTHER"


class WorkoutSource(StrEnum):
    """Источник тренировки."""

    MANUAL = "MANUAL"
    GPX = "GPX"
    TCX = "TCX"
    FIT = "FIT"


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
    title: str | None = None
    source: WorkoutSource = WorkoutSource.MANUAL
    external_id: str | None = None
    imported_at: datetime | None = None
    moving_time_seconds: int | None = None
    average_heart_rate: int | None = None
    max_heart_rate: int | None = None
    elevation_gain_m: float | None = None
    average_speed_kmh: float | None = None
    max_speed_kmh: float | None = None


@dataclass(frozen=True, slots=True)
class WorkoutSplit:
    """Сплит тренировки по дистанции."""

    index: int
    distance_km: float
    duration_seconds: int
    pace_seconds_per_km: float | None
    average_heart_rate: int | None


@dataclass(frozen=True, slots=True)
class WorkoutTrack:
    """Трек тренировки: маршрут, сэмплы и сплиты."""

    workout_id: UUID
    route: list[list[float]]
    samples: dict[str, list[float | int | None]]
    splits: list[WorkoutSplit]
    has_gps: bool
    point_count: int
    file_name: str | None
    created_at: datetime


class RatingScope(StrEnum):
    """Область рейтинга."""

    GLOBAL = "global"
    CITY = "city"
    REGION = "region"
    REPUBLIC = "republic"
    COMMUNITY = "community"


class RatingMetric(StrEnum):
    """Параметр тренировки, участвующий в начислении баллов."""

    DURATION_MINUTES = "duration_minutes"
    MOVING_TIME_SECONDS = "moving_time_seconds"
    DISTANCE_KM = "distance_km"
    CALORIES = "calories"
    AVERAGE_HEART_RATE = "average_heart_rate"
    MAX_HEART_RATE = "max_heart_rate"
    ELEVATION_GAIN_M = "elevation_gain_m"
    AVERAGE_SPEED_KMH = "average_speed_kmh"
    MAX_SPEED_KMH = "max_speed_kmh"
    TOTAL_VOLUME_KG = "total_volume_kg"


class RatingSport(StrEnum):
    """Вид для титула: конкретная тренировка или общий рейтинг."""

    ALL = "ALL"
    RUNNING = "RUNNING"
    GYM = "GYM"
    CYCLING = "CYCLING"
    SWIMMING = "SWIMMING"
    WALKING = "WALKING"
    HIKING = "HIKING"
    OTHER = "OTHER"


class AchievementMetric(StrEnum):
    """Накопленный показатель, по которому выдаётся достижение."""

    TOTAL_WORKOUTS = "total_workouts"
    TOTAL_DISTANCE_KM = "total_distance_km"
    TOTAL_DURATION_MINUTES = "total_duration_minutes"
    TOTAL_CALORIES = "total_calories"


@dataclass(frozen=True, slots=True)
class ParticipantCategory:
    """Категория участника и её коэффициент к баллам."""

    id: UUID
    code: str
    name: str
    coefficient: Decimal
    sort_order: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class SportRatingField:
    """Поле коэффициента вида тренировки."""

    id: UUID
    sport: WorkoutKind
    metric: RatingMetric
    coefficient: Decimal
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class RatingTitle:
    """Титул рейтинга: порог, название и цвет."""

    id: UUID
    sport: RatingSport
    title: str
    color: str
    min_points: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class Achievement:
    """Определение достижения."""

    id: UUID
    code: str
    title: str
    description: str
    color: str
    metric: AchievementMetric
    threshold: Decimal
    sort_order: int
    created_at: datetime
    updated_at: datetime
