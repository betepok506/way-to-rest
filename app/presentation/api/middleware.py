# RFC-001/RFC-003: middleware request-контекста — request_id и trace_id в каждом логе.

import time
import uuid
from re import compile as re_compile

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.infrastructure.logging import get_logger, request_context

logger = get_logger(__name__)

_REQUEST_ID_PATTERN = re_compile(r"^[A-Za-z0-9._-]{1,128}$")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Навешивает request_id на каждый запрос; логирует вход/выход целиком."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get("X-Request-ID")
        request_id = (
            incoming
            if incoming is not None and _REQUEST_ID_PATTERN.fullmatch(incoming)
            else str(uuid.uuid4())
        )
        request.state.request_id = request_id
        start = time.perf_counter()
        with request_context(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        ):
            logger.info("request.entering")
            try:
                response = await call_next(request)
            except Exception:
                # 500 формирует ServerErrorMiddleware снаружи; логируем факт и
                # длительность здесь, чтобы сохранить request_id в логе.
                logger.error(
                    "request.failed",
                    status_code=500,
                    duration_ms=round((time.perf_counter() - start) * 1000, 2),
                    exc_info=True,
                )
                raise
            response.headers["X-Request-ID"] = request_id
            # Базовая production-гигиена заголовков ответа.
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault("Referrer-Policy", "no-referrer")
            if request.url.path.startswith("/api/"):
                response.headers.setdefault("Cache-Control", "no-store")
            if request.app.state.settings.environment == "production":
                response.headers.setdefault(
                    "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
                )
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "request.completed",
                status_code=response.status_code,
                duration_ms=duration_ms,
            )
        return response
