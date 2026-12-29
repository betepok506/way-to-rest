# RFC-009: health checks — liveness и readiness.

import asyncio
from typing import NoReturn

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.presentation import main as main_module
from app.presentation.api import dependencies as dependencies_module
from app.presentation.main import create_app
from tests.conftest import build_test_settings


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


class FailingSessionmaker:
    def __call__(self) -> NoReturn:
        raise RuntimeError("database unavailable")


class SlowSession:
    async def __aenter__(self) -> "SlowSession":
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def execute(self, _statement: object) -> None:
        await asyncio.sleep(10)


class SlowSessionmaker:
    def __call__(self) -> SlowSession:
        return SlowSession()


class FakeGeocoder:
    def __init__(self) -> None:
        self.closed = False

    async def close(self) -> None:
        self.closed = True


class FakeEngine:
    def __init__(self) -> None:
        self.disposed = False

    async def dispose(self) -> None:
        self.disposed = True


async def test_health_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_reports_database_up(client: AsyncClient) -> None:
    response = await client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "up"


async def test_request_id_header_echoed(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"X-Request-ID": "req-123"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-123"


async def test_ready_returns_503_when_database_unavailable(
    app: FastAPI,
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(dependencies_module, "logger", recorder)
    monkeypatch.setattr(app.state, "sessionmaker", FailingSessionmaker())

    response = await client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "error"}
    failures = [fields for event, fields in recorder.entries if event == "ready.db_check_failed"]
    assert len(failures) == 1
    assert failures[0]["exc_info"] is True


async def test_ready_returns_503_on_timeout(
    app: FastAPI,
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(app.state, "sessionmaker", SlowSessionmaker())
    monkeypatch.setattr(
        app.state,
        "settings",
        app.state.settings.model_copy(update={"readiness_check_timeout_seconds": 0.01}),
    )

    response = await client.get("/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "error"}


async def test_lifespan_shutdown_cancels_cleanup_and_releases_resources(
    database_url: str,
    jwt_key_paths: tuple,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # INV-F-07/AC-07: shutdown отменяет cleanup-задачу, закрывает геокодер,
    # освобождает engine и останавливает tracing; app.shutdown логируется.
    recorder = RecordingLogger()
    monkeypatch.setattr(main_module, "logger", recorder)

    shutdown_calls: list[str] = []
    monkeypatch.setattr(
        main_module,
        "shutdown_tracing",
        lambda: shutdown_calls.append("shutdown_tracing"),
    )

    cleanup_started = asyncio.Event()
    cleanup_cancelled = asyncio.Event()

    async def fake_purge(_sessionmaker: object) -> None:
        cleanup_started.set()
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            cleanup_cancelled.set()
            raise

    monkeypatch.setattr(main_module, "purge_expired_idempotency_keys", fake_purge)

    application = create_app(build_test_settings(database_url, jwt_key_paths))
    real_engine = application.state.engine
    fake_engine = FakeEngine()
    fake_geocoder = FakeGeocoder()
    application.state.engine = fake_engine
    application.state.reverse_geocoder = fake_geocoder
    try:
        async with application.router.lifespan_context(application):
            await asyncio.wait_for(cleanup_started.wait(), timeout=5)
            assert not cleanup_cancelled.is_set()

        assert cleanup_cancelled.is_set()
        assert fake_geocoder.closed is True
        assert fake_engine.disposed is True
        assert shutdown_calls == ["shutdown_tracing"]
        events = [event for event, _ in recorder.entries]
        assert "app.startup" in events
        assert "app.shutdown" in events
    finally:
        await real_engine.dispose()
