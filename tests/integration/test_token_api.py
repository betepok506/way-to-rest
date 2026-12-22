# RFC-013: жизненный цикл токенов — refresh (rotation) и verify.

from httpx import AsyncClient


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
