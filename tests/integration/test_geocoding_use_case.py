# FEAT-010: use case обратного геокодирования — очистка адреса, логи и спан.

from contextlib import AbstractContextManager, nullcontext

import pytest

from app.application.use_cases.geocoding import ReverseGeocodeUseCase
from app.core.exceptions import DomainError


class StubGeocoder:
    def __init__(self, address: str | None) -> None:
        self.address = address
        self.calls: list[tuple[float, float]] = []

    async def reverse(self, latitude: float, longitude: float) -> str | None:
        self.calls.append((latitude, longitude))
        return self.address


class RecordingLogger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def warning(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))

    def error(self, event: str, **kwargs: object) -> None:
        self.entries.append((event, dict(kwargs)))


class RecordingTracer:
    def __init__(self) -> None:
        self.spans: list[str] = []

    def start_as_current_span(self, name: str) -> AbstractContextManager[None]:
        self.spans.append(name)
        return nullcontext()


async def test_reverse_geocode_use_case_sanitizes_and_truncates_address() -> None:
    raw_address = "  Адрес\x00\x1f\n " + "а" * 600
    geocoder = StubGeocoder(raw_address)
    use_case = ReverseGeocodeUseCase(geocoder, RecordingLogger(), RecordingTracer())

    result = await use_case.execute(54.187558, 45.177761)

    assert len(result.address) == 500
    assert result.address == result.address.strip()
    assert result.address.startswith("Адрес")
    assert "\x00" not in result.address
    assert "\x1f" not in result.address
    assert "\n" not in result.address


@pytest.mark.parametrize("raw_address", [None, "", "   ", "\x00\x1f"])
async def test_reverse_geocode_use_case_rejects_empty_address(
    raw_address: str | None,
) -> None:
    geocoder = StubGeocoder(raw_address)
    use_case = ReverseGeocodeUseCase(geocoder, RecordingLogger(), RecordingTracer())

    with pytest.raises(DomainError) as exc_info:
        await use_case.execute(54.187558, 45.177761)

    assert exc_info.value.error_code == "ADDRESS_NOT_FOUND"
    assert exc_info.value.status_code == 404


async def test_reverse_geocode_use_case_logs_and_creates_span_without_coordinates() -> None:
    logger = RecordingLogger()
    tracer = RecordingTracer()
    geocoder = StubGeocoder("улица Ленина, Саранск")
    use_case = ReverseGeocodeUseCase(geocoder, logger, tracer)

    result = await use_case.execute(54.187558, 45.177761)

    assert result.address == "улица Ленина, Саранск"
    assert geocoder.calls == [(54.187558, 45.177761)]
    assert tracer.spans == ["use_case.reverse_geocode"]
    assert [event for event, _ in logger.entries] == [
        "reverse_geocode.entering",
        "reverse_geocode.completed",
    ]
    for _, fields in logger.entries:
        # FEAT-010 §3: use case не пишет координаты и адрес.
        assert fields == {}
        assert "54.187558" not in repr(fields)
        assert "45.177761" not in repr(fields)
        assert "Ленина" not in repr(fields)
