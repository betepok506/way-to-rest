# RFC-003/RFC-006: DI-зависимости FastAPI — сессия БД, аутентификация, use cases.
# RFC-013-05: две схемы аутентификации — JWT (Bearer) и legacy API-ключ (Token <key>, принцип wger).

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, Request, Security
from fastapi.security import (
    APIKeyHeader,
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.use_cases.api_keys import (
    CreateApiKeyUseCase,
    GetApiKeyUseCase,
    RevokeApiKeyUseCase,
)
from app.application.use_cases.authenticate_user import AuthenticateUserUseCase
from app.application.use_cases.communities import (
    CreateCommunityUseCase,
    DeleteCommunityUseCase,
    GetCommunityUseCase,
    JoinCommunityUseCase,
    LeaveCommunityUseCase,
    ListCommunitiesUseCase,
    ListCommunityMembersUseCase,
    RemoveCommunityMemberUseCase,
    TransferCommunityOwnershipUseCase,
    UpdateCommunityMemberRoleUseCase,
    UpdateCommunityUseCase,
)
from app.application.use_cases.event_participants import (
    JoinEventUseCase,
    LeaveEventUseCase,
    ListEventParticipantsUseCase,
)
from app.application.use_cases.events import (
    CreateEventUseCase,
    DeleteEventUseCase,
    GetEventUseCase,
    ListEventsUseCase,
    UpdateEventUseCase,
)
from app.application.use_cases.geocoding import ReverseGeocodeUseCase
from app.application.use_cases.get_current_user import GetCurrentUserUseCase
from app.application.use_cases.get_public_profile import GetPublicProfileUseCase
from app.application.use_cases.health import CheckReadinessUseCase
from app.application.use_cases.logout_user import LogoutUserUseCase
from app.application.use_cases.notifications import (
    GetUnreadNotificationCountUseCase,
    ListNotificationsUseCase,
    MarkAllNotificationsReadUseCase,
    MarkNotificationReadUseCase,
    SendEventRemindersUseCase,
)
from app.application.use_cases.rankings import (
    GetRankingMetaUseCase,
    GetRankingProfileUseCase,
    ListRankingLeaderboardUseCase,
)
from app.application.use_cases.rating_admin import (
    CreateParticipantCategoryUseCase,
    CreateRatingTitleUseCase,
    CreateSportFieldUseCase,
    DeleteParticipantCategoryUseCase,
    DeleteRatingTitleUseCase,
    DeleteSportFieldUseCase,
    GetAdminOverviewUseCase,
    ListParticipantCategoriesUseCase,
    ListRatingTitlesUseCase,
    ListSportFieldsUseCase,
    UpdateParticipantCategoryUseCase,
    UpdateRatingTitleUseCase,
    UpdateSportFieldUseCase,
)
from app.application.use_cases.ratings import (
    GetMyRatingUseCase,
    ListLeaderboardUseCase,
)
from app.application.use_cases.refresh_token import RefreshTokenUseCase
from app.application.use_cases.register_user import RegisterUserUseCase
from app.application.use_cases.sport_types import ListSportTypesUseCase
from app.application.use_cases.update_profile import UpdateProfileUseCase
from app.application.use_cases.verify_token import VerifyTokenUseCase
from app.application.use_cases.workout_import import ImportWorkoutUseCase
from app.application.use_cases.workouts import (
    CreateWorkoutUseCase,
    DeleteWorkoutUseCase,
    GetWorkoutSummaryUseCase,
    GetWorkoutUseCase,
    ListWorkoutsUseCase,
    UpdateWorkoutUseCase,
)
from app.core.exceptions import DomainError
from app.infrastructure.importers.registry import WorkoutImportParserRegistry
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.repositories.admin_repository import (
    SqlAdminStatsRepository,
)
from app.infrastructure.persistence.repositories.api_key_repository import (
    SqlApiKeyRepository,
)
from app.infrastructure.persistence.repositories.community_repository import (
    SqlCommunityRepository,
)
from app.infrastructure.persistence.repositories.event_repository import SqlEventRepository
from app.infrastructure.persistence.repositories.health_repository import SqlDatabaseProbe
from app.infrastructure.persistence.repositories.notification_repository import (
    SqlNotificationRepository,
)
from app.infrastructure.persistence.repositories.ranking_repository import (
    SqlRankingRepository,
)
from app.infrastructure.persistence.repositories.rating_config_repository import (
    SqlRatingConfigRepository,
)
from app.infrastructure.persistence.repositories.rating_repository import SqlRatingRepository
from app.infrastructure.persistence.repositories.sport_type_repository import (
    SqlSportTypeRepository,
)
from app.infrastructure.persistence.repositories.token_repository import (
    SqlRefreshTokenStore,
)
from app.infrastructure.persistence.repositories.user_repository import SqlUserRepository
from app.infrastructure.persistence.repositories.workout_repository import SqlWorkoutRepository
from app.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.tracing import get_tracer

logger = get_logger(__name__)

# Security-зависимости нужны для OpenAPI/Swagger UI. Разбор заголовка остаётся
# в get_current_principal: он поддерживает регистронезависимые схемы и свои коды ошибок.
_bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="BearerAuth",
    bearerFormat="JWT",
    description="JWT access-токен: Authorization: Bearer <token>",
)
_api_key_scheme = APIKeyHeader(
    name="Authorization",
    auto_error=False,
    scheme_name="TokenAuth",
    description="API-ключ: Authorization: Token <key>",
)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Сессия на запрос (RFC-006): граница транзакции — Unit of Work use case."""
    sessionmaker = request.app.state.sessionmaker
    async with sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


@dataclass(frozen=True, slots=True)
class CurrentPrincipal:
    user_id: UUID
    username: str
    auth_method: Literal["jwt", "api_key"]


async def get_current_principal(
    request: Request,
    session: SessionDep,
    _bearer: Annotated[
        HTTPAuthorizationCredentials | None,
        Security(_bearer_scheme),
    ],
    _api_key: Annotated[str | None, Security(_api_key_scheme)],
) -> CurrentPrincipal:
    """Извлекает пользователя из Authorization-заголовка.

    Поддерживает две схемы: `Bearer <jwt>` и `Token <api_key>` (принцип wger).
    """
    auth_header = request.headers.get("Authorization", "")
    users = SqlUserRepository(session)

    # RFC 7235: схема аутентификации регистронезависима.
    scheme, _, credentials = auth_header.partition(" ")
    scheme_lower = scheme.lower()
    user_id: UUID
    auth_method: Literal["jwt", "api_key"]
    if credentials and scheme_lower == "bearer":
        user_id, auth_method = await _resolve_jwt(request, credentials)
    elif credentials and scheme_lower == "token":
        user_id, auth_method = await _resolve_api_key(request, session, credentials)
    else:
        logger.warning("auth.no_credentials")
        raise DomainError("NOT_AUTHENTICATED", "Необходима авторизация", 401)

    user = await users.get_by_id(user_id)
    if user is None:
        raise DomainError("USER_NOT_FOUND", "Пользователь не найден", 404)
    if not user.is_active:
        raise DomainError("USER_INACTIVE", "Учётная запись деактивирована", 403)
    return CurrentPrincipal(user.id, user.username, auth_method)


async def _resolve_jwt(request: Request, token: str) -> tuple[UUID, Literal["jwt"]]:
    issuer = request.app.state.token_issuer
    result = await issuer.decode(token)
    if result.status == "expired":
        raise DomainError("TOKEN_EXPIRED", "Срок действия токена истёк", 401)
    if result.status != "valid" or result.token is None:
        raise DomainError("TOKEN_INVALID", "Недействительный токен", 401)
    if result.token.token_type != "access":
        raise DomainError("TOKEN_TYPE_INVALID", "Ожидается access-токен", 401)
    return result.token.user_id, "jwt"


async def _resolve_api_key(
    request: Request, session: AsyncSession, key: str
) -> tuple[UUID, Literal["api_key"]]:
    api_key_repo = SqlApiKeyRepository(session, request.app.state.api_key_hasher)
    api_key = await api_key_repo.get_by_key(key)
    if api_key is None:
        logger.warning("auth.invalid_api_key")
        raise DomainError("INVALID_API_KEY", "Недействительный API-ключ", 401)
    return api_key.user_id, "api_key"


PrincipalDep = Annotated[CurrentPrincipal, Depends(get_current_principal)]


def get_admin_principal(
    principal: PrincipalDep,
    request: Request,
) -> CurrentPrincipal:
    """FEAT-015: доступ к админке коэффициентов только по ADMIN_USERNAMES."""
    if not request.app.state.settings.is_admin_username(principal.username):
        logger.warning("auth.admin_required")
        raise DomainError("ADMIN_REQUIRED", "Требуются права администратора", 403)
    return principal


AdminPrincipalDep = Annotated[CurrentPrincipal, Depends(get_admin_principal)]


def get_check_readiness_use_case(request: Request) -> CheckReadinessUseCase:
    return CheckReadinessUseCase(
        probe=SqlDatabaseProbe(request.app.state.sessionmaker),
        logger=logger,
        timeout_seconds=request.app.state.settings.readiness_check_timeout_seconds,
    )


CheckReadinessUseCaseDep = Annotated[
    CheckReadinessUseCase,
    Depends(get_check_readiness_use_case),
]


def get_reverse_geocode_use_case(request: Request) -> ReverseGeocodeUseCase:
    return ReverseGeocodeUseCase(
        geocoder=request.app.state.reverse_geocoder,
        logger=logger,
        tracer=get_tracer(),
    )


ReverseGeocodeUseCaseDep = Annotated[
    ReverseGeocodeUseCase,
    Depends(get_reverse_geocode_use_case),
]


# --- Фабрики use cases (конструкторный DI, RFC-003) ---


def get_register_use_case(request: Request, session: SessionDep) -> RegisterUserUseCase:
    return RegisterUserUseCase(
        users=SqlUserRepository(session),
        categories=SqlRatingConfigRepository(session),
        hasher=request.app.state.password_hasher,
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


RegisterUseCaseDep = Annotated[RegisterUserUseCase, Depends(get_register_use_case)]


def get_authenticate_use_case(request: Request, session: SessionDep) -> AuthenticateUserUseCase:
    return AuthenticateUserUseCase(
        users=SqlUserRepository(session),
        hasher=request.app.state.password_hasher,
        issuer=request.app.state.token_issuer,
        token_store=SqlRefreshTokenStore(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


AuthenticateUseCaseDep = Annotated[AuthenticateUserUseCase, Depends(get_authenticate_use_case)]


def get_refresh_use_case(request: Request, session: SessionDep) -> RefreshTokenUseCase:
    return RefreshTokenUseCase(
        issuer=request.app.state.token_issuer,
        token_store=SqlRefreshTokenStore(session),
        users=SqlUserRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


RefreshUseCaseDep = Annotated[RefreshTokenUseCase, Depends(get_refresh_use_case)]


def get_logout_use_case(request: Request, session: SessionDep) -> LogoutUserUseCase:
    return LogoutUserUseCase(
        token_store=SqlRefreshTokenStore(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


LogoutUseCaseDep = Annotated[LogoutUserUseCase, Depends(get_logout_use_case)]


def get_verify_use_case(request: Request) -> VerifyTokenUseCase:
    return VerifyTokenUseCase(
        issuer=request.app.state.token_issuer,
        logger=logger,
        tracer=get_tracer(),
    )


VerifyUseCaseDep = Annotated[VerifyTokenUseCase, Depends(get_verify_use_case)]


def get_current_user_use_case(session: SessionDep) -> GetCurrentUserUseCase:
    return GetCurrentUserUseCase(
        users=SqlUserRepository(session),
        categories=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


CurrentUserUseCaseDep = Annotated[GetCurrentUserUseCase, Depends(get_current_user_use_case)]


def get_update_profile_use_case(session: SessionDep) -> UpdateProfileUseCase:
    return UpdateProfileUseCase(
        users=SqlUserRepository(session),
        categories=SqlRatingConfigRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


UpdateProfileUseCaseDep = Annotated[UpdateProfileUseCase, Depends(get_update_profile_use_case)]


def get_create_api_key_use_case(request: Request, session: SessionDep) -> CreateApiKeyUseCase:
    return CreateApiKeyUseCase(
        api_keys=SqlApiKeyRepository(session, request.app.state.api_key_hasher),
        generator=request.app.state.api_key_generator,
        hasher=request.app.state.api_key_hasher,
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


CreateApiKeyUseCaseDep = Annotated[CreateApiKeyUseCase, Depends(get_create_api_key_use_case)]


def get_api_key_use_case(request: Request, session: SessionDep) -> GetApiKeyUseCase:
    return GetApiKeyUseCase(
        api_keys=SqlApiKeyRepository(session, request.app.state.api_key_hasher),
        logger=logger,
        tracer=get_tracer(),
    )


ApiKeyUseCaseDep = Annotated[GetApiKeyUseCase, Depends(get_api_key_use_case)]


def get_revoke_api_key_use_case(request: Request, session: SessionDep) -> RevokeApiKeyUseCase:
    return RevokeApiKeyUseCase(
        api_keys=SqlApiKeyRepository(session, request.app.state.api_key_hasher),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


RevokeApiKeyUseCaseDep = Annotated[RevokeApiKeyUseCase, Depends(get_revoke_api_key_use_case)]


def get_create_event_use_case(session: SessionDep) -> CreateEventUseCase:
    return CreateEventUseCase(
        events=SqlEventRepository(session),
        sport_types=SqlSportTypeRepository(session),
        communities=SqlCommunityRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


CreateEventUseCaseDep = Annotated[CreateEventUseCase, Depends(get_create_event_use_case)]


def get_get_event_use_case(session: SessionDep) -> GetEventUseCase:
    return GetEventUseCase(
        events=SqlEventRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


GetEventUseCaseDep = Annotated[GetEventUseCase, Depends(get_get_event_use_case)]


def get_list_events_use_case(session: SessionDep) -> ListEventsUseCase:
    return ListEventsUseCase(
        events=SqlEventRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListEventsUseCaseDep = Annotated[ListEventsUseCase, Depends(get_list_events_use_case)]


def get_update_event_use_case(session: SessionDep) -> UpdateEventUseCase:
    return UpdateEventUseCase(
        events=SqlEventRepository(session),
        sport_types=SqlSportTypeRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
        notifications=SqlNotificationRepository(session),
    )


UpdateEventUseCaseDep = Annotated[UpdateEventUseCase, Depends(get_update_event_use_case)]


def get_delete_event_use_case(session: SessionDep) -> DeleteEventUseCase:
    return DeleteEventUseCase(
        events=SqlEventRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


DeleteEventUseCaseDep = Annotated[DeleteEventUseCase, Depends(get_delete_event_use_case)]


def get_join_event_use_case(session: SessionDep) -> JoinEventUseCase:
    return JoinEventUseCase(
        events=SqlEventRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
        notifications=SqlNotificationRepository(session),
        users=SqlUserRepository(session),
    )


JoinEventUseCaseDep = Annotated[JoinEventUseCase, Depends(get_join_event_use_case)]


def get_leave_event_use_case(session: SessionDep) -> LeaveEventUseCase:
    return LeaveEventUseCase(
        events=SqlEventRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


LeaveEventUseCaseDep = Annotated[LeaveEventUseCase, Depends(get_leave_event_use_case)]


def get_list_event_participants_use_case(
    session: SessionDep,
) -> ListEventParticipantsUseCase:
    return ListEventParticipantsUseCase(
        events=SqlEventRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListEventParticipantsUseCaseDep = Annotated[
    ListEventParticipantsUseCase,
    Depends(get_list_event_participants_use_case),
]


def get_list_sport_types_use_case(session: SessionDep) -> ListSportTypesUseCase:
    return ListSportTypesUseCase(
        sport_types=SqlSportTypeRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListSportTypesUseCaseDep = Annotated[
    ListSportTypesUseCase,
    Depends(get_list_sport_types_use_case),
]


def get_public_profile_use_case(session: SessionDep) -> GetPublicProfileUseCase:
    return GetPublicProfileUseCase(
        users=SqlUserRepository(session),
        categories=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


GetPublicProfileUseCaseDep = Annotated[
    GetPublicProfileUseCase,
    Depends(get_public_profile_use_case),
]


def get_list_notifications_use_case(session: SessionDep) -> ListNotificationsUseCase:
    return ListNotificationsUseCase(
        notifications=SqlNotificationRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListNotificationsUseCaseDep = Annotated[
    ListNotificationsUseCase,
    Depends(get_list_notifications_use_case),
]


def get_unread_notification_count_use_case(
    session: SessionDep,
) -> GetUnreadNotificationCountUseCase:
    return GetUnreadNotificationCountUseCase(
        notifications=SqlNotificationRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


GetUnreadNotificationCountUseCaseDep = Annotated[
    GetUnreadNotificationCountUseCase,
    Depends(get_unread_notification_count_use_case),
]


def get_mark_notification_read_use_case(session: SessionDep) -> MarkNotificationReadUseCase:
    return MarkNotificationReadUseCase(
        notifications=SqlNotificationRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


MarkNotificationReadUseCaseDep = Annotated[
    MarkNotificationReadUseCase,
    Depends(get_mark_notification_read_use_case),
]


def get_mark_all_notifications_read_use_case(
    session: SessionDep,
) -> MarkAllNotificationsReadUseCase:
    return MarkAllNotificationsReadUseCase(
        notifications=SqlNotificationRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


MarkAllNotificationsReadUseCaseDep = Annotated[
    MarkAllNotificationsReadUseCase,
    Depends(get_mark_all_notifications_read_use_case),
]


def get_send_event_reminders_use_case(
    session: SessionDep,
) -> SendEventRemindersUseCase:
    return SendEventRemindersUseCase(
        notifications=SqlNotificationRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


def get_create_community_use_case(session: SessionDep) -> CreateCommunityUseCase:
    return CreateCommunityUseCase(
        communities=SqlCommunityRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


CreateCommunityUseCaseDep = Annotated[
    CreateCommunityUseCase,
    Depends(get_create_community_use_case),
]


def get_get_community_use_case(session: SessionDep) -> GetCommunityUseCase:
    return GetCommunityUseCase(
        communities=SqlCommunityRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


GetCommunityUseCaseDep = Annotated[
    GetCommunityUseCase,
    Depends(get_get_community_use_case),
]


def get_list_communities_use_case(session: SessionDep) -> ListCommunitiesUseCase:
    return ListCommunitiesUseCase(
        communities=SqlCommunityRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListCommunitiesUseCaseDep = Annotated[
    ListCommunitiesUseCase,
    Depends(get_list_communities_use_case),
]


def get_update_community_use_case(session: SessionDep) -> UpdateCommunityUseCase:
    return UpdateCommunityUseCase(
        communities=SqlCommunityRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


UpdateCommunityUseCaseDep = Annotated[
    UpdateCommunityUseCase,
    Depends(get_update_community_use_case),
]


def get_delete_community_use_case(session: SessionDep) -> DeleteCommunityUseCase:
    return DeleteCommunityUseCase(
        communities=SqlCommunityRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


DeleteCommunityUseCaseDep = Annotated[
    DeleteCommunityUseCase,
    Depends(get_delete_community_use_case),
]


def get_join_community_use_case(session: SessionDep) -> JoinCommunityUseCase:
    return JoinCommunityUseCase(
        communities=SqlCommunityRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


JoinCommunityUseCaseDep = Annotated[
    JoinCommunityUseCase,
    Depends(get_join_community_use_case),
]


def get_leave_community_use_case(session: SessionDep) -> LeaveCommunityUseCase:
    return LeaveCommunityUseCase(
        communities=SqlCommunityRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


LeaveCommunityUseCaseDep = Annotated[
    LeaveCommunityUseCase,
    Depends(get_leave_community_use_case),
]


def get_list_community_members_use_case(
    session: SessionDep,
) -> ListCommunityMembersUseCase:
    return ListCommunityMembersUseCase(
        communities=SqlCommunityRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListCommunityMembersUseCaseDep = Annotated[
    ListCommunityMembersUseCase,
    Depends(get_list_community_members_use_case),
]


def get_update_community_member_role_use_case(
    session: SessionDep,
) -> UpdateCommunityMemberRoleUseCase:
    return UpdateCommunityMemberRoleUseCase(
        communities=SqlCommunityRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


UpdateCommunityMemberRoleUseCaseDep = Annotated[
    UpdateCommunityMemberRoleUseCase,
    Depends(get_update_community_member_role_use_case),
]


def get_remove_community_member_use_case(
    session: SessionDep,
) -> RemoveCommunityMemberUseCase:
    return RemoveCommunityMemberUseCase(
        communities=SqlCommunityRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


RemoveCommunityMemberUseCaseDep = Annotated[
    RemoveCommunityMemberUseCase,
    Depends(get_remove_community_member_use_case),
]


def get_transfer_community_ownership_use_case(
    session: SessionDep,
) -> TransferCommunityOwnershipUseCase:
    return TransferCommunityOwnershipUseCase(
        communities=SqlCommunityRepository(session),
        users=SqlUserRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


TransferCommunityOwnershipUseCaseDep = Annotated[
    TransferCommunityOwnershipUseCase,
    Depends(get_transfer_community_ownership_use_case),
]


def get_create_workout_use_case(session: SessionDep) -> CreateWorkoutUseCase:
    return CreateWorkoutUseCase(
        workouts=SqlWorkoutRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


CreateWorkoutUseCaseDep = Annotated[
    CreateWorkoutUseCase,
    Depends(get_create_workout_use_case),
]


def get_get_workout_use_case(session: SessionDep) -> GetWorkoutUseCase:
    return GetWorkoutUseCase(
        workouts=SqlWorkoutRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


GetWorkoutUseCaseDep = Annotated[
    GetWorkoutUseCase,
    Depends(get_get_workout_use_case),
]


def get_list_workouts_use_case(session: SessionDep) -> ListWorkoutsUseCase:
    return ListWorkoutsUseCase(
        workouts=SqlWorkoutRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListWorkoutsUseCaseDep = Annotated[
    ListWorkoutsUseCase,
    Depends(get_list_workouts_use_case),
]


def get_workout_summary_use_case(session: SessionDep) -> GetWorkoutSummaryUseCase:
    return GetWorkoutSummaryUseCase(
        workouts=SqlWorkoutRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


GetWorkoutSummaryUseCaseDep = Annotated[
    GetWorkoutSummaryUseCase,
    Depends(get_workout_summary_use_case),
]


def get_import_workout_use_case(
    request: Request,
    session: SessionDep,
) -> ImportWorkoutUseCase:
    return ImportWorkoutUseCase(
        workouts=SqlWorkoutRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        parser=WorkoutImportParserRegistry(),
        logger=logger,
        tracer=get_tracer(),
        max_bytes=request.app.state.settings.workout_import_max_bytes,
    )


ImportWorkoutUseCaseDep = Annotated[
    ImportWorkoutUseCase,
    Depends(get_import_workout_use_case),
]


def get_update_workout_use_case(session: SessionDep) -> UpdateWorkoutUseCase:
    return UpdateWorkoutUseCase(
        workouts=SqlWorkoutRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


UpdateWorkoutUseCaseDep = Annotated[
    UpdateWorkoutUseCase,
    Depends(get_update_workout_use_case),
]


def get_delete_workout_use_case(session: SessionDep) -> DeleteWorkoutUseCase:
    return DeleteWorkoutUseCase(
        workouts=SqlWorkoutRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        logger=logger,
        tracer=get_tracer(),
    )


DeleteWorkoutUseCaseDep = Annotated[
    DeleteWorkoutUseCase,
    Depends(get_delete_workout_use_case),
]


def get_list_leaderboard_use_case(session: SessionDep) -> ListLeaderboardUseCase:
    return ListLeaderboardUseCase(
        ratings=SqlRatingRepository(session),
        communities=SqlCommunityRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListLeaderboardUseCaseDep = Annotated[
    ListLeaderboardUseCase,
    Depends(get_list_leaderboard_use_case),
]


def get_my_rating_use_case(session: SessionDep) -> GetMyRatingUseCase:
    return GetMyRatingUseCase(
        ratings=SqlRatingRepository(session),
        users=SqlUserRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


GetMyRatingUseCaseDep = Annotated[
    GetMyRatingUseCase,
    Depends(get_my_rating_use_case),
]


# --- FEAT-015: рейтинги и администрирование коэффициентов ---


def get_ranking_leaderboard_use_case(
    request: Request,
    session: SessionDep,
) -> ListRankingLeaderboardUseCase:
    return ListRankingLeaderboardUseCase(
        rankings=SqlRankingRepository(session),
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
        window_days=request.app.state.settings.rating_window_days,
    )


ListRankingLeaderboardUseCaseDep = Annotated[
    ListRankingLeaderboardUseCase,
    Depends(get_ranking_leaderboard_use_case),
]


def get_ranking_profile_use_case(
    request: Request,
    session: SessionDep,
) -> GetRankingProfileUseCase:
    return GetRankingProfileUseCase(
        users=SqlUserRepository(session),
        rankings=SqlRankingRepository(session),
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
        window_days=request.app.state.settings.rating_window_days,
        history_days=request.app.state.settings.rating_history_days,
    )


GetRankingProfileUseCaseDep = Annotated[
    GetRankingProfileUseCase,
    Depends(get_ranking_profile_use_case),
]


def get_ranking_meta_use_case(
    request: Request,
    session: SessionDep,
) -> GetRankingMetaUseCase:
    return GetRankingMetaUseCase(
        rankings=SqlRankingRepository(session),
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
        window_days=request.app.state.settings.rating_window_days,
        history_days=request.app.state.settings.rating_history_days,
    )


GetRankingMetaUseCaseDep = Annotated[
    GetRankingMetaUseCase,
    Depends(get_ranking_meta_use_case),
]


def get_admin_overview_use_case(session: SessionDep) -> GetAdminOverviewUseCase:
    return GetAdminOverviewUseCase(
        stats=SqlAdminStatsRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


GetAdminOverviewUseCaseDep = Annotated[
    GetAdminOverviewUseCase,
    Depends(get_admin_overview_use_case),
]


def get_list_sport_fields_use_case(session: SessionDep) -> ListSportFieldsUseCase:
    return ListSportFieldsUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListSportFieldsUseCaseDep = Annotated[
    ListSportFieldsUseCase,
    Depends(get_list_sport_fields_use_case),
]


def get_create_sport_field_use_case(session: SessionDep) -> CreateSportFieldUseCase:
    return CreateSportFieldUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


CreateSportFieldUseCaseDep = Annotated[
    CreateSportFieldUseCase,
    Depends(get_create_sport_field_use_case),
]


def get_update_sport_field_use_case(session: SessionDep) -> UpdateSportFieldUseCase:
    return UpdateSportFieldUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


UpdateSportFieldUseCaseDep = Annotated[
    UpdateSportFieldUseCase,
    Depends(get_update_sport_field_use_case),
]


def get_delete_sport_field_use_case(session: SessionDep) -> DeleteSportFieldUseCase:
    return DeleteSportFieldUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


DeleteSportFieldUseCaseDep = Annotated[
    DeleteSportFieldUseCase,
    Depends(get_delete_sport_field_use_case),
]


def get_list_categories_use_case(session: SessionDep) -> ListParticipantCategoriesUseCase:
    return ListParticipantCategoriesUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListParticipantCategoriesUseCaseDep = Annotated[
    ListParticipantCategoriesUseCase,
    Depends(get_list_categories_use_case),
]


def get_create_category_use_case(session: SessionDep) -> CreateParticipantCategoryUseCase:
    return CreateParticipantCategoryUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


CreateParticipantCategoryUseCaseDep = Annotated[
    CreateParticipantCategoryUseCase,
    Depends(get_create_category_use_case),
]


def get_update_category_use_case(session: SessionDep) -> UpdateParticipantCategoryUseCase:
    return UpdateParticipantCategoryUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


UpdateParticipantCategoryUseCaseDep = Annotated[
    UpdateParticipantCategoryUseCase,
    Depends(get_update_category_use_case),
]


def get_delete_category_use_case(session: SessionDep) -> DeleteParticipantCategoryUseCase:
    return DeleteParticipantCategoryUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


DeleteParticipantCategoryUseCaseDep = Annotated[
    DeleteParticipantCategoryUseCase,
    Depends(get_delete_category_use_case),
]


def get_list_rating_titles_use_case(session: SessionDep) -> ListRatingTitlesUseCase:
    return ListRatingTitlesUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


ListRatingTitlesUseCaseDep = Annotated[
    ListRatingTitlesUseCase,
    Depends(get_list_rating_titles_use_case),
]


def get_create_rating_title_use_case(session: SessionDep) -> CreateRatingTitleUseCase:
    return CreateRatingTitleUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


CreateRatingTitleUseCaseDep = Annotated[
    CreateRatingTitleUseCase,
    Depends(get_create_rating_title_use_case),
]


def get_update_rating_title_use_case(session: SessionDep) -> UpdateRatingTitleUseCase:
    return UpdateRatingTitleUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


UpdateRatingTitleUseCaseDep = Annotated[
    UpdateRatingTitleUseCase,
    Depends(get_update_rating_title_use_case),
]


def get_delete_rating_title_use_case(session: SessionDep) -> DeleteRatingTitleUseCase:
    return DeleteRatingTitleUseCase(
        config=SqlRatingConfigRepository(session),
        logger=logger,
        tracer=get_tracer(),
    )


DeleteRatingTitleUseCaseDep = Annotated[
    DeleteRatingTitleUseCase,
    Depends(get_delete_rating_title_use_case),
]
