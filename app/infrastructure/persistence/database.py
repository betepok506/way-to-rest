# RFC-006: async SQLAlchemy (asyncpg). Сессия выдаётся через DI (RFC-003/006).

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

# Маркер активного Unit of Work в session.info: репозитории внутри UoW
# работают через savepoint, а коммит/откат выполняет сам UoW.
UOW_ACTIVE_KEY = "waytorest.uow_active"


def build_engine(database_url: str, *, pool_size: int = 10) -> AsyncEngine:
    """Создаёт async-движок. create_all() запрещён — только Alembic (INV-G15)."""
    return create_async_engine(
        database_url,
        echo=False,
        pool_pre_ping=True,
        pool_size=pool_size,
    )


def build_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def session_scope(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Контекст для фоновых задач: сессия с явным commit/rollback."""
    async with sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@asynccontextmanager
async def write_transaction(
    session: AsyncSession,
) -> AsyncIterator[AsyncSession]:
    """RFC-006-06: явная транзакция begin/commit для записи.

    Предшествующие SELECT-запросы autobegin'ят implicit-транзакцию;
    перед явным ``session.begin()`` её нужно закрыть (commit).
    Внутри активного Unit of Work (маркер в session.info) транзакция
    становится savepoint'ом: коммит/откат по-прежнему принадлежит UoW.
    Для сессии, присоединённой к внешней транзакции (тесты с savepoint),
    commit освобождает только savepoint и внешнюю транзакцию не трогает.
    """
    if session.info.get(UOW_ACTIVE_KEY):
        async with session.begin_nested():
            yield session
        return
    if session.in_transaction():
        await session.commit()
    async with session.begin():
        yield session
