# RFC-013-05: ротация refresh-токенов + blacklist старого (принцип wger/SimpleJWT).

from app.application.dtos import TokenPairDTO
from app.application.observability import Logger, Tracer
from app.application.ports import (
    RefreshTokenStore,
    TokenIssuer,
    UnitOfWork,
    UserRepository,
)
from app.core.exceptions import DomainError
from app.domain.entities import OutstandingToken


class RefreshTokenUseCase:
    """Обмен refresh-токена на новую пару; старый токен уходит в blacklist."""

    def __init__(
        self,
        issuer: TokenIssuer,
        token_store: RefreshTokenStore,
        users: UserRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._issuer = issuer
        self._token_store = token_store
        self._users = users
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, refresh_token: str) -> TokenPairDTO:
        self._logger.info("refresh_token.entering")
        with self._tracer.start_as_current_span("use_case.refresh_token"):
            async with self._uow.transaction():
                result = await self._execute(refresh_token)
        self._logger.info("refresh_token.completed")
        return result

    async def _execute(self, refresh_token: str) -> TokenPairDTO:
        decoded = await self._issuer.decode(refresh_token)
        if decoded.status == "expired":
            raise DomainError("TOKEN_EXPIRED", "Срок действия токена истёк", 401)
        if decoded.status != "valid" or decoded.token is None:
            raise DomainError("TOKEN_INVALID", "Некорректный токен", 401)
        if decoded.token.token_type != "refresh":
            raise DomainError("TOKEN_TYPE_INVALID", "Ожидается refresh-токен", 401)

        jti = decoded.token.jti
        outstanding = await self._token_store.get_active(jti)
        if outstanding is None:
            # Токен отозван (blacklist) или не выдавался — ротация уже была.
            raise DomainError(
                "TOKEN_INVALID",
                "Refresh-токен недействителен или отозван",
                401,
            )
        # Defense-in-depth: запись outstanding должна принадлежать тому же пользователю.
        if outstanding.user_id != decoded.token.user_id:
            raise DomainError(
                "TOKEN_INVALID",
                "Refresh-токен недействителен или отозван",
                401,
            )

        user = await self._users.get_by_id(decoded.token.user_id)
        if user is None or not user.is_active:
            raise DomainError("USER_INACTIVE", "Учётная запись неактивна", 403)

        # Ротация: старый refresh-токен blacklist'ится, выдаётся новая пара.
        blacklisted = await self._token_store.blacklist(jti)
        if blacklisted is None:
            # Гонка: токен уже погашен параллельным запросом (или отсутствует).
            raise DomainError(
                "TOKEN_INVALID",
                "Refresh-токен недействителен или отозван",
                401,
            )
        self._logger.info("refresh_token.old_blacklisted", jti=jti, user_id=str(user.id))

        access = await self._issuer.issue_access(user)
        new_refresh = await self._issuer.issue_refresh(user)
        await self._token_store.add(
            OutstandingToken(
                user_id=user.id,
                jti=new_refresh.jti,
                expires_at=new_refresh.expires_at,
            )
        )

        return TokenPairDTO(
            access_token=access.token,
            refresh_token=new_refresh.token,
            token_type="Bearer",
            access_expires_at=access.expires_at,
            refresh_expires_at=new_refresh.expires_at,
        )
