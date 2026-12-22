# Общие helper-функции новых интеграционных тестов.

from datetime import UTC, datetime
from uuid import uuid4

from httpx import AsyncClient

from tests.conftest import TEST_PASSWORD
from tests.factories import EventPayloadFactory, RegisterPayloadFactory


def iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def idempotent(headers: dict[str, str]) -> dict[str, str]:
    return {**headers, "Idempotency-Key": f"test-{uuid4().hex}"}


async def register_user(
    client: AsyncClient,
    **profile: object,
) -> tuple[dict[str, object], dict[str, str]]:
    payload = RegisterPayloadFactory.build()
    payload.update(profile)
    created = await client.post("/api/v2/auth/register", json=payload)
    assert created.status_code == 201, created.text
    login = await client.post(
        "/api/v2/auth/login",
        json={"login": payload["username"], "password": TEST_PASSWORD},
    )
    assert login.status_code == 200, login.text
    tokens = login.json()
    return created.json(), {"Authorization": f"Bearer {tokens['access_token']}"}


async def get_sport_type_id(client: AsyncClient, code: str = "ATHLETICS") -> str:
    response = await client.get("/api/v2/sport-types", params={"limit": 100})
    assert response.status_code == 200, response.text
    for item in response.json()["items"]:
        if item["code"] == code:
            return item["id"]
    raise AssertionError(f"Sport type not found: {code}")


async def create_event(
    client: AsyncClient,
    headers: dict[str, str],
    sport_type_id: str,
    **overrides: object,
) -> dict[str, object]:
    payload = EventPayloadFactory.build(**overrides)
    payload["sport_type_id"] = sport_type_id
    response = await client.post("/api/v2/events", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def update_profile(
    client: AsyncClient,
    headers: dict[str, str],
    **fields: object,
) -> dict[str, object]:
    response = await client.patch(
        "/api/v2/user/profile",
        headers=headers,
        json=fields,
    )
    assert response.status_code == 200, response.text
    return response.json()
