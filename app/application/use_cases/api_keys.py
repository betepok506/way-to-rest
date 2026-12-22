# API-ключи по принципу wger: длинный ключ в заголовке `Authorization: Token <key>`.

from uuid import UUID

from app.application.dtos import ApiKeyDTO, ApiKeyMetadataDTO
from app.application.observability import Logger, Tracer
from app.application.ports import (
    ApiKeyGenerator,
    ApiKeyHasher,
    ApiKeyRepository,
    UnitOfWork,
)
from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.domain.entities import ApiKey


class CreateApiKeyUseCase:
    """Создаёт новый API-ключ; существующий отзывается (ротация, как в wger)."""

    def __init__(
        self,
        api_keys: ApiKeyRepository,
        generator: ApiKeyGenerator,
        hasher: ApiKeyHasher,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._api_keys = api_keys
        self._generator = generator
        self._hasher = hasher
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID) -> ApiKeyDTO:
        self._logger.info("create_api_key.entering", user_id=str(user_id))
        with self._tracer.start_as_current_span("use_case.create_api_key"):
            async with self._uow.transaction():
                result = await self._execute(user_id)
        self._logger.info("create_api_key.completed", user_id=str(user_id))
        return result

    async def _execute(self, user_id: UUID) -> ApiKeyDTO:
        existing = await self._api_keys.get_by_user(user_id)
        if existing is not None:
            revoked = await self._api_keys.delete_by_user(user_id)
            self._logger.info(
                "create_api_key.rotated",
                user_id=str(user_id),
                previous_revoked=revoked,
            )
        raw_key = self._generator.generate()
        api_key = ApiKey(
            user_id=user_id,
            key_hash=self._hasher.hash_key(raw_key),
            created_at=now_utc(),
        )
        await self._api_keys.add(api_key)
        # RFC-013: сырой секрет возвращается только здесь, в БД хранится хеш.
        return ApiKeyDTO(key=raw_key, created_at=api_key.created_at)


class GetApiKeyUseCase:
    def __init__(self, api_keys: ApiKeyRepository, logger: Logger, tracer: Tracer) -> None:
        self._api_keys = api_keys
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID) -> ApiKeyMetadataDTO:
        self._logger.info("get_api_key.entering", user_id=str(user_id))
        with self._tracer.start_as_current_span("use_case.get_api_key"):
            api_key = await self._api_keys.get_by_user(user_id)
            if api_key is None:
                raise DomainError("API_KEY_NOT_FOUND", "API-ключ не найден", 404)
        self._logger.info("get_api_key.completed", user_id=str(user_id))
        return ApiKeyMetadataDTO(created_at=api_key.created_at)


class RevokeApiKeyUseCase:
    def __init__(
        self,
        api_keys: ApiKeyRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._api_keys = api_keys
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID) -> None:
        self._logger.info("revoke_api_key.entering", user_id=str(user_id))
        with self._tracer.start_as_current_span("use_case.revoke_api_key"):
            async with self._uow.transaction():
                revoked = await self._api_keys.delete_by_user(user_id)
                if not revoked:
                    raise DomainError("API_KEY_NOT_FOUND", "API-ключ не найден", 404)
        self._logger.info("revoke_api_key.completed", user_id=str(user_id))
