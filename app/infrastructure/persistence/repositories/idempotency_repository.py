# RFC-010: SQL-хранилище ключей идемпотентности (TTL, привязка к scope).

from datetime import datetime

from sqlalchemy import CursorResult, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports import IdempotencyRecord
from app.core.time import now_utc
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import IdempotencyKeyORM

logger = get_logger(__name__)


class SqlIdempotencyStore:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, scope: str, key: str) -> IdempotencyRecord | None:
        result = await self._session.execute(
            select(IdempotencyKeyORM).where(
                IdempotencyKeyORM.scope == scope,
                IdempotencyKeyORM.key == key,
            )
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            return None
        if orm.expires_at <= now_utc():
            await self.delete(scope, key)
            return None
        return IdempotencyRecord(
            scope=orm.scope,
            key=orm.key,
            request_hash=orm.request_hash,
            status_code=orm.status_code,
            response_body=orm.response_body,
            response_headers=orm.response_headers,
            expires_at=orm.expires_at,
        )

    async def reserve(self, scope: str, key: str, request_hash: str, expires_at: datetime) -> bool:
        try:
            async with write_transaction(self._session):
                self._session.add(
                    IdempotencyKeyORM(
                        scope=scope,
                        key=key,
                        request_hash=request_hash,
                        expires_at=expires_at,
                    )
                )
        except IntegrityError:
            # Ключ уже зарезервирован (в т.ч. параллельным запросом).
            return False
        return True

    async def complete(
        self,
        scope: str,
        key: str,
        *,
        status_code: int,
        body: bytes,
        headers: list[list[str]],
    ) -> None:
        async with write_transaction(self._session):
            result = await self._session.execute(
                select(IdempotencyKeyORM).where(
                    IdempotencyKeyORM.scope == scope,
                    IdempotencyKeyORM.key == key,
                )
            )
            orm = result.scalar_one_or_none()
            if orm is None:
                logger.warning("idempotency.complete.row_missing", scope=scope)
                return
            orm.status_code = status_code
            orm.response_body = body
            orm.response_headers = headers

    async def delete(self, scope: str, key: str) -> None:
        async with write_transaction(self._session):
            await self._session.execute(
                delete(IdempotencyKeyORM).where(
                    IdempotencyKeyORM.scope == scope,
                    IdempotencyKeyORM.key == key,
                )
            )

    async def purge_expired(self) -> int:
        async with write_transaction(self._session) as session:
            result = await session.execute(
                delete(IdempotencyKeyORM).where(IdempotencyKeyORM.expires_at <= now_utc())
            )
        return int(result.rowcount) if isinstance(result, CursorResult) else 0
