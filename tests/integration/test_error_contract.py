# RFC-005: единый контракт ошибок для всех видов отказов.

import json

from httpx import ASGITransport, AsyncClient

from app.presentation.api.body_limit import BodyLimitMiddleware
from app.presentation.main import create_app
from tests.conftest import build_test_settings


async def test_not_found_route_has_unified_format(client: AsyncClient) -> None:
    response = await client.get("/api/v2/no-such-route")
    assert response.status_code == 404
    body = response.json()
    assert body["error_code"] == "NOT_FOUND"
    assert body["message"]
    assert body["trace_id"]


async def test_method_not_allowed_has_unified_format(client: AsyncClient) -> None:
    response = await client.delete("/api/v2/auth/login")
    assert response.status_code == 405
    body = response.json()
    assert body["error_code"] == "METHOD_NOT_ALLOWED"
    assert body["trace_id"]


async def test_unknown_field_forbidden_by_schema(client: AsyncClient, new_user_payload) -> None:
    # RFC-003: extra="forbid" — лишние поля не игнорируются молча.
    payload = new_user_payload()
    payload["unexpected"] = "value"
    response = await client.post("/api/v2/auth/register", json=payload)
    assert response.status_code == 422
    assert response.json()["error_code"] == "VALIDATION_ERROR"


async def test_query_model_coerces_string_and_rejects_unknown_field(
    client: AsyncClient,
) -> None:
    # RFC-003: query-модели намеренно strict=False, но extra="forbid" сохраняется.
    valid = await client.get("/api/v2/sport-types", params={"limit": "1"})
    assert valid.status_code == 200, valid.text

    unknown = await client.get(
        "/api/v2/sport-types",
        params={"limit": "1", "unexpected": "value"},
    )
    assert unknown.status_code == 422, unknown.text
    assert unknown.json()["error_code"] == "VALIDATION_ERROR"


async def test_payload_too_large_unified(
    database_url: str,
    jwt_key_paths: tuple,
    new_user_payload,
) -> None:
    app = create_app(build_test_settings(database_url, jwt_key_paths, max_body_size_bytes=512))
    payload = new_user_payload()
    payload["city"] = "x" * 2000
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http_client:
        response = await http_client.post("/api/v2/auth/register", json=payload)
        assert response.status_code == 413
        body = response.json()
        assert body["error_code"] == "PAYLOAD_TOO_LARGE"
        assert body["details"] == {"limit_bytes": 512}
        assert body["trace_id"]
        assert response.headers.get("x-request-id")
        assert response.headers.get("cache-control") == "no-store"
        assert response.headers["content-type"].startswith("application/json")
    await app.state.engine.dispose()


async def test_body_limit_rejects_chunked_body() -> None:
    sent: list[dict[str, object]] = []
    chunks = iter(
        [
            {"type": "http.request", "body": b"a" * 300, "more_body": True},
            {"type": "http.request", "body": b"b" * 300, "more_body": False},
        ]
    )

    async def receive() -> dict[str, object]:
        return next(chunks)

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    async def downstream(scope, receive, send) -> None:
        raise AssertionError("downstream не должен вызываться при 413")

    middleware = BodyLimitMiddleware(downstream, limit_bytes=512)
    await middleware(
        {"type": "http", "method": "POST", "path": "/x", "headers": []},
        receive,
        send,
    )
    assert sent[0]["status"] == 413
    body = json.loads(str(sent[1]["body"].decode("utf-8")))
    assert body["error_code"] == "PAYLOAD_TOO_LARGE"
