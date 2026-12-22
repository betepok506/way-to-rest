# RFC-006/RFC-013: хранилище refresh-токенов (outstanding + blacklist),
# принцип SimpleJWT/wger: ротация с погасанием старого токена.

from uuid import UUID, uuid4

from sqlalchemy import CursorResult, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import now_utc
from app.domain.entities import BlacklistedToken, OutstandingToken
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import (
    BlacklistedTokenORM,
    OutstandingTokenORM,
)

logger = get_logger(__name__)


class SqlRefreshTokenStore:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, record: OutstandingToken) -> None:
        logger.info("token_store.add.entering", jti=record.jti, user_id=str(record.user_id))
        async with write_transaction(self._session):
            self._session.add(
                OutstandingTokenORM(
                    user_id=record.user_id,
                    jti=record.jti,
                    expires_at=record.expires_at,
                )
            )
        logger.info("token_store.add.completed", jti=record.jti)

    async def get_active(self, jti: str) -> OutstandingToken | None:
        """Токен числится в outstanding, не истёк и не в blacklist."""
        logger.info("token_store.get_active.entering", jti=jti)
        blacklisted = select(BlacklistedTokenORM.jti).where(BlacklistedTokenORM.jti == jti)
        result = await self._session.execute(
            select(OutstandingTokenORM).where(
                OutstandingTokenORM.jti == jti,
                OutstandingTokenORM.expires_at > now_utc(),
                ~blacklisted.exists(),
            )
        )
        orm = result.scalar_one_or_none()
        logger.info("token_store.get_active.completed", jti=jti, active=orm is not None)
        if orm is None:
            return None
        return OutstandingToken(user_id=orm.user_id, jti=orm.jti, expires_at=orm.expires_at)

    async def blacklist(self, jti: str) -> BlacklistedToken | None:
        logger.info("token_store.blacklist.entering", jti=jti)
        result = await self._session.execute(
            select(OutstandingTokenORM).where(OutstandingTokenORM.jti == jti)
        )
        outstanding = result.scalar_one_or_none()
        if outstanding is None:
            logger.warning("token_store.blacklist.not_outstanding", jti=jti)
            return None

        expires_at = outstanding.expires_at
        try:
            async with write_transaction(self._session) as session:
                session.add(BlacklistedTokenORM(jti=jti, expires_at=expires_at))
                await session.flush()
        except IntegrityError:
            # Уже в blacklist — идемпотентно (транзакция откачена выходом из write_transaction).
            logger.info("token_store.blacklist.duplicate", jti=jti)
            return None
        logger.info("token_store.blacklist.completed", jti=jti)
        return BlacklistedToken(jti=jti, expires_at=expires_at)

    async def blacklist_all_for_user(self, user_id: UUID) -> int:
        """Logout: гасит все активные refresh-токены пользователя."""
        logger.info("token_store.blacklist_all.entering", user_id=str(user_id))
        blacklisted = select(BlacklistedTokenORM.jti).where(
            BlacklistedTokenORM.jti == OutstandingTokenORM.jti
        )
        result = await self._session.execute(
            select(OutstandingTokenORM).where(
                OutstandingTokenORM.user_id == user_id,
                OutstandingTokenORM.expires_at > now_utc(),
                ~blacklisted.exists(),
            )
        )
        rows = list(result.scalars().all())
        jtis = [row.jti for row in rows]
        expires = {row.jti: row.expires_at for row in rows}
        inserted = 0
        if jtis:
            statement = (
                pg_insert(BlacklistedTokenORM)
                .values(
                    [
                        {
                            "id": uuid4(),
                            "jti": jti,
                            "expires_at": expires[jti],
                        }
                        for jti in jtis
                    ]
                )
                # Идемпотентно при параллельном logout: дубликаты пропускаются.
                .on_conflict_do_nothing(index_elements=["jti"])
            )
            async with write_transaction(self._session) as session:
                insert_result = await session.execute(statement)
            inserted = int(insert_result.rowcount) if isinstance(insert_result, CursorResult) else 0
        logger.info(
            "token_store.blacklist_all.completed",
            user_id=str(user_id),
            revoked=inserted,
        )
        return inserted
