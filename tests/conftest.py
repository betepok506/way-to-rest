# RFC-011: интеграционные тесты.
# INV-11-02: только httpx.AsyncClient (ASGITransport), синхронный TestClient запрещён.
# INV-11-03: реальный Postgres через testcontainers.
# INV-11-05: изоляция тестов откатом транзакции.

import os
import subprocess
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from testcontainers.community.postgres import PostgresContainer

from app.infrastructure.config import Settings, get_settings
from app.presentation.main import create_app
from tests.factories import RegisterPayloadFactory

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_PASSWORD = "Str0ngPass!"
POSTGRES_IMAGE = "stoloto-postgres:17-postgis"


@pytest.fixture(scope="session")
def postgres_image() -> str:
    """Собирает локальный образ PostGIS, если его ещё нет."""
    inspection = subprocess.run(
        ["docker", "image", "inspect", POSTGRES_IMAGE],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if inspection.returncode != 0:
        build_env = os.environ.copy()
        build_env["DOCKER_BUILDKIT"] = "0"
        subprocess.run(
            [
                "docker",
                "build",
                "-t",
                POSTGRES_IMAGE,
                str(PROJECT_ROOT / "docker" / "postgres"),
            ],
            check=True,
            env=build_env,
        )
    return POSTGRES_IMAGE


@pytest.fixture(scope="session")
def postgres(postgres_image: str) -> PostgresContainer:
    """INV-11-03: контейнер PostgreSQL на всё время сессии тестов."""
    with PostgresContainer(postgres_image) as pg:
        yield pg


@pytest.fixture(scope="session")
def database_url(postgres: PostgresContainer) -> str:
    return postgres.get_connection_url(driver="asyncpg")


@pytest.fixture(scope="session", autouse=True)
def apply_migrations(database_url: str) -> None:
    """INV-G15/RFC-006: схема создаётся только Alembic-миграциями."""
    os.environ["ALEMBIC_DATABASE_URL"] = database_url
    # env.py читает настройки через get_settings(); сбрасываем кэш, чтобы
    # ALEMBIC_DATABASE_URL гарантированно перекрыл DATABASE_URL из .env.
    get_settings.cache_clear()
    alembic_cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    command.upgrade(alembic_cfg, "head")


@pytest.fixture(scope="session")
def jwt_key_paths(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """Отдельная пара JWT-ключей для тестов (не трогает рабочие keys/)."""
    key_dir = tmp_path_factory.mktemp("jwt-keys")
    return key_dir / "jwt_private.pem", key_dir / "jwt_public.pem"


def build_test_settings(
    database_url: str,
    key_paths: tuple[Path, Path],
    *,
    auth_rate_limit: int = 10_000,
    default_rate_limit: int = 10_000,
    environment: str = "development",
    idempotency_required_paths: list[str] | None = None,
    max_body_size_bytes: int = 1_048_576,
) -> Settings:
    """Settings для тестов: высокие лимиты, чтобы избежать flaky 429."""
    return Settings(
        database_url=SecretStr(database_url),
        environment=environment,
        jwt_private_key_path=key_paths[0],
        jwt_public_key_path=key_paths[1],
        rate_limit_per_minute=default_rate_limit,
        auth_rate_limit_per_minute=auth_rate_limit,
        log_level="WARNING",
        tracing_otlp_endpoint=None,
        idempotency_required_paths=(
            idempotency_required_paths
            if idempotency_required_paths is not None
            else ["POST /api/v2/communities", "POST /api/v2/workouts"]
        ),
        max_body_size_bytes=max_body_size_bytes,
    )


@pytest_asyncio.fixture
async def isolated_sessionmaker(
    database_url: str,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """INV-11-05: сессия привязана к внешней транзакции; откат после теста."""
    engine = create_async_engine(database_url, poolclass=NullPool)
    connection = await engine.connect()
    transaction = await connection.begin()
    factory = async_sessionmaker(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield factory
    finally:
        await transaction.rollback()
        await connection.close()
        await engine.dispose()


@pytest_asyncio.fixture
async def app(
    database_url: str,
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
    jwt_key_paths: tuple[Path, Path],
) -> AsyncIterator[FastAPI]:
    application = create_app(build_test_settings(database_url, jwt_key_paths))
    # Подменяем sessionmaker изолированным (общее соединение + откат).
    application.state.sessionmaker = isolated_sessionmaker
    yield application
    await application.state.engine.dispose()


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """INV-11-02: асинхронный клиент поверх ASGI-транспорта приложения."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http_client:
        yield http_client


@pytest_asyncio.fixture
async def db_session(
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Прямая сессия для seed-данных (INV-11-04: фабрики вместо хардкода)."""
    async with isolated_sessionmaker() as session:
        yield session


@pytest.fixture
def new_user_payload() -> Callable[[], dict[str, str]]:
    """Генератор уникальных данных регистрации (без хардкода)."""

    def _make() -> dict[str, str]:
        return RegisterPayloadFactory.build()

    return _make


@pytest.fixture
async def registered_user(
    client: AsyncClient,
    new_user_payload: Callable[[], dict[str, str]],
) -> dict[str, object]:
    """Зарегистрированный пользователь (ответ POST /register)."""
    response = await client.post("/api/v2/auth/register", json=new_user_payload())
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
async def auth_tokens(
    client: AsyncClient,
    registered_user: dict[str, object],
) -> dict[str, str]:
    """Пара JWT-токенов для зарегистрированного пользователя."""
    response = await client.post(
        "/api/v2/auth/login",
        json={"login": registered_user["username"], "password": TEST_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def auth_headers(auth_tokens: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {auth_tokens['access_token']}"}
