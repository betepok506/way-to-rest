# RFC-013: rate limiting — отдельное приложение с низкими лимитами.

from httpx import ASGITransport, AsyncClient

from app.presentation.main import create_app
from tests.conftest import build_test_settings


async def test_auth_rate_limit_exceeded(
    database_url: str,
    jwt_key_paths: tuple,
    new_user_payload,
) -> None:
    app = create_app(
        build_test_settings(
            database_url, jwt_key_paths, auth_rate_limit=3, default_rate_limit=10_000
        )
    )
    payload = new_user_payload()
    body = {"login": payload["username"], "password": payload["password"]}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for _ in range(3):
            response = await client.post("/api/v2/auth/login", json=body)
            assert response.status_code == 401  # лимит ещё не превышен

        exceeded = await client.post("/api/v2/auth/login", json=body)
        assert exceeded.status_code == 429
        assert exceeded.json()["error_code"] == "RATE_LIMIT_EXCEEDED"
        # RFC-005: trace_id в теле ошибки корректен и не null.
        assert exceeded.json()["trace_id"]
        assert exceeded.headers["Retry-After"].isdigit()
    await app.state.engine.dispose()


async def test_health_exempt_from_rate_limit(
    database_url: str,
    jwt_key_paths: tuple,
) -> None:
    # /health не ограничивается даже при минимальном лимите.
    app = create_app(
        build_test_settings(database_url, jwt_key_paths, auth_rate_limit=2, default_rate_limit=2)
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for _ in range(5):
            response = await client.get("/health")
            assert response.status_code == 200
    await app.state.engine.dispose()
