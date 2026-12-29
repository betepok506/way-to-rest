"""FEAT-010/RFC-007: адаптер обратного геокодирования Nominatim."""

from __future__ import annotations

import asyncio
from time import monotonic

import httpx
from opentelemetry import propagate
from pydantic import BaseModel, ConfigDict, ValidationError

from app.application.ports import ReverseGeocoder
from app.core.exceptions import InfraError
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

_ADDRESS_MAX_LENGTH = 500
_CACHE_MAX_ENTRIES = 1024


class _NominatimResponse(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)

    display_name: str | None = None
    error: str | None = None


class NominatimReverseGeocoder(ReverseGeocoder):
    """Клиент Nominatim с таймаутом, throttle и кэшем."""

    def __init__(
        self,
        *,
        base_url: str,
        user_agent: str,
        timeout_seconds: float,
        min_interval_seconds: float,
        cache_ttl_seconds: int,
        proxy: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._proxy = proxy or None
        self._user_agent = user_agent
        self._timeout_seconds = timeout_seconds
        self._min_interval_seconds = min_interval_seconds
        self._cache_ttl_seconds = cache_ttl_seconds
        self._client = client
        self._owns_client = client is None
        self._lock = asyncio.Lock()
        self._last_request_at = 0.0
        self._cache: dict[tuple[float, float], tuple[float, str | None]] = {}

    async def reverse(self, latitude: float, longitude: float) -> str | None:
        key = (round(latitude, 6), round(longitude, 6))
        started = monotonic()
        cached = self._cache.get(key)
        if cached is not None and cached[0] > monotonic():
            self._log_completed(cached[1], started=started, cache_hit=True)
            return cached[1]

        async with self._lock:
            cached = self._cache.get(key)
            if cached is not None and cached[0] > monotonic():
                self._log_completed(cached[1], started=started, cache_hit=True)
                return cached[1]
            await self._wait_for_interval()
            try:
                response = await self._request(latitude, longitude)
                address = self._parse(response)
            except (httpx.HTTPError, ValidationError, ValueError) as exc:
                # FEAT-010 §3: статус, длительность и признак кэша без координат.
                logger.warning(
                    "reverse_geocode.provider_failed",
                    status="error",
                    duration_ms=_elapsed_ms(started),
                    cache_hit=False,
                    error_type=type(exc).__name__,
                )
                raise InfraError() from exc
            self._remember(key, address)
            self._log_completed(address, started=started, cache_hit=False)
            return address

    @staticmethod
    def _log_completed(address: str | None, *, started: float, cache_hit: bool) -> None:
        """Логирует результат запроса/кэша: статус, длительность и признак кэша.

        FEAT-010 §3: событие `reverse_geocode.request_completed` с полями
        `status` (`ok`/`empty`), `duration_ms`, `cache_hit`; координаты не пишутся.
        Ошибка провайдера — `reverse_geocode.provider_failed` с `status="error"`,
        `duration_ms`, `cache_hit=False`, `error_type`.
        """
        logger.info(
            "reverse_geocode.request_completed",
            status="ok" if address else "empty",
            duration_ms=_elapsed_ms(started),
            cache_hit=cache_hit,
        )

    async def _wait_for_interval(self) -> None:
        wait = self._min_interval_seconds - (monotonic() - self._last_request_at)
        if wait > 0:
            await asyncio.sleep(wait)

    async def _request(self, latitude: float, longitude: float) -> httpx.Response:
        headers: dict[str, str] = {
            "User-Agent": self._user_agent,
            "Accept-Language": "ru",
        }
        propagate.inject(headers)
        try:
            return await self._get_client().get(
                "/reverse",
                params={
                    "format": "jsonv2",
                    "addressdetails": 1,
                    "accept-language": "ru",
                    "lat": latitude,
                    "lon": longitude,
                },
                headers=headers,
            )
        finally:
            self._last_request_at = monotonic()

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                proxy=self._proxy,
                trust_env=False,
                timeout=httpx.Timeout(self._timeout_seconds),
                headers={
                    "User-Agent": self._user_agent,
                    "Accept-Language": "ru",
                },
            )
        return self._client

    @staticmethod
    def _parse(response: httpx.Response) -> str | None:
        response.raise_for_status()
        payload = _NominatimResponse.model_validate(response.json())
        if payload.error:
            return None
        address = (payload.display_name or "").strip()[:_ADDRESS_MAX_LENGTH]
        return address or None

    def _remember(self, key: tuple[float, float], address: str | None) -> None:
        if len(self._cache) >= _CACHE_MAX_ENTRIES:
            self._cache.clear()
        self._cache[key] = (monotonic() + self._cache_ttl_seconds, address)

    async def close(self) -> None:
        if self._client is not None and self._owns_client:
            await self._client.aclose()
            self._client = None


def _elapsed_ms(started: float) -> float:
    return round((monotonic() - started) * 1000, 2)
