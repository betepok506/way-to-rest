# CLI напоминаний: одноразовый запуск, цикл и интервал из настроек.

import sys
from types import SimpleNamespace

import pytest

from app.presentation.cli import notifications as cli


class _StopLoopError(RuntimeError):
    """Останавливает бесконечный цикл после проверки одного прохода."""


def test_main_runs_once_without_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    async def fake_run_once() -> int:
        calls.append("once")
        return 0

    monkeypatch.setattr(cli, "run_once", fake_run_once)
    monkeypatch.setattr(sys, "argv", ["notifications"])
    cli.main()
    assert calls == ["once"]


def test_main_loop_uses_configured_interval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    intervals: list[int] = []

    async def fake_run_forever(interval_minutes: int) -> None:
        intervals.append(interval_minutes)

    monkeypatch.setattr(cli, "run_forever", fake_run_forever)
    monkeypatch.setattr(
        cli,
        "get_settings",
        lambda: SimpleNamespace(notification_reminder_interval_minutes=7),
    )
    monkeypatch.setattr(sys, "argv", ["notifications", "--loop"])
    cli.main()
    assert intervals == [7]


async def test_run_once_wraps_batch_and_shuts_down_tracing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    settings = SimpleNamespace()

    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "_configure", lambda value: calls.append("configure"))

    async def fake_batch(value: object) -> int:
        calls.append("batch")
        return 3

    monkeypatch.setattr(cli, "_run_batch", fake_batch)
    monkeypatch.setattr(cli, "shutdown_tracing", lambda: calls.append("shutdown"))

    assert await cli.run_once() == 3
    assert calls == ["configure", "batch", "shutdown"]


async def test_run_forever_runs_batch_and_sleeps_configured_interval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []
    settings = SimpleNamespace()

    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "_configure", lambda value: calls.append("configure"))

    async def fake_batch(value: object) -> int:
        calls.append("batch")
        return 1

    async def fake_sleep(seconds: float) -> None:
        calls.append(seconds)
        raise _StopLoopError

    monkeypatch.setattr(cli, "_run_batch", fake_batch)
    monkeypatch.setattr(cli.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(cli, "shutdown_tracing", lambda: calls.append("shutdown"))

    with pytest.raises(_StopLoopError):
        await cli.run_forever(7)
    assert calls == ["configure", "batch", 420, "shutdown"]
