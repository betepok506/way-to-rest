# RFC-003/RFC-013: auth-эндпоинты (register, login, logout).

from collections.abc import Callable

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.factories import TEST_PASSWORD, seed_user


async def test_register_creates_user(
    client: AsyncClient, new_user_payload: Callable[[], dict[str, str]]
) -> None:
    payload = new_user_payload()
    response = await client.post("/api/v2/auth/register", json=payload)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["username"] == payload["username"]
    assert body["email"] == payload["email"]
    assert body["is_active"] is True
    assert "id" in body
    assert "hashed_password" not in body


async def test_register_duplicate_username_conflict(
    client: AsyncClient,
    new_user_payload: Callable[[], dict[str, str]],
    registered_user: dict[str, object],
) -> None:
    payload = new_user_payload()
    payload["username"] = str(registered_user["username"])
    response = await client.post("/api/v2/auth/register", json=payload)
    assert response.status_code == 409
    assert response.json()["error_code"] == "USERNAME_TAKEN"


async def test_register_duplicate_email_conflict(
    client: AsyncClient,
    new_user_payload: Callable[[], dict[str, str]],
    registered_user: dict[str, object],
) -> None:
    payload = new_user_payload()
    payload["email"] = str(registered_user["email"])
    response = await client.post("/api/v2/auth/register", json=payload)
    assert response.status_code == 409
    assert response.json()["error_code"] == "EMAIL_TAKEN"


async def test_register_validation_error(
    client: AsyncClient, new_user_payload: Callable[[], dict[str, str]]
) -> None:
    # RFC-005: единый контракт ошибки — error_code/message/details/trace_id.
    payload = new_user_payload()
    payload["password"] = "x"  # короче минимума схемы
    response = await client.post("/api/v2/auth/register", json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert body["details"]["errors"]
    # INV-05-04: в details нет введённых значений (в т.ч. пароля).
    assert payload["password"] not in response.text
    assert "input" not in body["details"]["errors"][0]


async def test_register_duplicate_email_case_insensitive(
    client: AsyncClient,
    new_user_payload: Callable[[], dict[str, str]],
    registered_user: dict[str, object],
) -> None:
    # RFC-013-03: email нормализуется (lower) до проверки уникальности.
    payload = new_user_payload()
    payload["email"] = str(registered_user["email"]).upper()
    response = await client.post("/api/v2/auth/register", json=payload)
    assert response.status_code == 409
    assert response.json()["error_code"] == "EMAIL_TAKEN"


async def test_login_by_username(client: AsyncClient, registered_user: dict[str, object]) -> None:
    response = await client.post(
        "/api/v2/auth/login",
        json={"login": registered_user["username"], "password": TEST_PASSWORD},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "Bearer"
    assert body["access_token"]
    assert body["refresh_token"]


async def test_login_by_email(client: AsyncClient, registered_user: dict[str, object]) -> None:
    response = await client.post(
        "/api/v2/auth/login",
        json={"login": registered_user["email"], "password": TEST_PASSWORD},
    )
    assert response.status_code == 200, response.text


async def test_login_wrong_password(
    client: AsyncClient, registered_user: dict[str, object]
) -> None:
    response = await client.post(
        "/api/v2/auth/login",
        json={"login": registered_user["username"], "password": "WrongPass1!"},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_CREDENTIALS"


async def test_login_unknown_user(
    client: AsyncClient, new_user_payload: Callable[[], dict[str, str]]
) -> None:
    # Единая ошибка для неизвестного логина и неверного пароля (без user enumeration).
    payload = new_user_payload()
    response = await client.post(
        "/api/v2/auth/login",
        json={"login": payload["username"], "password": payload["password"]},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_CREDENTIALS"


async def test_login_inactive_user(client: AsyncClient, db_session: AsyncSession) -> None:
    user = await seed_user(db_session, is_active=False)
    response = await client.post(
        "/api/v2/auth/login",
        json={"login": user.username, "password": TEST_PASSWORD},
    )
    assert response.status_code == 403
    assert response.json()["error_code"] == "USER_INACTIVE"


async def test_logout_requires_auth(client: AsyncClient) -> None:
    response = await client.post("/api/v2/auth/logout")
    assert response.status_code == 401
    assert response.json()["error_code"] == "NOT_AUTHENTICATED"


async def test_logout_revokes_refresh_tokens(
    client: AsyncClient,
    auth_tokens: dict[str, str],
    auth_headers: dict[str, str],
) -> None:
    response = await client.post("/api/v2/auth/logout", headers=auth_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["revoked_tokens"] >= 1

    # Отозванный refresh-токен больше не проходит ротацию.
    refresh = await client.post(
        "/api/v2/token/refresh", json={"refresh_token": auth_tokens["refresh_token"]}
    )
    assert refresh.status_code == 401
    assert refresh.json()["error_code"] == "TOKEN_INVALID"


async def test_register_password_too_long_in_bytes(
    client: AsyncClient, new_user_payload: Callable[[], dict[str, str]]
) -> None:
    # bcrypt: максимум 72 байта; молчаливое обрезание запрещено.
    payload = new_user_payload()
    payload["password"] = "я" * 40  # 40 символов, но 80 байт UTF-8
    response = await client.post("/api/v2/auth/register", json=payload)
    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_ERROR"
