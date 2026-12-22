# RFC-006: Unit of Work на базе AsyncSession (граница транзакции на use case).

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.persistence.database import UOW_ACTIVE_KEY


class SqlAlchemyUnitOfWork:
    """Одна транзакция на use case; при ошибке откатывает все операции."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[None]:
        # Закрываем неявную транзакцию (например, чтение в auth-зависимости)
        # до начала UoW, не фиксируя её.
        if self._session.in_transaction():
            await self._session.rollback()
        async with self._session.begin():
            self._session.info[UOW_ACTIVE_KEY] = True
            try:
                yield
            finally:
                self._session.info.pop(UOW_ACTIVE_KEY, None)
