"""RFC-009/INV-06-03: адаптер проверки доступности БД (SQL только в репозитории)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.ports import DatabaseProbe


class SqlDatabaseProbe(DatabaseProbe):
    """Выполняет `SELECT 1` в отдельной сессии; ошибка пробрасывается в use case."""

    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession]) -> None:
        self._sessionmaker = sessionmaker

    async def ping(self) -> None:
        async with self._sessionmaker() as session:
            await session.execute(text("SELECT 1"))
