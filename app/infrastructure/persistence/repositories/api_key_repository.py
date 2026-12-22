# RFC-006: репозиторий API-ключей (принцип wger `Token <key>`).

from uuid import UUID

from sqlalchemy import CursorResult, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports import ApiKeyHasher
from app.domain.entities import ApiKey
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import ApiTokenORM

logger = get_logger(__name__)


class SqlApiKeyRepository:
    def __init__(self, session: AsyncSession, hasher: ApiKeyHasher) -> None:
        self._session = session
        self._hasher = hasher

    async def get_by_user(self, user_id: UUID) -> ApiKey | None:
        logger.info("api_key_repository.get_by_user.entering", user_id=str(user_id))
        result = await self._session.execute(
            select(ApiTokenORM)
            .where(ApiTokenORM.user_id == user_id)
            .order_by(ApiTokenORM.created_at.desc())
            .limit(1)
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "api_key_repository.get_by_user.completed",
            user_id=str(user_id),
            found=orm is not None,
        )
        return (
            ApiKey(user_id=orm.user_id, key_hash=orm.key_hash, created_at=orm.created_at)
            if orm
            else None
        )

    async def get_by_key(self, raw_key: str) -> ApiKey | None:
        logger.info("api_key_repository.get_by_key.entering")
        key_hash = self._hasher.hash_key(raw_key)
        result = await self._session.execute(
            select(ApiTokenORM).where(ApiTokenORM.key_hash == key_hash)
        )
        orm = result.scalar_one_or_none()
        logger.info("api_key_repository.get_by_key.completed", found=orm is not None)
        return (
            ApiKey(user_id=orm.user_id, key_hash=orm.key_hash, created_at=orm.created_at)
            if orm
            else None
        )

    async def add(self, api_key: ApiKey) -> None:
        logger.info("api_key_repository.add.entering", user_id=str(api_key.user_id))
        async with write_transaction(self._session):
            self._session.add(
                ApiTokenORM(
                    user_id=api_key.user_id,
                    key_hash=api_key.key_hash,
                )
            )
        logger.info("api_key_repository.add.completed", user_id=str(api_key.user_id))

    async def delete_by_user(self, user_id: UUID) -> bool:
        logger.info("api_key_repository.delete_by_user.entering", user_id=str(user_id))
        async with write_transaction(self._session) as session:
            result = await session.execute(
                delete(ApiTokenORM).where(ApiTokenORM.user_id == user_id)
            )
        # DML-запрос в рантайме даёт CursorResult; для mypy — сужение типа.
        revoked = isinstance(result, CursorResult) and result.rowcount > 0
        logger.info(
            "api_key_repository.delete_by_user.completed",
            user_id=str(user_id),
            revoked=revoked,
        )
        return revoked
