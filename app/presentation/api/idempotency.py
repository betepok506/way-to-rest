# RFC-010: идемпотентность POST/PUT/PATCH по заголовку Idempotency-Key.
# Pure ASGI middleware: читает тело запроса и перехватывает ответ для сохранения.

import asyncio
import hashlib
import json
from datetime import timedelta
from re import compile as re_compile
from typing import cast

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.application.ports import ApiKeyHasher, IdempotencyRecord, TokenIssuer
from app.core.time import now_utc
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.repositories.api_key_repository import (
    SqlApiKeyRepository,
)
from app.infrastructure.persistence.repositories.idempotency_repository import (
    SqlIdempotencyStore,
)
from app.presentation.api.error_payload import error_payload

logger = get_logger(__name__)

_IDEMPOTENCY_METHODS = frozenset({"POST", "PUT", "PATCH"})
_IDEMPOTENCY_KEY_PATTERN = re_compile(r"^[\x21-\x7e]{1,255}$")
_MAX_STORED_RESPONSE_BYTES = 1_048_576
_CLEANUP_INTERVAL_SECONDS = 3600.0
_CLEANUP_INITIAL_DELAY_SECONDS = 60.0


class IdempotencyMiddleware:
    """Повтор с тем же ключом и телом возвращает сохранённый ответ (RFC-010)."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        ttl_hours: int = 24,
        required_operations: frozenset[str] = frozenset(),
    ) -> None:
        self._app = app
        self._ttl = timedelta(hours=ttl_hours)
        self._required_operations = required_operations

    def _sessionmaker(self, scope: Scope) -> async_sessionmaker[AsyncSession]:
        """Берём sessionmaker из app.state в момент запроса (подмена в тестах и DI)."""
        app = cast(FastAPI, scope["app"])
        return cast(async_sessionmaker[AsyncSession], app.state.sessionmaker)

    def _issuer(self, scope: Scope) -> TokenIssuer:
        app = cast(FastAPI, scope["app"])
        return cast(TokenIssuer, app.state.token_issuer)

    def _api_key_hasher(self, scope: Scope) -> ApiKeyHasher:
        app = cast(FastAPI, scope["app"])
        return cast(ApiKeyHasher, app.state.api_key_hasher)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or str(scope["method"]) not in _IDEMPOTENCY_METHODS:
            await self._app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        key = headers.get("Idempotency-Key")
        if key is None:
            operation = f"{scope['method']} {scope['path']}"
            if operation in self._required_operations:
                await self._send_error(
                    send,
                    400,
                    "IDEMPOTENCY_KEY_REQUIRED",
                    "Для этой операции требуется заголовок Idempotency-Key",
                    path=str(scope["path"]),
                )
                return
            await self._app(scope, receive, send)
            return
        if _IDEMPOTENCY_KEY_PATTERN.fullmatch(key) is None:
            await self._send_error(
                send,
                400,
                "INVALID_IDEMPOTENCY_KEY",
                "Некорректный заголовок Idempotency-Key",
                path=str(scope["path"]),
            )
            return

        sessionmaker = self._sessionmaker(scope)
        body = await self._read_request_body(receive)
        request_hash = self._request_hash(scope, body)
        identity = await self._resolve_identity(scope, headers, sessionmaker)

        async with sessionmaker() as session:
            record = await SqlIdempotencyStore(session).get(identity, key)
        if record is not None:
            await self._handle_existing(scope, send, record, request_hash)
            return

        async with sessionmaker() as session:
            reserved = await SqlIdempotencyStore(session).reserve(
                identity, key, request_hash, now_utc() + self._ttl
            )
        if not reserved:
            await self._send_error(
                send,
                409,
                "IDEMPOTENCY_KEY_IN_PROGRESS",
                "Запрос с этим ключом идемпотентности ещё выполняется",
                path=str(scope["path"]),
                headers={"Retry-After": "1"},
            )
            return

        capture = _ResponseCapture(send)
        try:
            await self._app(scope, self._replay_receive(receive, body), capture)
        except BaseException:
            await self._delete_reservation(sessionmaker, identity, key)
            raise

        if capture.status_code is None or capture.status_code >= 500 or capture.overflow:
            # 5xx и слишком большие ответы не сохраняем: клиент может повторить.
            await self._delete_reservation(sessionmaker, identity, key)
            return

        try:
            async with sessionmaker() as session:
                await SqlIdempotencyStore(session).complete(
                    identity,
                    key,
                    status_code=capture.status_code,
                    body=capture.body,
                    headers=capture.header_pairs(),
                )
        except Exception:
            # Ответ уже отправлен клиенту; резервация истечёт по TTL.
            logger.error("idempotency.store_failed", exc_info=True)

    async def _handle_existing(
        self,
        scope: Scope,
        send: Send,
        record: IdempotencyRecord,
        request_hash: str,
    ) -> None:
        path = str(scope.get("path", ""))
        if record.request_hash != request_hash:
            logger.warning("idempotency.key_reused", path=path)
            await self._send_error(
                send,
                409,
                "IDEMPOTENCY_KEY_REUSED",
                "Ключ идемпотентности уже использован с другим запросом",
                path=path,
            )
            return
        if (
            record.status_code is None
            or record.response_body is None
            or record.response_headers is None
        ):
            logger.info("idempotency.in_progress", path=path)
            await self._send_error(
                send,
                409,
                "IDEMPOTENCY_KEY_IN_PROGRESS",
                "Запрос с этим ключом идемпотентности ещё выполняется",
                path=path,
                headers={"Retry-After": "1"},
            )
            return

        logger.info(
            "idempotency.replayed",
            path=path,
            status_code=record.status_code,
        )
        response_headers: list[tuple[bytes, bytes]] = [
            (name.encode("latin-1"), value.encode("latin-1"))
            for name, value in record.response_headers
        ]
        response_headers.append((b"idempotent-replayed", b"true"))
        await send(
            {
                "type": "http.response.start",
                "status": record.status_code,
                "headers": response_headers,
            }
        )
        await send({"type": "http.response.body", "body": record.response_body})

    async def _send_error(
        self,
        send: Send,
        status_code: int,
        error_code: str,
        message: str,
        *,
        path: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        # INV-G20: все ошибки middleware логируются без ключа, тела и Authorization.
        # Событие error-catalog: idempotency.error (warning).
        logger.warning(
            "idempotency.error",
            error_code=error_code,
            status_code=status_code,
            path=path,
        )
        body = json.dumps(error_payload(error_code, message), ensure_ascii=False).encode("utf-8")
        raw_headers: list[tuple[bytes, bytes]] = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
        ]
        if headers:
            raw_headers.extend(
                (name.lower().encode("latin-1"), value.encode("latin-1"))
                for name, value in headers.items()
            )
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": raw_headers,
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def _delete_reservation(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        identity: str,
        key: str,
    ) -> None:
        try:
            async with sessionmaker() as session:
                await SqlIdempotencyStore(session).delete(identity, key)
        except Exception:
            logger.warning("idempotency.delete_failed", exc_info=True)

    async def _resolve_identity(
        self,
        scope: Scope,
        headers: Headers,
        sessionmaker: async_sessionmaker[AsyncSession],
    ) -> str:
        authorization = headers.get("authorization", "")
        scheme, _, credentials = authorization.partition(" ")
        scheme_lower = scheme.lower()
        if credentials and scheme_lower == "bearer":
            decoded = await self._issuer(scope).decode(credentials)
            if decoded.status == "valid" and decoded.token is not None:
                return f"user:{decoded.token.user_id}"
        elif credentials and scheme_lower == "token":
            async with sessionmaker() as session:
                api_key = await SqlApiKeyRepository(
                    session, self._api_key_hasher(scope)
                ).get_by_key(credentials)
            if api_key is not None:
                return f"user:{api_key.user_id}"
        client = scope.get("client")
        client_ip = str(client[0]) if client else "unknown"
        return f"anon:{client_ip}"

    async def _read_request_body(self, receive: Receive) -> bytes:
        chunks: list[bytes] = []
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                break
            if message["type"] != "http.request":
                continue
            chunk = cast(bytes, message.get("body", b""))
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        return b"".join(chunks)

    def _replay_receive(self, receive: Receive, body: bytes) -> Receive:
        body_sent = False

        async def replay() -> Message:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        return replay

    def _request_hash(self, scope: Scope, body: bytes) -> str:
        digest = hashlib.sha256()
        digest.update(str(scope["method"]).encode("ascii"))
        digest.update(b"\n")
        digest.update(str(scope["path"]).encode("utf-8"))
        digest.update(b"\n")
        digest.update(cast(bytes, scope.get("query_string", b"")))
        digest.update(b"\n")
        digest.update(body)
        return digest.hexdigest()


class _ResponseCapture:
    """Прокси для send: пропускает сообщения наружу и копит ответ."""

    def __init__(self, send: Send) -> None:
        self._send = send
        self.status_code: int | None = None
        self._headers: list[tuple[bytes, bytes]] = []
        self._chunks: list[bytes] = []
        self._size = 0
        self.overflow = False

    async def __call__(self, message: Message) -> None:
        message_type = str(message["type"])
        if message_type == "http.response.start":
            self.status_code = int(message["status"])
            self._headers = cast(list[tuple[bytes, bytes]], list(message.get("headers", [])))
        elif message_type == "http.response.body":
            chunk = cast(bytes, message.get("body", b""))
            if not self.overflow:
                self._size += len(chunk)
                if self._size > _MAX_STORED_RESPONSE_BYTES:
                    # Не копим память без границы: ответ уже прошёл наружу.
                    self.overflow = True
                    self._chunks.clear()
                else:
                    self._chunks.append(chunk)
        await self._send(message)

    @property
    def body(self) -> bytes:
        return b"".join(self._chunks)

    def header_pairs(self) -> list[list[str]]:
        return [[name.decode("latin-1"), value.decode("latin-1")] for name, value in self._headers]


async def purge_expired_idempotency_keys(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    interval_seconds: float = _CLEANUP_INTERVAL_SECONDS,
    initial_delay_seconds: float = _CLEANUP_INITIAL_DELAY_SECONDS,
) -> None:
    """RFC-010-02: фоновая очистка истёкших ключей."""
    await asyncio.sleep(initial_delay_seconds)
    while True:
        try:
            async with sessionmaker() as session:
                removed = await SqlIdempotencyStore(session).purge_expired()
            logger.info("idempotency.purged", removed=removed)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("idempotency.purge_failed", exc_info=True)
        await asyncio.sleep(interval_seconds)
