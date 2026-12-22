# RFC-013-04: хеширование пароля bcrypt (INV-G04: blocking-вызов через to_thread).
# bcrypt 5.x: max 72 байта пароля; молчаливое обрезание запрещено.

import anyio

from app.core.exceptions import DomainError
from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

_BCRYPT_MAX_BYTES = 72


def _to_bytes(password: str) -> bytes:
    return password.encode("utf-8")


class BcryptPasswordHasher:
    async def hash_password(self, password: str) -> str:
        logger.info("password_hasher.hash.entering")
        raw = _to_bytes(password)
        if len(raw) > _BCRYPT_MAX_BYTES:
            # Схемы валидируют длину; защита для прямых вызовов адаптера.
            raise DomainError(
                "PASSWORD_TOO_LONG",
                f"Пароль не должен превышать {_BCRYPT_MAX_BYTES} байта",
                422,
                {"field": "password"},
            )
        hashed = await anyio.to_thread.run_sync(_hash_sync, raw)
        logger.info("password_hasher.hash.completed")
        return hashed

    async def verify_password(self, password: str, hashed: str) -> bool:
        logger.info("password_hasher.verify.entering")
        raw = _to_bytes(password)
        if len(raw) > _BCRYPT_MAX_BYTES:
            # Некорректный ввод не должен ронять bcrypt; считаем пароль неверным.
            logger.warning("password_hasher.verify.too_long")
            return False
        ok = await anyio.to_thread.run_sync(_verify_sync, raw, hashed)
        logger.info("password_hasher.verify.completed", ok=ok)
        return ok


def _hash_sync(raw: bytes) -> str:
    import bcrypt

    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12)).decode("utf-8")


def _verify_sync(raw: bytes, hashed: str) -> bool:
    import bcrypt

    try:
        return bcrypt.checkpw(raw, hashed.encode("utf-8"))
    except ValueError:
        # Повреждённый/нечитаемый хеш — не пароль подошёл.
        return False
