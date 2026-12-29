# Публичный профиль по username: только публичные поля и логи сценария.

from types import TracebackType
from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

import app.infrastructure.persistence.repositories.user_repository as user_repository_module
import app.presentation.api.dependencies as dependencies_module
from app.infrastructure.persistence.models import UserProfileORM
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


class _NoopSpan:
    def __enter__(self) -> None:
        return None

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None


class RecordingTracer:
    def __init__(self) -> None:
        self.spans: list[str] = []

    def start_as_current_span(self, name: str) -> _NoopSpan:
        self.spans.append(name)
        return _NoopSpan()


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
        "first_name": None,
        "last_name": None,
        "middle_name": None,
        "full_name": None,
        "category": {"code": "AMATEUR", "name": "Любитель"},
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


async def test_public_profile_missing_profile_returns_profile_not_found(
    client: AsyncClient,
    registered_user: dict[str, object],
    db_session: AsyncSession,
) -> None:
    await db_session.execute(
        delete(UserProfileORM).where(UserProfileORM.user_id == UUID(str(registered_user["id"])))
    )
    await db_session.commit()

    response = await client.get(f"/api/v2/users/{registered_user['username']}")
    assert response.status_code == 404
    assert response.json()["error_code"] == "PROFILE_NOT_FOUND"


async def test_public_profile_validates_username_length(client: AsyncClient) -> None:
    too_short = await client.get("/api/v2/users/ab")
    assert too_short.status_code == 422
    assert too_short.json()["error_code"] == "VALIDATION_ERROR"


async def test_public_profile_returns_full_name_and_category(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
) -> None:
    patch = await client.patch(
        "/api/v2/user/profile",
        headers=auth_headers,
        json={
            "last_name": "Иванов",
            "first_name": "Иван",
            "middle_name": "Иванович",
            "category": "KMS",
        },
    )
    assert patch.status_code == 200, patch.text

    response = await client.get(f"/api/v2/users/{registered_user['username']}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["full_name"] == "Иванов Иван Иванович"
    assert body["first_name"] == "Иван"
    assert body["last_name"] == "Иванов"
    assert body["middle_name"] == "Иванович"
    assert body["category"] == {"code": "KMS", "name": "КМС"}

    min_length = await client.get("/api/v2/users/abc")
    assert min_length.status_code == 404
    assert min_length.json()["error_code"] == "USER_NOT_FOUND"

    max_length = await client.get(f"/api/v2/users/{'a' * 150}")
    assert max_length.status_code == 404
    assert max_length.json()["error_code"] == "USER_NOT_FOUND"

    too_long = await client.get(f"/api/v2/users/{'a' * 151}")
    assert too_long.status_code == 422
    assert too_long.json()["error_code"] == "VALIDATION_ERROR"


async def test_public_profile_creates_use_case_span(
    client: AsyncClient,
    registered_user: dict[str, object],
    monkeypatch,
) -> None:
    tracer = RecordingTracer()
    monkeypatch.setattr(dependencies_module, "get_tracer", lambda: tracer)

    response = await client.get(f"/api/v2/users/{registered_user['username']}")
    assert response.status_code == 200, response.text
    assert "use_case.get_public_profile" in tracer.spans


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
