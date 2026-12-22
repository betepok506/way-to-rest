# RFC-003: Pydantic V2 схемы запросов/ответов auth-эндпоинтов.

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

_USERNAME_PATTERN = r"^[a-zA-Z0-9_.-]{3,150}$"
_BCRYPT_MAX_BYTES = 72


def _check_password_bytes(value: str) -> str:
    """bcrypt принимает максимум 72 байта; обрезать пароль молча нельзя."""
    if len(value.encode("utf-8")) > _BCRYPT_MAX_BYTES:
        raise ValueError(f"Пароль не должен превышать {_BCRYPT_MAX_BYTES} байта")
    return value


class RegisterRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    username: str = Field(
        pattern=_USERNAME_PATTERN,
        min_length=3,
        max_length=150,
        description="Логин: латиница, цифры, точка, дефис, подчёркивание",
    )
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=8, max_length=72)
    country: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=100)
    republic: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    time_zone: str | None = Field(default=None, max_length=64)

    @field_validator("password")
    @classmethod
    def _validate_password_length(cls, value: str) -> str:
        return _check_password_bytes(value)


class LoginRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    login: str = Field(min_length=3, max_length=254, description="Username или email")
    password: str = Field(min_length=1, max_length=72)

    @field_validator("password")
    @classmethod
    def _validate_password_length(cls, value: str) -> str:
        return _check_password_bytes(value)


class TokenPairResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    access_expires_at: datetime
    refresh_expires_at: datetime


class RefreshRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    refresh_token: str = Field(min_length=10)


class TokenVerifyRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    token: str = Field(min_length=10)


class TokenVerifyResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    valid: bool
    user_id: UUID | None
    username: str | None
    token_type: str | None
    expires_at: datetime | None


class ErrorResponse(BaseModel):
    """RFC-005: единый контракт ошибки."""

    model_config = ConfigDict(strict=True, extra="forbid")

    error_code: str
    message: str
    details: dict[str, object] | None
    trace_id: str | None
