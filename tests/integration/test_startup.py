# Production fail-fast: без JWT-ключей приложение не стартует.

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError

from app.core.exceptions import InfraError
from app.infrastructure.config import Settings
from app.infrastructure.security.jwt import ensure_key_pair
from app.presentation.main import create_app
from tests.conftest import build_test_settings


async def test_production_requires_jwt_keys(database_url: str, tmp_path) -> None:
    key_paths = (tmp_path / "jwt_private.pem", tmp_path / "jwt_public.pem")
    settings = build_test_settings(database_url, key_paths, environment="production")
    with pytest.raises(InfraError) as exc_info:
        create_app(settings)
    assert exc_info.value.error_code == "JWT_KEYS_MISSING"


def test_production_rejects_wildcard_cors(
    database_url: str,
    jwt_key_paths: tuple[Path, Path],
) -> None:
    with pytest.raises(ValidationError):
        Settings(
            database_url=SecretStr(database_url),
            environment="production",
            cors_origins=["*"],
            jwt_private_key_path=jwt_key_paths[0],
            jwt_public_key_path=jwt_key_paths[1],
        )


async def test_production_disables_docs_and_sets_security_headers(
    database_url: str,
    jwt_key_paths: tuple[Path, Path],
) -> None:
    ensure_key_pair(jwt_key_paths[0], jwt_key_paths[1], allow_generate=True)
    settings = build_test_settings(database_url, jwt_key_paths, environment="production")
    application = create_app(settings)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=application),
            base_url="http://test",
        ) as http_client:
            for path in ("/docs", "/redoc", "/openapi.json"):
                response = await http_client.get(path)
                assert response.status_code == 404, (path, response.text)

            health = await http_client.get("/health")
            assert health.status_code == 200, health.text
            assert health.headers["x-content-type-options"] == "nosniff"
            assert health.headers["x-frame-options"] == "DENY"
            assert health.headers["referrer-policy"] == "no-referrer"
            assert (
                health.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
            )

            api_response = await http_client.get("/api/v2/sport-types")
            assert api_response.status_code == 200, api_response.text
            assert api_response.headers["cache-control"] == "no-store"
            assert api_response.headers["strict-transport-security"]
    finally:
        await application.state.engine.dispose()


async def test_security_headers_present_without_hsts_in_development(
    client: AsyncClient,
) -> None:
    health = await client.get("/health")
    assert health.status_code == 200, health.text
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["referrer-policy"] == "no-referrer"
    assert "strict-transport-security" not in health.headers

    api_response = await client.get("/api/v2/sport-types")
    assert api_response.status_code == 200, api_response.text
    assert api_response.headers["cache-control"] == "no-store"
