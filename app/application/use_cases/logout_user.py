# Выход: отзыв всех refresh-токенов пользователя (blacklist).

from uuid import UUID

from app.application.observability import Logger, Tracer
from app.application.ports import RefreshTokenStore, UnitOfWork


class LogoutUserUseCase:
    def __init__(
        self,
        token_store: RefreshTokenStore,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._token_store = token_store
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID) -> int:
        self._logger.info("logout.entering", user_id=str(user_id))
        with self._tracer.start_as_current_span("use_case.logout_user"):
            async with self._uow.transaction():
                revoked = await self._token_store.blacklist_all_for_user(user_id)
        self._logger.info("logout.completed", user_id=str(user_id), revoked=revoked)
        return revoked
