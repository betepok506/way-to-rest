# RFC-010: идемпотентность POST/PUT/PATCH по Idempotency-Key.

import hashlib
from datetime import timedelta
from uuid import uuid4

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import now_utc
from app.infrastructure.persistence.repositories.idempotency_repository import (
    SqlIdempotencyStore,
)
from app.presentation.api import idempotency as idempotency_module


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


async def test_register_replays_stored_response(client: AsyncClient, new_user_payload) -> None:
    payload = new_user_payload()
    headers = {"Idempotency-Key": f"reg-{uuid4().hex}"}

    first = await client.post("/api/v2/auth/register", json=payload, headers=headers)
    assert first.status_code == 201, first.text

    second = await client.post("/api/v2/auth/register", json=payload, headers=headers)
    assert second.status_code == 201, second.text
    assert second.json() == first.json()
    assert second.headers.get("idempotent-replayed") == "true"


async def test_authenticated_request_replays_response(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    headers = {**auth_headers, "Idempotency-Key": f"key-{uuid4().hex}"}
    first = await client.post("/api/v2/user/api-key", headers=headers)
    second = await client.post("/api/v2/user/api-key", headers=headers)

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    # Повтор не ротирует ключ: возвращается тот же сохранённый ответ.
    assert second.json() == first.json()
    assert second.headers.get("idempotent-replayed") == "true"


async def test_same_key_with_different_body_conflicts(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    headers = {
        **auth_headers,
        "Idempotency-Key": f"patch-{uuid4().hex}",
    }
    first = await client.patch("/api/v2/user/profile", headers=headers, json={"city": "Пермь"})
    assert first.status_code == 200, first.text

    conflict = await client.patch("/api/v2/user/profile", headers=headers, json={"city": "Сочи"})
    assert conflict.status_code == 409
    assert conflict.json()["error_code"] == "IDEMPOTENCY_KEY_REUSED"


async def test_invalid_idempotency_key_rejected(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    headers = {**auth_headers, "Idempotency-Key": "bad key"}
    response = await client.post("/api/v2/user/api-key", headers=headers)
    assert response.status_code == 400
    assert response.json()["error_code"] == "INVALID_IDEMPOTENCY_KEY"


async def test_idempotency_error_is_logged_without_secrets(
    client: AsyncClient,
    auth_headers: dict[str, str],
    monkeypatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(idempotency_module, "logger", recorder)
    key = "bad key"
    headers = {**auth_headers, "Idempotency-Key": key}

    response = await client.post("/api/v2/user/api-key", headers=headers)

    assert response.status_code == 400
    assert response.json()["error_code"] == "INVALID_IDEMPOTENCY_KEY"
    errors = [fields for event, fields in recorder.entries if event == "idempotency.error"]
    assert len(errors) == 1
    record = errors[0]
    assert record == {
        "error_code": "INVALID_IDEMPOTENCY_KEY",
        "status_code": 400,
        "path": "/api/v2/user/api-key",
    }
    # INV-G20/INV-G10: ключ идемпотентности и Authorization в лог не попадают.
    serialized = repr(record)
    assert key not in serialized
    assert headers["Authorization"] not in serialized


async def test_idempotency_with_api_key_auth(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = await client.post("/api/v2/user/api-key", headers=auth_headers)
    assert created.status_code == 201, created.text
    api_key = created.json()["key"]
    headers = {
        "Authorization": f"Token {api_key}",
        "Idempotency-Key": f"apikey-{uuid4().hex}",
    }
    first = await client.patch("/api/v2/user/profile", headers=headers, json={"city": "Омск"})
    second = await client.patch("/api/v2/user/profile", headers=headers, json={"city": "Омск"})
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert second.headers.get("idempotent-replayed") == "true"


async def test_in_progress_key_conflicts(
    client: AsyncClient,
    auth_headers: dict[str, str],
    registered_user: dict[str, object],
    isolated_sessionmaker,
) -> None:
    key = f"pending-{uuid4().hex}"
    body = b'{"city":"Tomsk"}'
    request_hash = hashlib.sha256(b"PATCH\n/api/v2/user/profile\n\n" + body).hexdigest()
    async with isolated_sessionmaker() as session:
        assert await SqlIdempotencyStore(session).reserve(
            f"user:{registered_user['id']}",
            key,
            request_hash,
            now_utc() + timedelta(hours=1),
        )

    response = await client.patch(
        "/api/v2/user/profile",
        headers={**auth_headers, "Idempotency-Key": key},
        json={"city": "Tomsk"},
    )
    assert response.status_code == 409
    assert response.json()["error_code"] == "IDEMPOTENCY_KEY_IN_PROGRESS"


async def test_repository_purges_expired_keys(db_session: AsyncSession) -> None:
    store = SqlIdempotencyStore(db_session)
    await store.reserve(
        "scope-purge",
        f"expired-{uuid4().hex}",
        "hash",
        now_utc() - timedelta(seconds=1),
    )
    removed = await store.purge_expired()
    assert removed >= 1

    # Истёкший ключ при чтении удаляется и не возвращается.
    key = f"expired-read-{uuid4().hex}"
    await store.reserve("scope-purge", key, "hash", now_utc() - timedelta(seconds=1))
    assert await store.get("scope-purge", key) is None


async def test_required_idempotency_key(
    database_url: str,
    jwt_key_paths: tuple,
    new_user_payload,
) -> None:
    from httpx import ASGITransport, AsyncClient

    from app.presentation.main import create_app
    from tests.conftest import build_test_settings

    app = create_app(
        build_test_settings(
            database_url,
            jwt_key_paths,
            idempotency_required_paths=["POST /api/v2/auth/register"],
        )
    )
    payload = new_user_payload()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http_client:
        missing = await http_client.post("/api/v2/auth/register", json=payload)
        assert missing.status_code == 400
        assert missing.json()["error_code"] == "IDEMPOTENCY_KEY_REQUIRED"

        ok = await http_client.post(
            "/api/v2/auth/register",
            json=payload,
            headers={"Idempotency-Key": f"req-{uuid4().hex}"},
        )
        assert ok.status_code == 201, ok.text
    await app.state.engine.dispose()
