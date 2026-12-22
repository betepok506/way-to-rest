# E2E: полный пользовательский сценарий от регистрации до выхода.

from collections.abc import Callable

from httpx import AsyncClient


async def test_full_user_flow(
    client: AsyncClient,
    new_user_payload: Callable[[], dict[str, str]],
) -> None:
    payload = new_user_payload()

    # 1. Регистрация.
    registered = await client.post("/api/v2/auth/register", json=payload)
    assert registered.status_code == 201, registered.text
    user_id = registered.json()["id"]

    # 2. Логин получает пару токенов.
    login = await client.post(
        "/api/v2/auth/login",
        json={"login": payload["username"], "password": payload["password"]},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # 3. Текущий пользователь доступен.
    me = await client.get("/api/v2/user/me", headers=headers)
    assert me.status_code == 200, me.text
    assert me.json()["user"]["id"] == user_id

    # 4. Профиль обновляется.
    profile = await client.patch(
        "/api/v2/user/profile",
        headers=headers,
        json={"city": "Санкт-Петербург", "time_zone": "Europe/Moscow"},
    )
    assert profile.status_code == 200, profile.text
    assert profile.json()["city"] == "Санкт-Петербург"

    # 5. Создаётся API-ключ (схема `Token <key>`).
    created = await client.post("/api/v2/user/api-key", headers=headers)
    assert created.status_code == 201, created.text
    api_key = created.json()["key"]

    # 6. API-ключ работает для аутентификации.
    me_by_key = await client.get("/api/v2/user/me", headers={"Authorization": f"Token {api_key}"})
    assert me_by_key.status_code == 200, me_by_key.text

    # 7. Refresh ротирует пару токенов.
    refreshed = await client.post(
        "/api/v2/token/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200, refreshed.text
    new_tokens = refreshed.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    # 8. Выход отзывает refresh-токены.
    logout = await client.post(
        "/api/v2/auth/logout",
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert logout.status_code == 200, logout.text
    assert logout.json()["revoked_tokens"] >= 1

    # 9. Отозванный refresh больше не работает.
    rejected = await client.post(
        "/api/v2/token/refresh", json={"refresh_token": new_tokens["refresh_token"]}
    )
    assert rejected.status_code == 401
    assert rejected.json()["error_code"] == "TOKEN_INVALID"
