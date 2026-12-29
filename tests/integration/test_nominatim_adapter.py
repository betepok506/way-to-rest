# FEAT-010/RFC-007: адаптер Nominatim с mock transport.

from time import monotonic

import httpx
import pytest
from opentelemetry.sdk.trace import TracerProvider

from app.core.exceptions import InfraError
from app.infrastructure.geocoding import nominatim as nominatim_module
from app.infrastructure.geocoding.nominatim import NominatimReverseGeocoder


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


def build_adapter(
    handler,
    *,
    min_interval_seconds: float = 0,
    cache_ttl_seconds: int = 60,
) -> tuple[NominatimReverseGeocoder, httpx.AsyncClient]:
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        base_url="https://geocoder.test",
    )
    adapter = NominatimReverseGeocoder(
        base_url="https://geocoder.test",
        proxy=None,
        user_agent="waytorest-test/1.0",
        timeout_seconds=2,
        min_interval_seconds=min_interval_seconds,
        cache_ttl_seconds=cache_ttl_seconds,
        client=client,
    )
    return adapter, client


async def test_nominatim_returns_address_and_sends_user_agent() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "display_name": "улица Богдана Хмельницкого, Саранск, Россия",
                "address": {"road": "улица Богдана Хмельницкого"},
            },
        )

    adapter, client = build_adapter(handler)
    try:
        address = await adapter.reverse(54.187558, 45.177761)
    finally:
        await client.aclose()

    assert address == "улица Богдана Хмельницкого, Саранск, Россия"
    assert len(requests) == 1
    assert requests[0].headers["user-agent"] == "waytorest-test/1.0"
    assert requests[0].headers["accept-language"] == "ru"
    assert requests[0].url.path == "/reverse"
    assert requests[0].url.params["format"] == "jsonv2"
    assert requests[0].url.params["addressdetails"] == "1"
    assert requests[0].url.params["lat"] == "54.187558"
    assert requests[0].url.params["lon"] == "45.177761"


async def test_nominatim_caches_repeated_coordinates() -> None:
    call_count = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(200, json={"display_name": "Адрес"})

    adapter, client = build_adapter(handler)
    try:
        first = await adapter.reverse(54.187558, 45.177761)
        second = await adapter.reverse(54.187558, 45.177761)
    finally:
        await client.aclose()

    assert first == second == "Адрес"
    assert call_count == 1


async def test_nominatim_negative_cache_returns_none() -> None:
    call_count = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(200, json={"error": "Unable to geocode"})

    adapter, client = build_adapter(handler)
    try:
        first = await adapter.reverse(0, 0)
        second = await adapter.reverse(0, 0)
    finally:
        await client.aclose()

    assert first is None
    assert second is None
    assert call_count == 1


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"display_name": ""},
        {"display_name": "   "},
    ],
)
async def test_nominatim_missing_or_empty_display_name_returns_none(
    payload: dict[str, object],
) -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    adapter, client = build_adapter(handler)
    try:
        address = await adapter.reverse(54.187558, 45.177761)
    finally:
        await client.aclose()

    assert address is None


@pytest.mark.parametrize("length", [499, 500, 501])
async def test_nominatim_bounds_address_to_500_characters(length: int) -> None:
    display_name = "а" * length

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"display_name": display_name})

    adapter, client = build_adapter(handler)
    try:
        address = await adapter.reverse(54.187558, 45.177761)
    finally:
        await client.aclose()

    assert address is not None
    assert address == display_name[:500]
    assert len(address) == min(length, 500)


async def test_nominatim_enforces_minimum_interval() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"display_name": "Адрес"})

    adapter, client = build_adapter(handler, min_interval_seconds=0.05)
    try:
        started = monotonic()
        await adapter.reverse(1, 1)
        await adapter.reverse(2, 2)
        elapsed = monotonic() - started
    finally:
        await client.aclose()

    assert elapsed >= 0.04


async def test_nominatim_http_error_is_infra_error() -> None:
    call_count = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(503, json={"error": "unavailable"})

    adapter, client = build_adapter(handler)
    try:
        with pytest.raises(InfraError):
            await adapter.reverse(54, 45)
    finally:
        await client.aclose()

    assert call_count == 1


async def test_nominatim_timeout_is_infra_error() -> None:
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        raise httpx.ReadTimeout("timeout", request=request)

    adapter, client = build_adapter(handler)
    try:
        with pytest.raises(InfraError):
            await adapter.reverse(54, 45)
    finally:
        await client.aclose()

    assert call_count == 1


async def test_nominatim_invalid_json_is_infra_error() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json", headers={"content-type": "text/plain"})

    adapter, client = build_adapter(handler)
    try:
        with pytest.raises(InfraError):
            await adapter.reverse(54, 45)
    finally:
        await client.aclose()


async def test_nominatim_builds_client_with_configured_timeout_and_proxy() -> None:
    adapter = NominatimReverseGeocoder(
        base_url="https://geocoder.test/",
        proxy="http://proxy.test:8080",
        user_agent="waytorest-test/2.0",
        timeout_seconds=3.5,
        min_interval_seconds=0,
        cache_ttl_seconds=60,
    )
    try:
        client = adapter._get_client()
        assert not client.is_closed
        assert client.base_url == httpx.URL("https://geocoder.test")
        assert client.timeout == httpx.Timeout(3.5)
        assert client.headers["user-agent"] == "waytorest-test/2.0"
        assert client.headers["accept-language"] == "ru"
        # FEAT-010 §3: прокси только явный из настроек, env-прокси игнорируются.
        assert client._trust_env is False
        assert adapter._proxy == "http://proxy.test:8080"
    finally:
        await adapter.close()

    assert client.is_closed


async def test_nominatim_logs_completed_and_cache_hit_without_coordinates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(nominatim_module, "logger", recorder)

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"display_name": "Адрес"})

    adapter, client = build_adapter(handler)
    try:
        await adapter.reverse(54.187558, 45.177761)
        await adapter.reverse(54.187558, 45.177761)
    finally:
        await client.aclose()

    events = [
        fields for event, fields in recorder.entries if event == "reverse_geocode.request_completed"
    ]
    assert len(events) == 2
    assert events[0]["status"] == "ok"
    assert events[0]["cache_hit"] is False
    assert isinstance(events[0]["duration_ms"], (int, float))
    assert events[1]["status"] == "ok"
    assert events[1]["cache_hit"] is True
    assert isinstance(events[1]["duration_ms"], (int, float))
    for fields in events:
        # FEAT-010 §3: только факт, статус, длительность и признак кэша.
        assert set(fields) == {"status", "duration_ms", "cache_hit"}
        assert "54.187558" not in repr(fields)
        assert "45.177761" not in repr(fields)


async def test_nominatim_logs_empty_result_without_coordinates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(nominatim_module, "logger", recorder)

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"display_name": ""})

    adapter, client = build_adapter(handler)
    try:
        assert await adapter.reverse(54.187558, 45.177761) is None
        assert await adapter.reverse(54.187558, 45.177761) is None
    finally:
        await client.aclose()

    events = [
        fields for event, fields in recorder.entries if event == "reverse_geocode.request_completed"
    ]
    assert len(events) == 2
    assert events[0]["status"] == "empty"
    assert events[0]["cache_hit"] is False
    assert events[1]["status"] == "empty"
    assert events[1]["cache_hit"] is True
    for fields in events:
        assert set(fields) == {"status", "duration_ms", "cache_hit"}
        assert "54.187558" not in repr(fields)
        assert "45.177761" not in repr(fields)


async def test_nominatim_logs_provider_failure_without_coordinates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorder = RecordingLogger()
    monkeypatch.setattr(nominatim_module, "logger", recorder)

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "unavailable"})

    adapter, client = build_adapter(handler)
    try:
        with pytest.raises(InfraError):
            await adapter.reverse(54.187558, 45.177761)
    finally:
        await client.aclose()

    failures = [
        fields for event, fields in recorder.entries if event == "reverse_geocode.provider_failed"
    ]
    assert len(failures) == 1
    failure = failures[0]
    assert failure["status"] == "error"
    assert failure["cache_hit"] is False
    assert isinstance(failure["duration_ms"], (int, float))
    assert failure["error_type"] == "HTTPStatusError"
    assert set(failure) == {"status", "duration_ms", "cache_hit", "error_type"}
    assert "54.187558" not in repr(failure)
    assert "45.177761" not in repr(failure)


async def test_nominatim_injects_traceparent_from_active_span() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"display_name": "Адрес"})

    # Локальный провайдер: не подменяем глобальный TracerProvider навсегда.
    provider = TracerProvider()
    tracer = provider.get_tracer("test.nominatim")
    adapter, client = build_adapter(handler)
    try:
        with tracer.start_as_current_span("test.reverse_geocode"):
            await adapter.reverse(54.187558, 45.177761)
    finally:
        await client.aclose()
        provider.shutdown()

    assert len(captured) == 1
    traceparent = captured[0].headers.get("traceparent")
    assert traceparent is not None
    parts = traceparent.split("-")
    assert len(parts) == 4
    assert parts[0] == "00"
    assert len(parts[1]) == 32
    assert int(parts[1], 16) != 0
    assert len(parts[2]) == 16
