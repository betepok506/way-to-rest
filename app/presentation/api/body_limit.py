# RFC-005/RFC-009: единый 413 PAYLOAD_TOO_LARGE вместо text/plain от фреймворка.

import json
from typing import cast

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.infrastructure.logging import get_logger
from app.presentation.api.error_payload import error_payload

logger = get_logger(__name__)


class BodyLimitMiddleware:
    """Ограничивает суммарный размер тела запроса.

    Размещается внутри CORS/rate limit (чтобы ответ 413 получил стандартные
    заголовки и учёлся в лимите) и снаружи idempotency (тело читается здесь).
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        limit_bytes: int,
        path_limits: dict[str, int] | None = None,
    ) -> None:
        self._app = app
        self._limit_bytes = limit_bytes
        self._path_limits = path_limits or {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        limit_bytes = self._path_limits.get(path, self._limit_bytes)
        headers = Headers(scope=scope)
        declared = headers.get("content-length")
        if declared is not None:
            try:
                content_length = int(declared)
            except ValueError:
                content_length = None
            if content_length is not None and content_length > limit_bytes:
                await self._reject(scope, send, limit_bytes)
                return

        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunk = cast(bytes, message.get("body", b""))
            total += len(chunk)
            if total > limit_bytes:
                await self._reject(scope, send, limit_bytes)
                return
            chunks.append(chunk)
            if not message.get("more_body", False):
                break

        body = b"".join(chunks)
        body_sent = False

        async def replay_receive() -> Message:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self._app(scope, replay_receive, send)

    async def _reject(self, scope: Scope, send: Send, limit_bytes: int) -> None:
        path = str(scope.get("path", ""))
        logger.warning(
            "request.too_large",
            path=path,
            limit_bytes=limit_bytes,
        )
        body = json.dumps(
            error_payload(
                "PAYLOAD_TOO_LARGE",
                "Размер тела запроса превышает допустимый лимит",
                {"limit_bytes": limit_bytes},
            ),
            ensure_ascii=False,
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
