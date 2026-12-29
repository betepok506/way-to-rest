# Application-слой: DTO и команды сценариев использования.

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from app.domain.entities import (
    AccessType,
    Achievement,
    CommunityKind,
    CommunityRole,
    EventSortField,
    NotificationKind,
    ParticipantCategory,
    ParticipantStatus,
    RatingMetric,
    RatingScope,
    RatingSport,
    RatingTitle,
    SortOrder,
    SportRatingField,
    SportType,
    User,
    UserProfile,
    WorkoutKind,
    WorkoutSource,
)


@dataclass(frozen=True, slots=True)
class UserDTO:
    id: UUID
    username: str
    email: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, user: User) -> "UserDTO":
        return cls(
            id=user.id,
            username=user.username,
            email=user.email,
            is_active=user.is_active,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


@dataclass(frozen=True, slots=True)
class ParticipantCategoryDTO:
    id: UUID
    code: str
    name: str
    coefficient: Decimal
    sort_order: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, category: ParticipantCategory) -> "ParticipantCategoryDTO":
        return cls(
            id=category.id,
            code=category.code,
            name=category.name,
            coefficient=category.coefficient,
            sort_order=category.sort_order,
            created_at=category.created_at,
            updated_at=category.updated_at,
        )


@dataclass(frozen=True, slots=True)
class RatingCategoryDTO:
    code: str
    name: str


@dataclass(frozen=True, slots=True)
class UserProfileDTO:
    user_id: UUID
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    time_zone: str | None
    first_name: str | None
    last_name: str | None
    middle_name: str | None
    category: RatingCategoryDTO | None
    updated_at: datetime

    @classmethod
    def from_entity(
        cls,
        profile: UserProfile,
        category: ParticipantCategory | None = None,
    ) -> "UserProfileDTO":
        return cls(
            user_id=profile.user_id,
            country=profile.country,
            region=profile.region,
            republic=profile.republic,
            city=profile.city,
            time_zone=profile.time_zone,
            first_name=profile.first_name,
            last_name=profile.last_name,
            middle_name=profile.middle_name,
            category=(
                RatingCategoryDTO(code=category.code, name=category.name)
                if category is not None
                else None
            ),
            updated_at=profile.updated_at,
        )


@dataclass(frozen=True, slots=True)
class CurrentUserDTO:
    user: UserDTO
    profile: UserProfileDTO


@dataclass(frozen=True, slots=True)
class TokenPairDTO:
    access_token: str
    refresh_token: str
    token_type: str
    access_expires_at: datetime
    refresh_expires_at: datetime


@dataclass(frozen=True, slots=True)
class TokenInfoDTO:
    valid: bool
    user_id: UUID | None
    username: str | None
    token_type: str | None
    expires_at: datetime | None


@dataclass(frozen=True, slots=True)
class ApiKeyDTO:
    key: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ApiKeyMetadataDTO:
    """RFC-013: метаданные API-ключа без секрета."""

    created_at: datetime


@dataclass(frozen=True, slots=True)
class RegisterUserCommand:
    username: str
    email: str
    password: str
    country: str | None = None
    region: str | None = None
    republic: str | None = None
    city: str | None = None
    time_zone: str | None = None


@dataclass(frozen=True, slots=True)
class AuthenticateCommand:
    login: str
    password: str


@dataclass(frozen=True, slots=True)
class UpdateProfileCommand:
    country: str | None = None
    region: str | None = None
    republic: str | None = None
    city: str | None = None
    time_zone: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    category: str | None = None
    clear_fields: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SportTypeDTO:
    id: UUID
    code: str
    name: str
    sort_order: int

    @classmethod
    def from_entity(cls, sport_type: SportType) -> "SportTypeDTO":
        return cls(
            id=sport_type.id,
            code=sport_type.code,
            name=sport_type.name,
            sort_order=sport_type.sort_order,
        )


@dataclass(frozen=True, slots=True)
class EventDTO:
    id: UUID
    author_id: UUID
    author_username: str
    name: str
    description: str
    sport_type_id: UUID
    sport_type_code: str
    sport_type_name: str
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
    participants_count: int
    distance_km: float | None
    created_at: datetime
    updated_at: datetime
    community_id: UUID | None = None
    community_name: str | None = None


@dataclass(frozen=True, slots=True)
class EventParticipantDTO:
    id: UUID
    user_id: UUID
    username: str
    status: ParticipantStatus
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ParticipationDTO:
    event_id: UUID
    user_id: UUID
    status: ParticipantStatus
    participants_count: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class JoinEventResult:
    participation: ParticipationDTO
    created: bool


@dataclass(frozen=True, slots=True)
class EventPageDTO:
    items: list[EventDTO]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class SportTypePageDTO:
    items: list[SportTypeDTO]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class ReverseGeocodeDTO:
    address: str


@dataclass(frozen=True, slots=True)
class EventParticipantPageDTO:
    items: list[EventParticipantDTO]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class EventFilters:
    q: str | None = None
    sport_type_id: UUID | None = None
    access_type: AccessType | None = None
    author_id: UUID | None = None
    time_from: datetime | None = None
    time_to: datetime | None = None
    latitude: float | None = None
    longitude: float | None = None
    radius_km: float | None = None
    min_latitude: float | None = None
    min_longitude: float | None = None
    max_latitude: float | None = None
    max_longitude: float | None = None
    community_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ListEventsQuery:
    filters: EventFilters
    cursor: str | None
    limit: int
    sort: EventSortField = EventSortField.STARTS_AT
    order: SortOrder = SortOrder.ASC


@dataclass(frozen=True, slots=True)
class CreateEventCommand:
    name: str
    description: str
    sport_type_id: UUID
    access_type: AccessType
    starts_at: datetime
    ends_at: datetime
    address: str
    latitude: float
    longitude: float
    time_zone: str | None = None
    place_name: str | None = None
    equipment: str | None = None
    restrictions: str | None = None
    max_participants: int | None = None
    community_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class UpdateEventCommand:
    name: str | None = None
    description: str | None = None
    sport_type_id: UUID | None = None
    access_type: AccessType | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    time_zone: str | None = None
    place_name: str | None = None
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    equipment: str | None = None
    restrictions: str | None = None
    max_participants: int | None = None
    fields_set: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class PublicUserProfileDTO:
    id: UUID
    username: str
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    first_name: str | None = None
    last_name: str | None = None
    middle_name: str | None = None
    full_name: str | None = None
    category: RatingCategoryDTO | None = None


@dataclass(frozen=True, slots=True)
class NotificationDTO:
    id: UUID
    kind: NotificationKind
    event_id: UUID | None
    payload: dict[str, object]
    read_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class NotificationPageDTO:
    items: list[NotificationDTO]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class ReminderTargetDTO:
    event_id: UUID
    user_id: UUID
    starts_at: datetime


@dataclass(frozen=True, slots=True)
class CommunityDTO:
    id: UUID
    name: str
    description: str | None
    kind: CommunityKind
    owner_id: UUID
    owner_username: str
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    members_count: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CommunityMemberDTO:
    id: UUID
    community_id: UUID
    user_id: UUID
    username: str
    role: CommunityRole
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CommunityPageDTO:
    items: list[CommunityDTO]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class CommunityMemberPageDTO:
    items: list[CommunityMemberDTO]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class CommunityFilters:
    q: str | None = None
    kind: CommunityKind | None = None
    city: str | None = None
    region: str | None = None


@dataclass(frozen=True, slots=True)
class CreateCommunityCommand:
    name: str
    description: str | None
    kind: CommunityKind
    country: str | None = None
    region: str | None = None
    republic: str | None = None
    city: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateCommunityCommand:
    name: str | None = None
    description: str | None = None
    country: str | None = None
    region: str | None = None
    republic: str | None = None
    city: str | None = None
    fields_set: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class JoinCommunityResult:
    member: CommunityMemberDTO
    created: bool


@dataclass(frozen=True, slots=True)
class WorkoutDTO:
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
class WorkoutPageDTO:
    items: list[WorkoutDTO]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class WorkoutFilters:
    kind: WorkoutKind | None = None
    started_from: datetime | None = None
    started_to: datetime | None = None
    source: WorkoutSource | None = None


@dataclass(frozen=True, slots=True)
class WorkoutAggregateDTO:
    """Строка агрегации: месяц, вид и суммы тренировок пользователя."""

    month: date
    kind: WorkoutKind
    workouts_count: int
    duration_minutes: int
    distance_km: float
    calories: int


@dataclass(frozen=True, slots=True)
class WorkoutTotalsDTO:
    workouts_count: int
    duration_minutes: int
    distance_km: float
    calories: int


@dataclass(frozen=True, slots=True)
class WorkoutMonthlySummaryDTO:
    month: str
    workouts_count: int
    duration_minutes: int
    distance_km: float
    calories: int


@dataclass(frozen=True, slots=True)
class WorkoutKindSummaryDTO:
    kind: WorkoutKind
    workouts_count: int
    duration_minutes: int
    distance_km: float
    calories: int


@dataclass(frozen=True, slots=True)
class WorkoutSummaryDTO:
    totals: WorkoutTotalsDTO
    monthly: list[WorkoutMonthlySummaryDTO]
    kinds: list[WorkoutKindSummaryDTO]


@dataclass(frozen=True, slots=True)
class CreateWorkoutCommand:
    kind: WorkoutKind
    started_at: datetime
    duration_minutes: int
    calories: int | None
    notes: str | None
    distance_km: float | None
    details: dict[str, object]
    title: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateWorkoutCommand:
    kind: WorkoutKind
    started_at: datetime | None = None
    duration_minutes: int | None = None
    calories: int | None = None
    notes: str | None = None
    distance_km: float | None = None
    details: dict[str, object] | None = None
    fields_set: frozenset[str] = frozenset()
    title: str | None = None


@dataclass(frozen=True, slots=True)
class WorkoutSplitDTO:
    index: int
    distance_km: float
    duration_seconds: int
    pace_seconds_per_km: float | None
    average_heart_rate: int | None


@dataclass(frozen=True, slots=True)
class WorkoutTrackDTO:
    route: list[list[float]]
    samples: dict[str, list[float | int | None]]
    splits: list[WorkoutSplitDTO]
    has_gps: bool
    point_count: int
    file_name: str | None


@dataclass(frozen=True, slots=True)
class WorkoutDetailDTO:
    workout: WorkoutDTO
    track: WorkoutTrackDTO | None


@dataclass(frozen=True, slots=True)
class ParsedTrackDTO:
    route: list[list[float]]
    samples: dict[str, list[float | int | None]]
    splits: list[WorkoutSplitDTO]
    has_gps: bool
    point_count: int
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ParsedWorkoutDTO:
    kind: WorkoutKind
    title: str | None
    started_at: datetime
    duration_minutes: int
    moving_time_seconds: int
    calories: int | None
    distance_km: float
    elevation_gain_m: float | None
    average_heart_rate: int | None
    max_heart_rate: int | None
    average_speed_kmh: float | None
    max_speed_kmh: float | None
    track: ParsedTrackDTO


@dataclass(frozen=True, slots=True)
class WorkoutImportCommand:
    file_name: str
    content: bytes
    title: str | None
    kind: WorkoutKind | None


@dataclass(frozen=True, slots=True)
class WorkoutImportResultDTO:
    workout: WorkoutDTO
    track: WorkoutTrackDTO | None
    already_imported: bool
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RatingFilters:
    scope: RatingScope
    country: str | None = None
    region: str | None = None
    republic: str | None = None
    city: str | None = None
    community_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class RatingDTO:
    user_id: UUID
    username: str
    score: int
    position: int


@dataclass(frozen=True, slots=True)
class RatingPageDTO:
    items: list[RatingDTO]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class MyRatingDTO:
    score: int
    global_position: int | None
    city_position: int | None
    region_position: int | None
    republic_position: int | None


@dataclass(frozen=True, slots=True)
class RankingFilters:
    kind: WorkoutKind | None = None
    category: str | None = None
    city: str | None = None
    q: str | None = None


@dataclass(frozen=True, slots=True)
class RatingTitleRefDTO:
    name: str
    color: str


@dataclass(frozen=True, slots=True)
class RankingRowDTO:
    user_id: UUID
    username: str
    full_name: str | None
    city: str | None
    category: RatingCategoryDTO | None
    rating: int
    position: int
    title: RatingTitleRefDTO | None = None


@dataclass(frozen=True, slots=True)
class RankingLeaderboardPageDTO:
    items: list[RankingRowDTO]
    next_cursor: str | None
    has_more: bool
    window_days: int


@dataclass(frozen=True, slots=True)
class RankingHistoryPointDTO:
    date: date
    rating: int


@dataclass(frozen=True, slots=True)
class RatingDailyBaseDTO:
    date: date
    base_points: Decimal


@dataclass(frozen=True, slots=True)
class AchievementProgressDTO:
    achievement: Achievement
    unlocked: bool
    progress: float


@dataclass(frozen=True, slots=True)
class UserRankingDTO:
    username: str
    kind: RatingSport
    rating: int
    position: int | None
    title: RatingTitleRefDTO | None
    window_days: int
    history_days: int
    history: list[RankingHistoryPointDTO]
    achievements: list[AchievementProgressDTO]


@dataclass(frozen=True, slots=True)
class RankingMetaDTO:
    categories: list[RatingCategoryDTO]
    cities: list[str]
    window_days: int
    history_days: int


@dataclass(frozen=True, slots=True)
class UserWorkoutTotalsDTO:
    workouts_count: int
    distance_km: float
    duration_minutes: int
    calories: int


@dataclass(frozen=True, slots=True)
class AdminOverviewDTO:
    users_count: int
    active_users_count: int


@dataclass(frozen=True, slots=True)
class SportRatingFieldDTO:
    id: UUID
    sport: WorkoutKind
    metric: RatingMetric
    coefficient: Decimal
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, field: SportRatingField) -> "SportRatingFieldDTO":
        return cls(
            id=field.id,
            sport=field.sport,
            metric=field.metric,
            coefficient=field.coefficient,
            created_at=field.created_at,
            updated_at=field.updated_at,
        )


@dataclass(frozen=True, slots=True)
class RatingTitleDTO:
    id: UUID
    sport: RatingSport
    title: str
    color: str
    min_points: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, title: RatingTitle) -> "RatingTitleDTO":
        return cls(
            id=title.id,
            sport=title.sport,
            title=title.title,
            color=title.color,
            min_points=title.min_points,
            created_at=title.created_at,
            updated_at=title.updated_at,
        )


@dataclass(frozen=True, slots=True)
class CreateSportFieldCommand:
    sport: WorkoutKind
    metric: RatingMetric
    coefficient: Decimal


@dataclass(frozen=True, slots=True)
class UpdateSportFieldCommand:
    field_id: UUID
    coefficient: Decimal


@dataclass(frozen=True, slots=True)
class CreateParticipantCategoryCommand:
    code: str
    name: str
    coefficient: Decimal


@dataclass(frozen=True, slots=True)
class UpdateParticipantCategoryCommand:
    category_id: UUID
    name: str | None = None
    coefficient: Decimal | None = None


@dataclass(frozen=True, slots=True)
class CreateRatingTitleCommand:
    sport: RatingSport
    title: str
    color: str
    min_points: int


@dataclass(frozen=True, slots=True)
class UpdateRatingTitleCommand:
    title_id: UUID
    title: str | None = None
    color: str | None = None
    min_points: int | None = None
