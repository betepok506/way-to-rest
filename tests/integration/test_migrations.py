"""AC-08 FEAT-001/RFC-006: миграции применяются, соответствуют моделям и откатываются.

Тест поднимает отдельный ephemeral PostgreSQL, чтобы проверка схемы не зависела
от общей тестовой БД и не изменяла её. ALEMBIC_DATABASE_URL временно
переопределяется с восстановлением после теста.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from testcontainers.community.postgres import PostgresContainer

from app.infrastructure.config import get_settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def _alembic_database_url(database_url: str) -> Iterator[None]:
    """Временно направляет Alembic на отдельную БД и возвращает настройки обратно."""
    previous = os.environ.get("ALEMBIC_DATABASE_URL")
    os.environ["ALEMBIC_DATABASE_URL"] = database_url
    # env.py читает настройки через get_settings(); сбрасываем кэш, чтобы
    # временный URL не перекрылся значением общей тестовой БД.
    get_settings.cache_clear()
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("ALEMBIC_DATABASE_URL", None)
        else:
            os.environ["ALEMBIC_DATABASE_URL"] = previous
        get_settings.cache_clear()


def _alembic_config() -> Config:
    return Config(str(PROJECT_ROOT / "alembic.ini"))


async def _insert_legacy_profile(database_url: str) -> UUID:
    """Профиль до миграции FEAT-015: категория должна заполниться при upgrade."""
    user_id = uuid4()
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO users (id, username, email, hashed_password) "
                    "VALUES (:id, :username, :email, :hashed_password)"
                ),
                {
                    "id": user_id,
                    "username": f"legacy_{user_id.hex[:8]}",
                    "email": f"legacy_{user_id.hex[:8]}@example.com",
                    "hashed_password": "legacy-hash",
                },
            )
            await connection.execute(
                text("INSERT INTO user_profiles (user_id, city) VALUES (:id, :city)"),
                {"id": user_id, "city": "Москва"},
            )
    finally:
        await engine.dispose()
    return user_id


async def _profile_category_code(database_url: str, user_id: UUID) -> str | None:
    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as connection:
            result = await connection.execute(
                text(
                    "SELECT pc.code FROM user_profiles up "
                    "JOIN participant_categories pc ON pc.id = up.category_id "
                    "WHERE up.user_id = :id"
                ),
                {"id": user_id},
            )
            return result.scalar_one_or_none()
    finally:
        await engine.dispose()


def test_migrations_upgrade_check_downgrade_upgrade(postgres_image: str) -> None:
    """AC-08: upgrade head -> check -> downgrade -1 -> upgrade head на чистой БД."""
    with PostgresContainer(postgres_image) as ephemeral_postgres:
        database_url = ephemeral_postgres.get_connection_url(driver="asyncpg")
        with _alembic_database_url(database_url):
            alembic_config = _alembic_config()
            command.upgrade(alembic_config, "b1c2d3e4f5a6")
            legacy_user_id = asyncio.run(_insert_legacy_profile(database_url))
            command.upgrade(alembic_config, "head")
            command.check(alembic_config)
            assert asyncio.run(_profile_category_code(database_url, legacy_user_id)) == "AMATEUR"
            command.downgrade(alembic_config, "-1")
            command.upgrade(alembic_config, "head")
