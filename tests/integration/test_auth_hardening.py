# RFC-013/RFC-005: hardening-тесты auth/user — гонки вставки, истёкшие JWT,
# отсутствующий профиль, ротация API-ключей, claims/TTL и логи без PII.

import asyncio
import hashlib
from datetime import timedelta
from uuid import UUID, uuid4

import jwt as pyjwt
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.domain.entities import User, UserProfile
from app.infrastructure.config import Settings
from app.infrastructure.persistence.models import (
    ApiTokenORM,
    UserORM,
    UserProfileORM,
)
from app.infrastructure.persistence.repositories import (
    api_key_repository,
    token_repository,
    user_repository,
)
from app.infrastructure.persistence.repositories.user_repository import SqlUserRepository
from app.infrastructure.security import jwt as jwt_module
from app.infrastructure.security import password as password_module
from app.presentation.api import dependencies as dependencies_module
from app.presentation.api import exception_handlers as exception_handlers_module
from tests.conftest import TEST_PASSWORD
from tests.factories import RegisterPayloadFactory, seed_user


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


def _sign_token(
    app: FastAPI,
    user: dict[str, object],
    *,
    token_type: str,
    expires_delta: timedelta,
) -> str:
    """Подписывает JWT тестовым приватным ключом приложения (RFC-013-05)."""
    now = now_utc()
    payload = {
        "iss": "waytorest-api",
        "sub": str(user["id"]),
        "username": str(user["username"]),
        "jti": str(uuid4()),
        "token_type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    private_key = app.state.settings.jwt_private_key_path.read_text(encoding="utf-8")
    token: str = pyjwt.encode(payload, private_key, algorithm="RS256")
    return token


def _settings_with_ttl(
    database_url: str,
    jwt_key_paths: tuple,
    **overrides: int,
) -> Settings:
    return Settings(
        database_url=SecretStr(database_url),
        jwt_private_key_path=jwt_key_paths[0],
        jwt_public_key_path=jwt_key_paths[1],
        **overrides,
    )


async def test_register_insert_race_returns_resource_conflict(
    client: AsyncClient,
    new_user_payload,
    registered_user: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-F-01: гонка «проверка прошла — вставка упала» даёт 409 RESOURCE_CONFLICT."""
    payload = new_user_payload()
    payload["username"] = str(registered_user["username"])
    recorder = RecordingLogger()
    monkeypatch.setattr(user_repository, "logger", recorder)

    async def _always_missing(_self: object, _value: str) -> None:
        return None

    # Имитируем гонку: предварительные проверки уникальности не видят
    # конкурента, поэтому вставка упирается в UNIQUE-индекс.
    monkeypatch.setattr(SqlUserRepository, "get_by_username", _always_missing)
    monkeypatch.setattr(SqlUserRepository, "get_by_email", _always_missing)

    response = await client.post("/api/v2/auth/register", json=payload)

    assert response.status_code == 409, response.text
    assert response.json()["error_code"] == "RESOURCE_CONFLICT"
    integrity_errors = [
        fields
        for event, fields in recorder.entries
        if event == "user_repository.add.integrity_error"
    ]
    assert len(integrity_errors) == 1
    assert integrity_errors[0]["exc_info"] is True


async def test_repository_unique_violation_raises_resource_conflict(
    db_session: AsyncSession,
) -> None:
    """INV-F-01: IntegrityError в SqlUserRepository.add маппится в RESOURCE_CONFLICT."""
    existing = await seed_user(db_session)
    now = now_utc()
    user = User(
        id=uuid4(),
        username=existing.username,
        email=f"{uuid4().hex}@example.com",
        hashed_password=existing.hashed_password,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    profile = UserProfile(
        user_id=user.id,
        country=None,
        region=None,
        republic=None,
        city=None,
        time_zone=None,
        updated_at=now,
    )

    with pytest.raises(DomainError) as exc_info:
        await SqlUserRepository(db_session).add(user, profile)

    assert exc_info.value.error_code == "RESOURCE_CONFLICT"
    assert exc_info.value.status_code == 409


async def test_expired_access_token_rejected_by_verify(
    app: FastAPI,
    client: AsyncClient,
    registered_user: dict[str, object],
) -> None:
    token = _sign_token(
        app,
        registered_user,
        token_type="access",
        expires_delta=timedelta(minutes=-1),
    )
    response = await client.post("/api/v2/token/verify", json={"token": token})
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_EXPIRED"


async def test_expired_refresh_token_rejected_by_refresh(
    app: FastAPI,
    client: AsyncClient,
    registered_user: dict[str, object],
) -> None:
    token = _sign_token(
        app,
        registered_user,
        token_type="refresh",
        expires_delta=timedelta(hours=-1),
    )
    response = await client.post("/api/v2/token/refresh", json={"refresh_token": token})
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_EXPIRED"


async def test_expired_access_token_rejected_by_protected_endpoint(
    app: FastAPI,
    client: AsyncClient,
    registered_user: dict[str, object],
) -> None:
    token = _sign_token(
        app,
        registered_user,
        token_type="access",
        expires_delta=timedelta(minutes=-1),
    )
    response = await client.get(
        "/api/v2/user/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_EXPIRED"


async def test_access_and_refresh_token_claims_and_ttl(
    app: FastAPI,
    auth_tokens: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    """INV-F-03: claims, TTL по умолчанию и отсутствие утечки секретов."""
    public_key = app.state.settings.jwt_public_key_path.read_text(encoding="utf-8")
    expected_claims = {"iss", "sub", "username", "jti", "token_type", "iat", "exp"}
    decode_options = {"require": sorted(expected_claims)}

    access = pyjwt.decode(
        auth_tokens["access_token"],
        public_key,
        algorithms=["RS256"],
        issuer="waytorest-api",
        options=decode_options,
    )
    refresh = pyjwt.decode(
        auth_tokens["refresh_token"],
        public_key,
        algorithms=["RS256"],
        issuer="waytorest-api",
        options=decode_options,
    )

    assert set(access) == expected_claims
    assert set(refresh) == expected_claims
    assert access["token_type"] == "access"
    assert refresh["token_type"] == "refresh"
    assert access["sub"] == str(registered_user["id"])
    assert refresh["sub"] == str(registered_user["id"])
    assert access["username"] == registered_user["username"]
    assert access["jti"] != refresh["jti"]

    # RFC-013-05/api-v2 §2.2: access по умолчанию 15 минут, refresh — 24 часа.
    assert app.state.settings.jwt_access_token_minutes == 15
    assert app.state.settings.jwt_refresh_token_hours == 24
    assert access["exp"] - access["iat"] == 15 * 60
    assert refresh["exp"] - refresh["iat"] == 24 * 60 * 60

    serialized = repr((access, refresh))
    assert TEST_PASSWORD not in serialized
    assert "hashed_password" not in serialized
    assert "api_key" not in serialized


def test_jwt_ttl_settings_enforce_rfc_and_api_v2_limits(
    database_url: str,
    jwt_key_paths: tuple,
) -> None:
    maximum = _settings_with_ttl(
        database_url,
        jwt_key_paths,
        jwt_access_token_minutes=1440,
        jwt_refresh_token_hours=24,
    )
    assert maximum.jwt_access_token_minutes == 1440
    assert maximum.jwt_refresh_token_hours == 24

    minimum = _settings_with_ttl(
        database_url,
        jwt_key_paths,
        jwt_access_token_minutes=1,
        jwt_refresh_token_hours=1,
    )
    assert minimum.jwt_access_token_minutes == 1
    assert minimum.jwt_refresh_token_hours == 1

    for overrides in (
        {"jwt_access_token_minutes": 0},
        {"jwt_access_token_minutes": 1441},
        {"jwt_refresh_token_hours": 25},
    ):
        with pytest.raises(ValidationError):
            _settings_with_ttl(database_url, jwt_key_paths, **overrides)


async def test_me_missing_profile_returns_profile_not_found(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with isolated_sessionmaker() as session:
        await session.execute(
            delete(UserProfileORM).where(UserProfileORM.user_id == UUID(str(registered_user["id"])))
        )
        await session.commit()

    response = await client.get("/api/v2/user/me", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["error_code"] == "PROFILE_NOT_FOUND"


async def test_api_key_rotation_invalidates_previous_key(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    first = await client.post("/api/v2/user/api-key", headers=auth_headers)
    assert first.status_code == 201, first.text
    old_key = first.json()["key"]
    old_headers = {"Authorization": f"Token {old_key}"}
    assert (await client.get("/api/v2/user/me", headers=old_headers)).status_code == 200

    second = await client.post("/api/v2/user/api-key", headers=auth_headers)
    assert second.status_code == 201, second.text
    new_key = second.json()["key"]
    assert new_key != old_key

    old_response = await client.get("/api/v2/user/me", headers=old_headers)
    assert old_response.status_code == 401
    assert old_response.json()["error_code"] == "INVALID_API_KEY"

    new_response = await client.get(
        "/api/v2/user/me",
        headers={"Authorization": f"Token {new_key}"},
    )
    assert new_response.status_code == 200, new_response.text


async def test_concurrent_api_key_creation_returns_consistent_results(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    """INV-F-06/BR-08: конкурентный POST API-ключа согласован.

    БД не гарантирует уникальность api_tokens(user_id) (DEF-007), поэтому при
    гонке может остаться два ключа. Проверяем, что каждый выданный ключ
    действует тогда и только тогда, когда его хеш сохранён.
    """
    original_sessionmaker = app.state.sessionmaker
    real_sessionmaker = async_sessionmaker(app.state.engine, expire_on_commit=False)
    app.state.sessionmaker = real_sessionmaker
    user_id: UUID | None = None
    try:
        payload = RegisterPayloadFactory.build()
        registered = await client.post("/api/v2/auth/register", json=payload)
        assert registered.status_code == 201, registered.text
        user_id = UUID(str(registered.json()["id"]))

        login = await client.post(
            "/api/v2/auth/login",
            json={"login": payload["username"], "password": TEST_PASSWORD},
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        responses = await asyncio.gather(
            client.post("/api/v2/user/api-key", headers=headers),
            client.post("/api/v2/user/api-key", headers=headers),
        )
        assert [response.status_code for response in responses] == [201, 201], [
            response.text for response in responses
        ]
        keys = [response.json()["key"] for response in responses]
        assert len(set(keys)) == 2

        async with real_sessionmaker() as session:
            result = await session.execute(
                select(ApiTokenORM).where(ApiTokenORM.user_id == user_id)
            )
            stored_hashes = {row.key_hash for row in result.scalars().all()}

        assert 1 <= len(stored_hashes) <= len(keys)
        for key in keys:
            key_hash = hashlib.sha256(key.encode("utf-8")).hexdigest()
            response = await client.get(
                "/api/v2/user/me",
                headers={"Authorization": f"Token {key}"},
            )
            if key_hash in stored_hashes:
                assert response.status_code == 200, response.text
            else:
                assert response.status_code == 401
                assert response.json()["error_code"] == "INVALID_API_KEY"
    finally:
        async with real_sessionmaker() as session:
            if user_id is not None:
                await session.execute(delete(UserORM).where(UserORM.id == user_id))
            await session.commit()
        app.state.sessionmaker = original_sessionmaker


async def test_auth_user_logs_do_not_contain_pii_or_secrets(
    client: AsyncClient,
    new_user_payload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-F-09/AC-18: логи register/login/refresh/logout/profile/api-key без PII."""
    recorder = RecordingLogger()
    for module in (
        dependencies_module,
        jwt_module,
        password_module,
        user_repository,
        api_key_repository,
        token_repository,
        exception_handlers_module,
    ):
        monkeypatch.setattr(module, "logger", recorder)

    # Неуспешная валидация и неуспешный логин тоже не должны светить значения.
    invalid_payload = new_user_payload()
    invalid_password = "sh0rt!"
    invalid_payload["password"] = invalid_password
    invalid = await client.post("/api/v2/auth/register", json=invalid_payload)
    assert invalid.status_code == 422

    payload = new_user_payload()
    password = str(payload["password"])
    username = str(payload["username"])
    email = str(payload["email"])
    wrong_password = f"Wr0ng-{uuid4().hex}"
    bad_login = await client.post(
        "/api/v2/auth/login",
        json={"login": username, "password": wrong_password},
    )
    assert bad_login.status_code == 401

    registered = await client.post("/api/v2/auth/register", json=payload)
    assert registered.status_code == 201, registered.text
    login = await client.post(
        "/api/v2/auth/login",
        json={"login": email, "password": password},
    )
    assert login.status_code == 200, login.text
    login_tokens = login.json()
    access_token = login_tokens["access_token"]
    refresh_token = login_tokens["refresh_token"]

    refreshed = await client.post(
        "/api/v2/token/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refreshed.status_code == 200, refreshed.text
    refreshed_tokens = refreshed.json()
    new_access_token = refreshed_tokens["access_token"]
    new_refresh_token = refreshed_tokens["refresh_token"]
    access_headers = {"Authorization": f"Bearer {new_access_token}"}

    profile = await client.patch(
        "/api/v2/user/profile",
        headers=access_headers,
        json={"city": "Казань"},
    )
    assert profile.status_code == 200, profile.text

    created = await client.post("/api/v2/user/api-key", headers=access_headers)
    assert created.status_code == 201, created.text
    api_key = created.json()["key"]
    metadata = await client.get("/api/v2/user/api-key", headers=access_headers)
    assert metadata.status_code == 200, metadata.text

    logout = await client.post("/api/v2/auth/logout", headers=access_headers)
    assert logout.status_code == 200, logout.text

    serialized = "\n".join(f"{event} {fields!r}" for event, fields in recorder.entries)
    for secret in (
        password,
        invalid_password,
        wrong_password,
        username,
        email,
        access_token,
        refresh_token,
        new_access_token,
        new_refresh_token,
        api_key,
    ):
        assert secret not in serialized

    events = {event for event, _ in recorder.entries}
    assert {
        "register.completed",
        "authenticate.completed",
        "refresh_token.completed",
        "update_profile.completed",
        "create_api_key.completed",
        "get_api_key.completed",
        "logout.completed",
    } <= events
