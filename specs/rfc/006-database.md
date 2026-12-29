# RFC-006: Работа с БД

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/infrastructure/persistence/`, `migrations/`
- **Зависимости:** RFC-003 (FastAPI), RFC-004 (Конфигурация)

## 1. Стек
- **Драйвер:** `asyncpg` (только async)
- **ORM:** SQLAlchemy 2.0+ в async-режиме
- **Миграции:** Alembic (обязательно, `create_all()` запрещен)
- **Пул:** `create_async_engine` с `pool_size` из `settings.db_pool_size`

## 2. Структура

- `app/infrastructure/persistence/database.py` — `build_engine`, `build_sessionmaker`,
  `write_transaction`, `session_scope`;
- `app/infrastructure/persistence/models.py` — ORM-модели;
- `app/infrastructure/persistence/repositories/` — SQL только здесь (INV-06-03);
- `app/infrastructure/persistence/unit_of_work.py` — `SqlAlchemyUnitOfWork`;
- `migrations/` — окружение Alembic и версии миграций.

## 3. Сессия через DI (не через глобал!)
```python
# app/infrastructure/persistence/database.py
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

def build_engine(database_url: str, *, pool_size: int = 10) -> AsyncEngine:
    return create_async_engine(database_url, echo=False, pool_pre_ping=True, pool_size=pool_size)

def build_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)

# app/presentation/api/dependencies.py
async def get_session(request: Request):
    sessionmaker = request.app.state.sessionmaker
    async with sessionmaker() as session:
        yield session
```

## 4. Репозиторий (паттерн)
```python
# app/infrastructure/persistence/repositories/user_repository.py
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.persistence.models import UserORM

class SqlUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
    
    async def get_by_id(self, user_id: UUID) -> User | None:
        result = await self._session.execute(select(UserORM).where(UserORM.id == user_id))
        orm = result.scalar_one_or_none()
        return _to_domain_user(orm) if orm else None
```

## 5. Инварианты
- **INV-06-01:** Запрещен синхронный `sqlalchemy` (без `async`). Только `asyncpg`.
- **INV-06-02:** Запрещен `Base.metadata.create_all()`. Только Alembic-миграции.
- **INV-06-03:** SQL-запросы только в репозиториях, не в сервисах и не в роутерах.
- **INV-06-04:** Сессия БД передается через DI (`Depends(get_session)`), не через глобал.
- **INV-06-05:** ORM-модели НЕ возвращаются из сервисов. Только DTO/Pydantic-схемы.
- **INV-06-06:** Все изменения БД — в явных транзакциях (`async with session.begin()`).
