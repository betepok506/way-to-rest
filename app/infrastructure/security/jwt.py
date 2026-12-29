# RFC-013-05: JWT RS256 (PyJWT). Любой JWT <= 24ч: access 1…1440 минут
# (по умолчанию 15), refresh <= 24ч.
# INV-G04: подпись/проверка через anyio.to_thread.run_sync.
# Принцип wger/SimpleJWT: токен несёт jti, sub (user id), username, token_type.

import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import anyio
import jwt
from pydantic import SecretStr

from app.application.ports import DecodedToken, IssuedToken, TokenDecodeResult
from app.core.exceptions import InfraError
from app.core.time import now_utc
from app.domain.entities import User
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

_JWT_ALGORITHM = "RS256"
_JWT_ISSUER = "waytorest-api"
_REQUIRED_CLAIMS = ("exp", "iat", "sub", "jti", "token_type", "username")


class JwtTokenIssuer:
    def __init__(
        self,
        private_key_pem: SecretStr,
        public_key_pem: str,
        access_minutes: int,
        refresh_hours: int,
    ) -> None:
        # INV-G10: приватный ключ хранится только как SecretStr.
        self._private_key = private_key_pem
        self._public_key = public_key_pem
        self._access_delta = timedelta(minutes=access_minutes)
        self._refresh_delta = timedelta(hours=refresh_hours)

    @classmethod
    def from_files(
        cls,
        private_key_path: Path,
        public_key_path: Path,
        access_minutes: int,
        refresh_hours: int,
    ) -> "JwtTokenIssuer":
        # INV-G10: PEM приватного ключа сразу оборачивается в SecretStr.
        private_key_pem = SecretStr(private_key_path.read_text(encoding="utf-8"))
        public_key_pem = public_key_path.read_text(encoding="utf-8")
        return cls(private_key_pem, public_key_pem, access_minutes, refresh_hours)

    async def issue_access(self, user: User) -> IssuedToken:
        return await self._issue(user, token_type="access", delta=self._access_delta)

    async def issue_refresh(self, user: User) -> IssuedToken:
        return await self._issue(user, token_type="refresh", delta=self._refresh_delta)

    async def _issue(self, user: User, *, token_type: str, delta: timedelta) -> IssuedToken:
        logger.info("jwt_issuer.issue.entering", user_id=str(user.id), token_type=token_type)
        jti = str(uuid.uuid4())
        now = now_utc()
        expires_at = now + delta
        payload = {
            "iss": _JWT_ISSUER,
            "sub": str(user.id),
            "username": user.username,
            "jti": jti,
            "token_type": token_type,
            "iat": now,
            "exp": expires_at,
        }
        # Секрет раскрывается только в момент подписания (INV-G10).
        token = await anyio.to_thread.run_sync(
            _encode_sync, self._private_key.get_secret_value(), payload
        )
        logger.info(
            "jwt_issuer.issue.completed",
            user_id=str(user.id),
            token_type=token_type,
            jti=jti,
            expires_at=expires_at.isoformat(),
        )
        return IssuedToken(token=token, jti=jti, token_type=token_type, expires_at=expires_at)

    async def decode(self, token: str) -> TokenDecodeResult:
        logger.info("jwt_issuer.decode.entering", token_length=len(token))
        try:
            payload = await anyio.to_thread.run_sync(_decode_sync, self._public_key, token)
        except jwt.ExpiredSignatureError:
            logger.warning("jwt_issuer.decode.expired")
            return TokenDecodeResult(status="expired")
        except jwt.InvalidTokenError:
            logger.warning("jwt_issuer.decode.invalid", exc_info=True)
            return TokenDecodeResult(status="invalid")

        try:
            decoded = DecodedToken(
                user_id=uuid.UUID(str(payload["sub"])),
                username=str(payload["username"]),
                token_type=str(payload["token_type"]),
                jti=str(payload["jti"]),
                expires_at=datetime.fromtimestamp(cast(int, payload["exp"]), tz=UTC),
            )
        except (KeyError, TypeError, ValueError):
            # Подписанный, но некорректный payload не должен приводить к 500.
            logger.warning("jwt_issuer.decode.malformed")
            return TokenDecodeResult(status="invalid")
        logger.info(
            "jwt_issuer.decode.valid",
            user_id=str(decoded.user_id),
            token_type=decoded.token_type,
            jti=decoded.jti,
        )
        return TokenDecodeResult(status="valid", token=decoded)


def _encode_sync(private_key_pem: str, payload: dict[str, object]) -> str:
    return jwt.encode(payload, private_key_pem, algorithm=_JWT_ALGORITHM)


def _decode_sync(public_key_pem: str, token: str) -> dict[str, object]:
    return jwt.decode(
        token,
        public_key_pem,
        algorithms=[_JWT_ALGORITHM],
        issuer=_JWT_ISSUER,
        options={"require": list(_REQUIRED_CLAIMS)},
    )


def ensure_key_pair(
    private_key_path: Path,
    public_key_path: Path,
    *,
    allow_generate: bool = True,
) -> None:
    """Проверяет/создаёт RSA-2048 пару; приватный ключ chmod 600.

    В production генерация ключей на старте запрещена: ключи должны приходить
    из секрет-хранилища (fail-fast, иначе токены станут невалидными после рестарта).
    """
    private_exists = private_key_path.exists()
    public_exists = public_key_path.exists()
    if private_exists and public_exists:
        logger.info("jwt_keys.reused", private=str(private_key_path))
        return
    if private_exists != public_exists:
        raise InfraError(
            "JWT_KEY_PAIR_INCOMPLETE",
            {
                "private_key_exists": private_exists,
                "public_key_exists": public_exists,
            },
        )
    if not allow_generate:
        raise InfraError(
            "JWT_KEYS_MISSING",
            {
                "private_key_path": str(private_key_path),
                "public_key_path": str(public_key_path),
            },
        )

    logger.info("jwt_keys.generating")
    private_key_path.parent.mkdir(parents=True, exist_ok=True)
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    # Создаём сразу с правами 0600, без окна с default-umask.
    fd = os.open(
        private_key_path,
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o600,
    )
    with os.fdopen(fd, "wb") as private_file:
        private_file.write(private_pem)
    public_key_path.write_bytes(public_pem)
    private_key_path.chmod(0o600)
    logger.info("jwt_keys.generated", private=str(private_key_path))
