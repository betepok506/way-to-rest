# RFC-013-06: rate limiting публичных эндпоинтов (in-memory sliding window).
# Отклонение от slowapi: свой лёгкий limiter без внешних зависимостей;
# для multi-process потребуется Redis-бэкенд (отмечено в спеке).

import time
from collections import defaultdict, deque
from hashlib import sha256
from math import ceil

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.infrastructure.logging import get_logger
from app.infrastructure.tracing import current_trace_id

logger = get_logger(__name__)

_EXEMPT_PATHS = frozenset({"/health", "/ready", "/docs", "/redoc", "/openapi.json"})


class SlidingWindowLimiter:
    """Скользящее окно: не более limit запросов за 60 секунд на ключ."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._checks = 0

    def check(self, key: str, limit: int, window_seconds: float = 60.0) -> tuple[bool, float]:
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] >= window_seconds:
            bucket.popleft()
        self._checks += 1
        if self._checks % 1000 == 0:
            self._purge_stale(now, window_seconds)
        if len(bucket) >= limit:
            retry_after = round(window_seconds - (now - bucket[0]), 1)
            return False, max(retry_after, 0.1)
        bucket.append(now)
        return True, 0.0

    def _purge_stale(self, now: float, window_seconds: float) -> None:
        """PRD: не копим ключи IP, которые давно не обращались."""
        stale = [
            key
            for key, bucket in self._hits.items()
            if not bucket or now - bucket[-1] >= window_seconds
        ]
        for key in stale:
            del self._hits[key]


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: ASGIApp,
        default_limit: int = 120,
        auth_limit: int = 10,
        auth_prefixes: tuple[str, ...] = ("/api/v2/auth/",),
    ) -> None:
        super().__init__(app)
        self._limiter = SlidingWindowLimiter()
        self._default_limit = default_limit
        self._auth_limit = auth_limit
        self._auth_prefixes = auth_prefixes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        if path in _EXEMPT_PATHS:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        if path.startswith(self._auth_prefixes):
            limit = self._auth_limit
            scope = "auth"
        else:
            limit = self._default_limit
            scope = "default"

        allowed, retry_after = self._limiter.check(f"{scope}:{client_ip}", limit)
        if not allowed:
            # INV-001-04: сырой IP — персональные данные; в лог только хеш.
            client_ip_hash = sha256(client_ip.encode("utf-8")).hexdigest()[:16]
            logger.warning(
                "rate_limit.exceeded",
                client_ip_hash=client_ip_hash,
                path=path,
                scope=scope,
                retry_after=retry_after,
            )
            return JSONResponse(
                status_code=429,
                content={
                    "error_code": "RATE_LIMIT_EXCEEDED",
                    "message": "Превышен лимит запросов; повторите позже",
                    "details": {"retry_after_seconds": retry_after},
                    # RFC-005: единая форма ошибки — trace_id из текущего спана запроса.
                    "trace_id": current_trace_id(),
                },
                # RFC 9110: Retry-After — целое число секунд.
                headers={"Retry-After": str(ceil(retry_after))},
            )
        return await call_next(request)
