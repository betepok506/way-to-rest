# Исходящие порты (гексагональная архитектура, AGENTS.md §2).
# Реализации — в app/infrastructure.

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Protocol
from uuid import UUID

from app.application.dtos import (
    AdminOverviewDTO,
    CommunityDTO,
    CommunityFilters,
    CommunityMemberDTO,
    EventDTO,
    EventFilters,
    EventParticipantDTO,
    NotificationDTO,
    ParsedWorkoutDTO,
    RankingFilters,
    RankingRowDTO,
    RatingDailyBaseDTO,
    RatingDTO,
    RatingFilters,
    ReminderTargetDTO,
    UserWorkoutTotalsDTO,
    WorkoutAggregateDTO,
    WorkoutDTO,
    WorkoutFilters,
)
from app.application.pagination import (
    CommunityCursor,
    CommunityMemberCursor,
    EventCursor,
    NotificationCursor,
    ParticipantCursor,
    RankingCursor,
    RatingCursor,
    SportTypeCursor,
    WorkoutCursor,
)
from app.domain.entities import (
    Achievement,
    ApiKey,
    BlacklistedToken,
    Community,
    CommunityMember,
    Event,
    EventParticipant,
    EventSortField,
    Notification,
    OutstandingToken,
    ParticipantCategory,
    RatingMetric,
    RatingSport,
    RatingTitle,
    SortOrder,
    SportRatingField,
    SportType,
    User,
    UserProfile,
    Workout,
    WorkoutKind,
    WorkoutSource,
    WorkoutTrack,
)


@dataclass(frozen=True, slots=True)
class IssuedToken:
    token: str
    jti: str
    token_type: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class DecodedToken:
    user_id: UUID
    username: str
    token_type: str
    jti: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class TokenDecodeResult:
    status: Literal["valid", "expired", "invalid"]
    token: DecodedToken | None = None


class UserRepository(Protocol):
    async def get_by_id(self, user_id: UUID) -> User | None: ...

    async def get_by_username(self, username: str) -> User | None: ...

    async def get_by_email(self, email: str) -> User | None: ...

    async def add(self, user: User, profile: UserProfile) -> None: ...

    async def get_profile(self, user_id: UUID) -> UserProfile | None: ...

    async def update_profile(
        self,
        user_id: UUID,
        *,
        country: str | None = None,
        region: str | None = None,
        republic: str | None = None,
        city: str | None = None,
        time_zone: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        middle_name: str | None = None,
        category_id: UUID | None = None,
        clear_fields: frozenset[str] = frozenset(),
    ) -> UserProfile | None: ...


class ApiKeyRepository(Protocol):
    async def get_by_user(self, user_id: UUID) -> ApiKey | None: ...

    async def get_by_key(self, raw_key: str) -> ApiKey | None: ...

    async def add(self, api_key: ApiKey) -> None: ...

    async def delete_by_user(self, user_id: UUID) -> bool: ...


class RefreshTokenStore(Protocol):
    async def add(self, record: OutstandingToken) -> None: ...

    async def get_active(self, jti: str) -> OutstandingToken | None: ...

    async def blacklist(self, jti: str) -> BlacklistedToken | None: ...

    async def blacklist_all_for_user(self, user_id: UUID) -> int: ...


class UnitOfWork(Protocol):
    """RFC-006: граница транзакции на уровне use case."""

    def transaction(self) -> AbstractAsyncContextManager[None]: ...


class PasswordHasher(Protocol):
    async def hash_password(self, password: str) -> str: ...

    async def verify_password(self, password: str, hashed: str) -> bool: ...


class TokenIssuer(Protocol):
    async def issue_access(self, user: User) -> IssuedToken: ...

    async def issue_refresh(self, user: User) -> IssuedToken: ...

    async def decode(self, token: str) -> TokenDecodeResult: ...


class ApiKeyGenerator(Protocol):
    def generate(self) -> str: ...


class ApiKeyHasher(Protocol):
    def hash_key(self, key: str) -> str: ...


@dataclass(frozen=True, slots=True)
class IdempotencyRecord:
    """RFC-010: сохранённый результат идемпотентной операции."""

    scope: str
    key: str
    request_hash: str
    status_code: int | None
    response_body: bytes | None
    response_headers: list[list[str]] | None
    expires_at: datetime


class IdempotencyStore(Protocol):
    """RFC-010: хранилище ключей идемпотентности с TTL."""

    async def get(self, scope: str, key: str) -> IdempotencyRecord | None: ...

    async def reserve(
        self, scope: str, key: str, request_hash: str, expires_at: datetime
    ) -> bool: ...

    async def complete(
        self,
        scope: str,
        key: str,
        *,
        status_code: int,
        body: bytes,
        headers: list[list[str]],
    ) -> None: ...

    async def delete(self, scope: str, key: str) -> None: ...

    async def purge_expired(self) -> int: ...


class SportTypeRepository(Protocol):
    """FEAT-001: справочник видов спорта."""

    async def get_by_id(self, sport_type_id: UUID) -> SportType | None: ...

    async def list_active(
        self,
        *,
        after: SportTypeCursor | None,
        limit: int,
    ) -> list[SportType]: ...


class ReverseGeocoder(Protocol):
    """FEAT-010: адрес по координатам через внешний сервис."""

    async def reverse(self, latitude: float, longitude: float) -> str | None: ...


class DatabaseProbe(Protocol):
    """RFC-009/INV-06-03: проверка доступности БД без SQL в use case и роутере."""

    async def ping(self) -> None: ...


class EventRepository(Protocol):
    """FEAT-001: события, участники и read-модель события."""

    async def add(self, event: Event) -> None: ...

    async def get_by_id(self, event_id: UUID) -> Event | None: ...

    async def get_details(self, event_id: UUID) -> EventDTO | None: ...

    async def list_events(
        self,
        filters: EventFilters,
        *,
        after: EventCursor | None,
        limit: int,
        sort: EventSortField,
        order: SortOrder,
    ) -> list[EventDTO]: ...

    async def save(self, event: Event) -> None: ...

    async def delete(self, event_id: UUID) -> None: ...

    async def get_for_update(self, event_id: UUID) -> Event | None: ...

    async def count_active_participants(self, event_id: UUID) -> int: ...

    async def get_participant(
        self,
        event_id: UUID,
        user_id: UUID,
    ) -> EventParticipant | None: ...

    async def save_participant(self, participant: EventParticipant) -> None: ...

    async def list_active_participants(
        self,
        event_id: UUID,
        *,
        after: ParticipantCursor | None,
        limit: int,
    ) -> list[EventParticipantDTO]: ...

    async def list_active_participant_user_ids(
        self,
        event_id: UUID,
        *,
        exclude_user_id: UUID | None = None,
    ) -> list[UUID]: ...


class NotificationRepository(Protocol):
    async def add(self, notification: Notification) -> bool: ...

    async def get_for_update(self, notification_id: UUID) -> Notification | None: ...

    async def save(self, notification: Notification) -> None: ...

    async def list_for_user(
        self,
        user_id: UUID,
        *,
        unread_only: bool,
        after: NotificationCursor | None,
        limit: int,
    ) -> list[NotificationDTO]: ...

    async def count_unread(self, user_id: UUID) -> int: ...

    async def mark_all_read(self, user_id: UUID, *, read_at: datetime) -> int: ...

    async def list_reminder_targets(
        self,
        now: datetime,
        deadline: datetime,
    ) -> list[ReminderTargetDTO]: ...


class CommunityRepository(Protocol):
    async def add(self, community: Community, owner_member: CommunityMember) -> None: ...

    async def get_by_id(self, community_id: UUID) -> Community | None: ...

    async def get_for_update(self, community_id: UUID) -> Community | None: ...

    async def get_details(self, community_id: UUID) -> CommunityDTO | None: ...

    async def list_communities(
        self,
        filters: CommunityFilters,
        *,
        after: CommunityCursor | None,
        limit: int,
    ) -> list[CommunityDTO]: ...

    async def save(self, community: Community) -> None: ...

    async def delete(self, community_id: UUID) -> None: ...

    async def get_member(
        self,
        community_id: UUID,
        user_id: UUID,
    ) -> CommunityMember | None: ...

    async def get_member_details(
        self,
        community_id: UUID,
        user_id: UUID,
    ) -> CommunityMemberDTO | None: ...

    async def add_member(self, member: CommunityMember) -> None: ...

    async def save_member(self, member: CommunityMember) -> None: ...

    async def delete_member(self, community_id: UUID, user_id: UUID) -> None: ...

    async def list_members(
        self,
        community_id: UUID,
        *,
        after: CommunityMemberCursor | None,
        limit: int,
    ) -> list[CommunityMemberDTO]: ...


class WorkoutRepository(Protocol):
    async def add(self, workout: Workout, track: WorkoutTrack | None = None) -> None: ...

    async def get_by_id(self, workout_id: UUID) -> Workout | None: ...

    async def get_by_external_id(
        self,
        user_id: UUID,
        source: WorkoutSource,
        external_id: str,
    ) -> Workout | None: ...

    async def get_track(self, workout_id: UUID) -> WorkoutTrack | None: ...

    async def get_for_update(self, workout_id: UUID) -> Workout | None: ...

    async def save(self, workout: Workout) -> None: ...

    async def delete(self, workout_id: UUID) -> None: ...

    async def list_for_user(
        self,
        user_id: UUID,
        filters: WorkoutFilters,
        *,
        after: WorkoutCursor | None,
        limit: int,
    ) -> list[WorkoutDTO]: ...

    async def aggregate_for_user(self, user_id: UUID) -> list[WorkoutAggregateDTO]: ...


class WorkoutFileParser(Protocol):
    """Порт разбора файла тренировки (GPX/TCX/FIT)."""

    def parse(
        self,
        file_name: str,
        content: bytes,
        *,
        kind_override: WorkoutKind | None,
    ) -> ParsedWorkoutDTO: ...


class RatingRepository(Protocol):
    async def leaderboard(
        self,
        filters: RatingFilters,
        *,
        after: RatingCursor | None,
        limit: int,
    ) -> list[RatingDTO]: ...

    async def get_score(self, user_id: UUID) -> int: ...

    async def get_position(
        self,
        user_id: UUID,
        filters: RatingFilters,
    ) -> int | None: ...


class RatingConfigRepository(Protocol):
    """FEAT-015: конфигурация коэффициентов, категорий, титулов и достижений."""

    async def list_sport_fields(self, sport: WorkoutKind) -> list[SportRatingField]: ...

    async def get_sport_field(self, field_id: UUID) -> SportRatingField | None: ...

    async def get_sport_field_by_metric(
        self,
        sport: WorkoutKind,
        metric: RatingMetric,
    ) -> SportRatingField | None: ...

    async def add_sport_field(self, field: SportRatingField) -> None: ...

    async def update_sport_field(
        self,
        field_id: UUID,
        coefficient: Decimal,
    ) -> SportRatingField | None: ...

    async def delete_sport_field(self, field_id: UUID) -> bool: ...

    async def list_categories(self) -> list[ParticipantCategory]: ...

    async def get_category(self, category_id: UUID) -> ParticipantCategory | None: ...

    async def get_category_by_code(self, code: str) -> ParticipantCategory | None: ...

    async def get_category_by_name(self, name: str) -> ParticipantCategory | None: ...

    async def add_category(self, category: ParticipantCategory) -> None: ...

    async def update_category(
        self,
        category_id: UUID,
        *,
        name: str | None,
        coefficient: Decimal | None,
    ) -> ParticipantCategory | None: ...

    async def delete_category(self, category_id: UUID) -> bool: ...

    async def count_profiles_with_category(self, category_id: UUID) -> int: ...

    async def list_titles(self, sport: RatingSport) -> list[RatingTitle]: ...

    async def get_title(self, title_id: UUID) -> RatingTitle | None: ...

    async def get_title_by_min_points(
        self,
        sport: RatingSport,
        min_points: int,
    ) -> RatingTitle | None: ...

    async def get_title_by_name(
        self,
        sport: RatingSport,
        title: str,
    ) -> RatingTitle | None: ...

    async def add_title(self, title: RatingTitle) -> None: ...

    async def update_title(
        self,
        title_id: UUID,
        *,
        title: str | None,
        color: str | None,
        min_points: int | None,
    ) -> RatingTitle | None: ...

    async def delete_title(self, title_id: UUID) -> bool: ...

    async def list_achievements(self) -> list[Achievement]: ...


class RankingRepository(Protocol):
    """FEAT-015: чтение рейтингов, истории и достижений."""

    async def leaderboard(
        self,
        filters: RankingFilters,
        *,
        after: RankingCursor | None,
        limit: int,
        window_start: datetime,
        window_end: datetime,
    ) -> list[RankingRowDTO]: ...

    async def get_user_position(
        self,
        user_id: UUID,
        kind: WorkoutKind | None,
        *,
        window_start: datetime,
        window_end: datetime,
    ) -> int | None: ...

    async def get_user_daily_base_points(
        self,
        user_id: UUID,
        kind: WorkoutKind | None,
        *,
        start_date: date,
        end_date: date,
    ) -> list[RatingDailyBaseDTO]: ...

    async def get_user_totals(self, user_id: UUID) -> UserWorkoutTotalsDTO: ...

    async def list_cities(self) -> list[str]: ...


class AdminStatsRepository(Protocol):
    """FEAT-015: агрегаты для админки."""

    async def get_counts(self) -> AdminOverviewDTO: ...
