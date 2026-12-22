# Исходящие порты (гексагональная архитектура, AGENTS.md §2).
# Реализации — в app/infrastructure.

from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from app.application.dtos import (
    CommunityDTO,
    CommunityFilters,
    CommunityMemberDTO,
    EventDTO,
    EventFilters,
    EventParticipantDTO,
    NotificationDTO,
    RatingDTO,
    RatingFilters,
    ReminderTargetDTO,
    WorkoutDTO,
    WorkoutFilters,
)
from app.application.pagination import (
    CommunityCursor,
    CommunityMemberCursor,
    EventCursor,
    NotificationCursor,
    ParticipantCursor,
    RatingCursor,
    SportTypeCursor,
    WorkoutCursor,
)
from app.domain.entities import (
    ApiKey,
    BlacklistedToken,
    Community,
    CommunityMember,
    Event,
    EventParticipant,
    EventSortField,
    Notification,
    OutstandingToken,
    SortOrder,
    SportType,
    User,
    UserProfile,
    Workout,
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
    async def add(self, workout: Workout) -> None: ...

    async def get_by_id(self, workout_id: UUID) -> Workout | None: ...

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
