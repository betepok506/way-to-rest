# RFC-003: пользователь — профиль, текущий пользователь, API-ключи (схема `Token <key>`).

import hashlib
from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.persistence.models import ApiTokenORM, UserORM


async def test_me_requires_auth(client: AsyncClient) -> None:
    response = await client.get("/api/v2/user/me")
    assert response.status_code == 401
    assert response.json()["error_code"] == "NOT_AUTHENTICATED"


async def test_me_returns_user_and_profile(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    response = await client.get("/api/v2/user/me", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user"]["id"] == registered_user["id"]
    assert body["user"]["username"] == registered_user["username"]
    assert body["profile"] is not None
    assert body["profile"]["time_zone"]
    assert body["profile"]["category"] == {"code": "AMATEUR", "name": "Любитель"}
    assert body["is_admin"] is False


async def test_me_via_api_key_scheme(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    # Принцип wger: API-ключ передаётся заголовком `Token <key>`.
    key_response = await client.post("/api/v2/user/api-key", headers=auth_headers)
    assert key_response.status_code == 201, key_response.text
    key = key_response.json()["key"]

    response = await client.get("/api/v2/user/me", headers={"Authorization": f"Token {key}"})
    assert response.status_code == 200, response.text


async def test_update_profile(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    patch = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={"city": "Казань", "country": "Россия", "time_zone": "Europe/Moscow"},
    )
    assert patch.status_code == 200, patch.text
    assert patch.json()["city"] == "Казань"

    me = await client.get("/api/v2/user/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["profile"]["city"] == "Казань"


async def test_update_profile_requires_auth(client: AsyncClient) -> None:
    response = await client.patch("/api/v2/user/profile", json={"city": "Тюмень"})
    assert response.status_code == 401


async def test_update_profile_names_and_category(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    updated = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={
            "last_name": "Петров",
            "first_name": "Пётр",
            "middle_name": "Петрович",
            "category": "PROFESSIONAL",
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["last_name"] == "Петров"
    assert body["first_name"] == "Пётр"
    assert body["middle_name"] == "Петрович"
    assert body["category"] == {
        "code": "PROFESSIONAL",
        "name": "Профессионал",
    }

    me = await client.get("/api/v2/user/me", headers=auth_headers)
    assert me.status_code == 200, me.text
    assert me.json()["profile"]["category"]["code"] == "PROFESSIONAL"

    cleared = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={"clear_fields": ["first_name", "last_name", "middle_name"]},
    )
    assert cleared.status_code == 200, cleared.text
    cleared_body = cleared.json()
    assert cleared_body["last_name"] is None
    assert cleared_body["first_name"] is None
    assert cleared_body["middle_name"] is None
    assert cleared_body["category"]["code"] == "PROFESSIONAL"


async def test_update_profile_rejects_unknown_category(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={"category": "UNKNOWN"},
    )
    assert response.status_code == 422, response.text
    assert response.json()["error_code"] == "VALIDATION_ERROR"
    assert response.json()["details"]["errors"][0]["loc"][-1] == "category"


async def test_update_profile_clears_fields(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    filled = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={
            "country": "Россия",
            "city": "Казань",
            "time_zone": "Europe/Moscow",
        },
    )
    assert filled.status_code == 200, filled.text

    cleared = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={"clear_fields": ["city", "time_zone"]},
    )
    assert cleared.status_code == 200, cleared.text
    body = cleared.json()
    assert body["country"] == "Россия"
    assert body["city"] is None
    assert body["time_zone"] is None

    conflict = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={"city": "Москва", "clear_fields": ["city"]},
    )
    assert conflict.status_code == 422
    assert conflict.json()["error_code"] == "VALIDATION_ERROR"


async def test_update_profile_rejects_invalid_time_zone(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    response = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={"time_zone": "Mars/Olympus"},
    )
    assert response.status_code == 422, response.text
    assert response.json()["error_code"] == "INVALID_TIME_ZONE"

    me = await client.get("/api/v2/user/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["profile"]["time_zone"] == "Europe/Moscow"


async def test_update_profile_enforces_max_length(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    for field, value in (
        ("country", "я" * 101),
        ("region", "я" * 101),
        ("republic", "я" * 101),
        ("city", "я" * 101),
        ("time_zone", "x" * 65),
    ):
        response = await client.patch(
            "/api/v2/user/profile",
            headers=auth_headers,
            json={field: value},
        )
        assert response.status_code == 422, (field, response.text)
        assert response.json()["error_code"] == "VALIDATION_ERROR"


async def test_api_key_create_returns_new_key(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    old = await client.post("/api/v2/user/api-key", headers=auth_headers)
    assert old.status_code == 201, old.text
    old_key = old.json()["key"]

    created = await client.post("/api/v2/user/api-key", headers=auth_headers)
    assert created.status_code == 201, created.text
    new_key = created.json()["key"]
    assert new_key != old_key

    current = await client.get("/api/v2/user/api-key", headers=auth_headers)
    assert current.status_code == 200, current.text
    # Секрет больше не возвращается: только метаданные.
    assert "key" not in current.json()
    assert "created_at" in current.json()


async def test_api_key_revoke_twice_returns_404(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = await client.post("/api/v2/user/api-key", headers=auth_headers)
    assert created.status_code == 201, created.text

    first = await client.delete("/api/v2/user/api-key", headers=auth_headers)
    assert first.status_code == 200, first.text

    second = await client.delete("/api/v2/user/api-key", headers=auth_headers)
    assert second.status_code == 404
    assert second.json()["error_code"] == "API_KEY_NOT_FOUND"


async def test_revoked_api_key_is_rejected(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    key_response = await client.post("/api/v2/user/api-key", headers=auth_headers)
    assert key_response.status_code == 201, key_response.text
    key = key_response.json()["key"]

    revoked = await client.delete("/api/v2/user/api-key", headers=auth_headers)
    assert revoked.status_code == 200

    response = await client.get("/api/v2/user/me", headers={"Authorization": f"Token {key}"})
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_API_KEY"


async def test_new_user_has_no_api_key_until_created(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    # RFC-013: ключ не создаётся неявно при регистрации.
    response = await client.get("/api/v2/user/api-key", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["error_code"] == "API_KEY_NOT_FOUND"


async def test_api_key_stored_as_hash(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    created = await client.post("/api/v2/user/api-key", headers=auth_headers)
    assert created.status_code == 201, created.text
    raw_key = created.json()["key"]
    expected_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    result = await db_session.execute(
        select(ApiTokenORM).where(ApiTokenORM.key_hash == expected_hash)
    )
    orm = result.scalar_one_or_none()
    assert orm is not None
    assert orm.key_hash != raw_key


async def test_protected_endpoint_rejects_deactivated_user(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    db_session: AsyncSession,
) -> None:
    await db_session.execute(
        update(UserORM)
        .where(UserORM.id == UUID(str(registered_user["id"])))
        .values(is_active=False)
    )
    await db_session.commit()

    response = await client.get("/api/v2/user/me", headers=auth_headers)
    assert response.status_code == 403
    assert response.json()["error_code"] == "USER_INACTIVE"


async def test_protected_endpoint_rejects_deleted_user(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    db_session: AsyncSession,
) -> None:
    await db_session.execute(delete(UserORM).where(UserORM.id == UUID(str(registered_user["id"]))))
    await db_session.commit()

    response = await client.get("/api/v2/user/me", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["error_code"] == "USER_NOT_FOUND"


async def test_protected_endpoint_rejects_refresh_token_as_bearer(
    client: AsyncClient,
    auth_tokens: dict[str, str],
) -> None:
    response = await client.get(
        "/api/v2/user/me",
        headers={"Authorization": f"Bearer {auth_tokens['refresh_token']}"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "TOKEN_TYPE_INVALID"
