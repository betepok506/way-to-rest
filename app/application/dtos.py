# Application-слой: DTO и команды сценариев использования.

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.entities import (
    AccessType,
    CommunityKind,
    CommunityRole,
    EventSortField,
    NotificationKind,
    ParticipantStatus,
    RatingScope,
    SortOrder,
    SportType,
    User,
    UserProfile,
    WorkoutKind,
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
class UserProfileDTO:
    user_id: UUID
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    time_zone: str | None
    updated_at: datetime

    @classmethod
    def from_entity(cls, profile: UserProfile) -> "UserProfileDTO":
        return cls(
            user_id=profile.user_id,
            country=profile.country,
            region=profile.region,
            republic=profile.republic,
            city=profile.city,
            time_zone=profile.time_zone,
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


@dataclass(frozen=True, slots=True)
class CreateWorkoutCommand:
    kind: WorkoutKind
    started_at: datetime
    duration_minutes: int
    calories: int | None
    notes: str | None
    distance_km: float | None
    details: dict[str, object]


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
