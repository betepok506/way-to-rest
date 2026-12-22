# Публичный профиль по username: только публичные поля и логи сценария.

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

import app.infrastructure.persistence.repositories.user_repository as user_repository_module
import app.presentation.api.dependencies as dependencies_module
from tests.factories import seed_user


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


async def test_public_profile_contains_only_public_fields(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    patch = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={
            "country": "Россия",
            "region": "Татарстан",
            "republic": "Татарстан",
            "city": "Казань",
            "time_zone": "Europe/Moscow",
        },
    )
    assert patch.status_code == 200, patch.text

    response = await client.get(f"/api/v2/users/{registered_user['username']}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body == {
        "id": registered_user["id"],
        "username": registered_user["username"],
        "country": "Россия",
        "region": "Татарстан",
        "republic": "Татарстан",
        "city": "Казань",
    }
    assert "email" not in body
    assert "is_active" not in body
    assert "time_zone" not in body
    assert "updated_at" not in body


async def test_public_profile_hides_unknown_and_inactive_users(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    missing = await client.get("/api/v2/users/unknown-user")
    assert missing.status_code == 404
    assert missing.json()["error_code"] == "USER_NOT_FOUND"

    inactive = await seed_user(db_session, is_active=False)
    response = await client.get(f"/api/v2/users/{inactive.username}")
    assert response.status_code == 404
    assert response.json()["error_code"] == "USER_NOT_FOUND"


async def test_public_profile_logs_sequence_without_username(
    client: AsyncClient,
    registered_user: dict[str, object],
    monkeypatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(dependencies_module, "logger", recorder)
    monkeypatch.setattr(user_repository_module, "logger", recorder)

    response = await client.get(f"/api/v2/users/{registered_user['username']}")
    assert response.status_code == 200, response.text

    event_names = [event for event, _ in recorder.entries]
    entering = event_names.index("get_public_profile.entering")
    repository = event_names.index("user_repository.get_by_username.entering")
    completed = event_names.index("get_public_profile.completed")
    assert entering < repository < completed
    for _, fields in recorder.entries:
        assert "username" not in fields
        assert "email" not in fields
