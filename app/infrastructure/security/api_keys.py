# Генерация и хеширование длинных API-ключей (принцип wger: secrets.token_urlsafe).

import hashlib
import secrets


class SecureApiKeyGenerator:
    def generate(self) -> str:
        return secrets.token_urlsafe(40)


class Sha256ApiKeyHasher:
    """RFC-013: в БД хранится только SHA-256 ключа, не сам секрет."""

    def hash_key(self, key: str) -> str:
        return hashlib.sha256(key.encode("utf-8")).hexdigest()
