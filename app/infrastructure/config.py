# RFC-004: конфигурация через pydantic-settings, синглтон get_settings().
# INV-G09/G10: секреты только через SecretStr, os.getenv() запрещён.

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "waytorest-api"
    environment: Literal["development", "staging", "production"] = "development"

    database_url: SecretStr
    test_database_url: SecretStr | None = None
    # Переопределение для Alembic CLI (например, тестовый контейнер), INV-G09.
    alembic_database_url: SecretStr | None = None
    # RFC-006: размер пула соединений.
    db_pool_size: int = Field(default=10, gt=0)

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["console", "json"] = "console"

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    jwt_private_key_path: Path = Path("keys/jwt_private.pem")
    jwt_public_key_path: Path = Path("keys/jwt_public.pem")
    # RFC-013-05: срок жизни любого JWT не более 24 часов.
    jwt_access_token_minutes: int = Field(default=15, gt=0, le=1440)
    # RFC-013-05: срок жизни JWT не более 24 часов.
    jwt_refresh_token_hours: int = Field(default=24, gt=0, le=24)

    rate_limit_per_minute: int = Field(default=120, gt=0)
    auth_rate_limit_per_minute: int = Field(default=10, gt=0)

    # Production: ограничение размера тела запроса (FastAPI RequestBodyLimitMiddleware).
    max_body_size_bytes: int = Field(default=1_048_576, gt=0)
    # Production: по умолчанию документация отключена; включается явно.
    docs_enabled: bool | None = None

    # RFC-009: readiness-проверка БД не должна висеть дольше таймаута.
    readiness_check_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    # RFC-010: TTL ключей идемпотентности.
    idempotency_ttl_hours: int = Field(default=24, gt=0, le=168)
    # Операции, для которых Idempotency-Key обязателен, например
    # ["POST /api/v2/user/api-key"]. По умолчанию обязательны критические
    # создания сообществ и тренировок.
    idempotency_required_paths: list[str] = Field(
        default_factory=lambda: [
            "POST /api/v2/communities",
            "POST /api/v2/workouts",
        ]
    )
    # Интервал регулярного запуска CLI напоминаний, минуты.
    notification_reminder_interval_minutes: int = Field(default=5, ge=1, le=1440)

    tracing_otlp_endpoint: str | None = None

    @model_validator(mode="after")
    def _validate_cors_production(self) -> Self:
        # INV-G11: CORS ["*"] запрещён в production.
        if self.environment == "production" and "*" in self.cors_origins:
            raise ValueError("CORS allow_origins не может быть ['*'] в production (INV-G11)")
        return self

    @property
    def api_docs_enabled(self) -> bool:
        if self.docs_enabled is not None:
            return self.docs_enabled
        return self.environment != "production"

    @property
    def database_url_plain(self) -> str:
        return self.database_url.get_secret_value()

    @property
    def test_database_url_plain(self) -> str | None:
        return self.test_database_url.get_secret_value() if self.test_database_url else None

    @property
    def alembic_database_url_plain(self) -> str | None:
        if self.alembic_database_url is None:
            return None
        return self.alembic_database_url.get_secret_value()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
