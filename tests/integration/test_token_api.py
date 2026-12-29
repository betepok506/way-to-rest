# RFC-013: жизненный цикл токенов — refresh (rotation) и verify.

import asyncio
from uuid import UUID

from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.infrastructure.persistence.models import BlacklistedTokenORM, UserORM
from tests.conftest import TEST_PASSWORD
from tests.factories import RegisterPayloadFactory


async def test_refresh_rotates_tokens(client: AsyncClient, auth_tokens: dict[str, str]) -> None:
    response = await client.post(
        "/api/v2/token/refresh", json={"refresh_token": auth_tokens["refresh_token"]}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "Bearer"
    assert body["access_token"] != auth_tokens["access_token"]
    assert body["refresh_token"] != auth_tokens["refresh_token"]


async def test_refresh_rejects_reused_token(
    client: AsyncClient, auth_tokens: dict[str, str]
) -> None:
    first = await client.post(
        "/api/v2/token/refresh", json={"refresh_token": auth_tokens["refresh_token"]}
    )
    assert first.status_code == 200, first.text

    # Старый refresh-токен после ротации отозван.
    second = await client.post(
        "/api/v2/token/refresh", json={"refresh_token": auth_tokens["refresh_token"]}
    )
    assert second.status_code == 401
    assert second.json()["error_code"] == "TOKEN_INVALID"


async def test_refresh_with_access_token_rejected(
    client: AsyncClient, auth_tokens: dict[str, str]
) -> None:
    response = await client.post(
        "/api/v2/token/refresh", json={"refresh_token": auth_tokens["access_token"]}
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_TYPE_INVALID"


async def test_refresh_garbage_token_rejected(client: AsyncClient) -> None:
    response = await client.post("/api/v2/token/refresh", json={"refresh_token": "not-a-jwt-token"})
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_INVALID"


async def test_verify_access_token(
    client: AsyncClient,
    auth_tokens: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    response = await client.post(
        "/api/v2/token/verify", json={"token": auth_tokens["access_token"]}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["valid"] is True
    assert body["user_id"] == registered_user["id"]
    assert body["username"] == registered_user["username"]
    assert body["token_type"] == "access"


async def test_verify_invalid_token_rejected(client: AsyncClient) -> None:
    response = await client.post("/api/v2/token/verify", json={"token": "garbage-token-value"})
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_INVALID"


async def test_verify_accepts_refresh_token(
    client: AsyncClient,
    auth_tokens: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    response = await client.post(
        "/api/v2/token/verify",
        json={"token": auth_tokens["refresh_token"]},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["valid"] is True
    assert body["token_type"] == "refresh"
    assert body["user_id"] == registered_user["id"]
    assert body["username"] == registered_user["username"]


async def test_concurrent_refresh_rotation_has_single_winner(
    app: FastAPI,
    client: AsyncClient,
) -> None:
    original_sessionmaker = app.state.sessionmaker
    real_sessionmaker = async_sessionmaker(app.state.engine, expire_on_commit=False)
    app.state.sessionmaker = real_sessionmaker
    user_id: UUID | None = None
    old_jti: str | None = None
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
        refresh_token = login.json()["refresh_token"]
        decoded = await app.state.token_issuer.decode(refresh_token)
        assert decoded.token is not None
        old_jti = decoded.token.jti

        results = await asyncio.gather(
            client.post("/api/v2/token/refresh", json={"refresh_token": refresh_token}),
            client.post("/api/v2/token/refresh", json={"refresh_token": refresh_token}),
        )
        statuses = sorted(response.status_code for response in results)
        assert statuses == [200, 401], [response.text for response in results]

        success = next(response for response in results if response.status_code == 200)
        failure = next(response for response in results if response.status_code == 401)
        assert failure.json()["error_code"] == "TOKEN_INVALID"
        assert success.json()["refresh_token"] != refresh_token

        verify = await client.post(
            "/api/v2/token/verify",
            json={"token": success.json()["access_token"]},
        )
        assert verify.status_code == 200, verify.text
        assert verify.json()["valid"] is True
    finally:
        async with real_sessionmaker() as session:
            if user_id is not None:
                await session.execute(delete(UserORM).where(UserORM.id == user_id))
            if old_jti is not None:
                await session.execute(
                    delete(BlacklistedTokenORM).where(BlacklistedTokenORM.jti == old_jti)
                )
            await session.commit()
        app.state.sessionmaker = original_sessionmaker
