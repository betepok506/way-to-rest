# Аутентификация: выдача JWT-пары (access + refresh), принцип wger/SimpleJWT.
# RFC-013-05: refresh-токен <= 24h.

from app.application.dtos import AuthenticateCommand, TokenPairDTO
from app.application.observability import Logger, Tracer
from app.application.ports import (
    PasswordHasher,
    RefreshTokenStore,
    TokenIssuer,
    UnitOfWork,
    UserRepository,
)
from app.core.exceptions import DomainError
from app.domain.entities import OutstandingToken


class AuthenticateUserUseCase:
    """Логин по username или email; единая ошибка при неверных данных (без user enumeration)."""

    def __init__(
        self,
        users: UserRepository,
        hasher: PasswordHasher,
        issuer: TokenIssuer,
        token_store: RefreshTokenStore,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._users = users
        self._hasher = hasher
        self._issuer = issuer
        self._token_store = token_store
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, cmd: AuthenticateCommand) -> TokenPairDTO:
        # INV-001-04: login может быть email — PII в логи не пишем.
        self._logger.info("authenticate.entering")
        with self._tracer.start_as_current_span("use_case.authenticate_user"):
            async with self._uow.transaction():
                result = await self._execute(cmd)
        self._logger.info("authenticate.completed")
        return result

    async def _execute(self, cmd: AuthenticateCommand) -> TokenPairDTO:
        user = await self._users.get_by_username(cmd.login)
        if user is None:
            user = await self._users.get_by_email(cmd.login.lower())
        if user is None:
            self._logger.warning("authenticate.user_not_found")
            raise DomainError(
                "INVALID_CREDENTIALS",
                "Неверный логин или пароль",
                401,
            )

        password_ok = await self._hasher.verify_password(cmd.password, user.hashed_password)
        if not password_ok:
            self._logger.warning("authenticate.bad_password", user_id=str(user.id))
            raise DomainError(
                "INVALID_CREDENTIALS",
                "Неверный логин или пароль",
                401,
            )
        if not user.is_active:
            raise DomainError("USER_INACTIVE", "Учётная запись деактивирована", 403)

        access = await self._issuer.issue_access(user)
        refresh = await self._issuer.issue_refresh(user)

        await self._token_store.add(
            OutstandingToken(
                user_id=user.id,
                jti=refresh.jti,
                expires_at=refresh.expires_at,
            )
        )
        self._logger.info(
            "authenticate.tokens_issued",
            user_id=str(user.id),
            access_jti=access.jti,
            refresh_jti=refresh.jti,
        )

        return TokenPairDTO(
            access_token=access.token,
            refresh_token=refresh.token,
            token_type="Bearer",
            access_expires_at=access.expires_at,
            refresh_expires_at=refresh.expires_at,
        )
