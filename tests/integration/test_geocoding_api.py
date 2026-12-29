# FEAT-010: API обратного геокодирования адреса события.

from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.core.exceptions import InfraError
from app.infrastructure.config import Settings
from app.infrastructure.geocoding.nominatim import NominatimReverseGeocoder
from app.presentation.main import create_app
from tests.conftest import build_test_settings


class StubGeocoder:
    def __init__(self, address: str | None, error: Exception | None = None) -> None:
        self.address = address
        self.error = error
        self.calls: list[tuple[float, float]] = []

    async def reverse(self, latitude: float, longitude: float) -> str | None:
        self.calls.append((latitude, longitude))
        if self.error is not None:
            raise self.error
        return self.address


async def test_reverse_geocode_requires_auth(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v2/geocoding/reverse",
        params={"latitude": 54.187558, "longitude": 45.177761},
    )
    assert response.status_code == 401
    assert response.json()["error_code"] == "NOT_AUTHENTICATED"


async def test_reverse_geocode_returns_address(
    app: FastAPI,
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    geocoder = StubGeocoder("улица Богдана Хмельницкого, Саранск, Мордовия, Россия")
    app.state.reverse_geocoder = geocoder

    response = await client.get(
        "/api/v2/geocoding/reverse",
        headers=auth_headers,
        params={"latitude": 54.187558, "longitude": 45.177761},
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "address": "улица Богдана Хмельницкого, Саранск, Мордовия, Россия",
    }
    assert geocoder.calls == [(54.187558, 45.177761)]


async def test_reverse_geocode_sanitizes_and_bounds_address(
    app: FastAPI,
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    app.state.reverse_geocoder = StubGeocoder("  Адрес\x00\x1f\n " + "а" * 600)

    response = await client.get(
        "/api/v2/geocoding/reverse",
        headers=auth_headers,
        params={"latitude": 54.187558, "longitude": 45.177761},
    )

    assert response.status_code == 200, response.text
    address = response.json()["address"]
    assert len(address) == 500
    assert address == address.strip()
    assert address.startswith("Адрес")
    assert "\x00" not in address
    assert "\x1f" not in address
    assert "\n" not in address


async def test_reverse_geocode_not_found(
    app: FastAPI,
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    app.state.reverse_geocoder = StubGeocoder(None)

    response = await client.get(
        "/api/v2/geocoding/reverse",
        headers=auth_headers,
        params={"latitude": 0, "longitude": 0},
    )

    assert response.status_code == 404
    assert response.json()["error_code"] == "ADDRESS_NOT_FOUND"


async def test_reverse_geocode_validates_query(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    invalid_latitude = await client.get(
        "/api/v2/geocoding/reverse",
        headers=auth_headers,
        params={"latitude": 91, "longitude": 45},
    )
    assert invalid_latitude.status_code == 422
    assert invalid_latitude.json()["error_code"] == "VALIDATION_ERROR"

    unknown = await client.get(
        "/api/v2/geocoding/reverse",
        headers=auth_headers,
        params={"latitude": 54, "longitude": 45, "unexpected": "value"},
    )
    assert unknown.status_code == 422
    assert unknown.json()["error_code"] == "VALIDATION_ERROR"


async def test_reverse_geocode_provider_failure_is_safe(
    app: FastAPI,
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    app.state.reverse_geocoder = StubGeocoder(
        None,
        error=InfraError(),
    )

    response = await client.get(
        "/api/v2/geocoding/reverse",
        headers=auth_headers,
        params={"latitude": 54, "longitude": 45},
    )

    assert response.status_code == 500
    body = response.json()
    assert body["error_code"] == "INFRA_ERROR"
    assert "nominatim" not in str(body).lower()


async def test_reverse_geocode_is_rate_limited(
    database_url: str,
    jwt_key_paths: tuple[Path, Path],
    new_user_payload,
) -> None:
    # FEAT-010 §2/AC-10: эндпоинт попадает под общий default rate limit.
    application = create_app(
        build_test_settings(
            database_url,
            jwt_key_paths,
            auth_rate_limit=10_000,
            default_rate_limit=2,
        )
    )
    application.state.reverse_geocoder = StubGeocoder("улица Ленина, Саранск")
    payload = new_user_payload()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=application),
            base_url="http://test",
        ) as client:
            registered = await client.post("/api/v2/auth/register", json=payload)
            assert registered.status_code == 201, registered.text
            login = await client.post(
                "/api/v2/auth/login",
                json={"login": payload["username"], "password": payload["password"]},
            )
            assert login.status_code == 200, login.text
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            params = {"latitude": 54.187558, "longitude": 45.177761}

            for _ in range(2):
                allowed = await client.get(
                    "/api/v2/geocoding/reverse",
                    headers=headers,
                    params=params,
                )
                assert allowed.status_code == 200, allowed.text

            exceeded = await client.get(
                "/api/v2/geocoding/reverse",
                headers=headers,
                params=params,
            )
            assert exceeded.status_code == 429
            assert exceeded.json()["error_code"] == "RATE_LIMIT_EXCEEDED"
            assert exceeded.json()["trace_id"]
            assert exceeded.headers["Retry-After"].isdigit()
    finally:
        await application.state.engine.dispose()


def test_geocoder_settings_defaults(
    database_url: str,
    jwt_key_paths: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "GEOCODER_BASE_URL",
        "GEOCODER_PROXY",
        "GEOCODER_USER_AGENT",
        "GEOCODER_TIMEOUT_SECONDS",
        "GEOCODER_MIN_INTERVAL_SECONDS",
        "GEOCODER_CACHE_TTL_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(
        _env_file=None,
        database_url=SecretStr(database_url),
        jwt_private_key_path=jwt_key_paths[0],
        jwt_public_key_path=jwt_key_paths[1],
    )

    assert settings.geocoder_base_url == "https://nominatim.openstreetmap.org"
    assert settings.geocoder_proxy is None
    assert settings.geocoder_user_agent == "waytorest-api/0.1.0"
    assert settings.geocoder_timeout_seconds == 5.0
    assert settings.geocoder_min_interval_seconds == 1.0
    assert settings.geocoder_cache_ttl_seconds == 86400


def test_geocoder_settings_read_from_environment(
    database_url: str,
    jwt_key_paths: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEOCODER_BASE_URL", "https://geo.example")
    monkeypatch.setenv("GEOCODER_PROXY", "http://proxy.example:3128")
    monkeypatch.setenv("GEOCODER_USER_AGENT", "waytorest-test/9.9")
    monkeypatch.setenv("GEOCODER_TIMEOUT_SECONDS", "7.5")
    monkeypatch.setenv("GEOCODER_MIN_INTERVAL_SECONDS", "1.5")
    monkeypatch.setenv("GEOCODER_CACHE_TTL_SECONDS", "120")

    settings = Settings(
        _env_file=None,
        database_url=SecretStr(database_url),
        jwt_private_key_path=jwt_key_paths[0],
        jwt_public_key_path=jwt_key_paths[1],
    )

    assert settings.geocoder_base_url == "https://geo.example"
    assert settings.geocoder_proxy == "http://proxy.example:3128"
    assert settings.geocoder_user_agent == "waytorest-test/9.9"
    assert settings.geocoder_timeout_seconds == 7.5
    assert settings.geocoder_min_interval_seconds == 1.5
    assert settings.geocoder_cache_ttl_seconds == 120


async def test_create_app_wires_geocoder_settings(
    database_url: str,
    jwt_key_paths: tuple[Path, Path],
) -> None:
    settings = build_test_settings(database_url, jwt_key_paths).model_copy(
        update={
            "geocoder_base_url": "https://geo.example",
            "geocoder_proxy": "http://proxy.example:3128",
            "geocoder_user_agent": "waytorest-test/2.0",
            "geocoder_timeout_seconds": 7.5,
            "geocoder_min_interval_seconds": 1.5,
            "geocoder_cache_ttl_seconds": 120,
        }
    )
    application = create_app(settings)
    try:
        geocoder = application.state.reverse_geocoder
        assert isinstance(geocoder, NominatimReverseGeocoder)
        assert geocoder._base_url == "https://geo.example"
        assert geocoder._proxy == "http://proxy.example:3128"
        assert geocoder._user_agent == "waytorest-test/2.0"
        assert geocoder._timeout_seconds == 7.5
        assert geocoder._min_interval_seconds == 1.5
        assert geocoder._cache_ttl_seconds == 120
    finally:
        await application.state.reverse_geocoder.close()
        await application.state.engine.dispose()


async def test_app_shutdown_closes_geocoder_client(
    database_url: str,
    jwt_key_paths: tuple[Path, Path],
) -> None:
    application = create_app(build_test_settings(database_url, jwt_key_paths))
    geocoder = application.state.reverse_geocoder
    client = geocoder._get_client()
    try:
        assert not client.is_closed
        async with application.router.lifespan_context(application):
            assert not client.is_closed
        assert client.is_closed
    finally:
        if not client.is_closed:
            await geocoder.close()
        await application.state.engine.dispose()
