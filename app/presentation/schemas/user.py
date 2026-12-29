# RFC-003: Pydantic V2 схемы для профиля пользователя и API-ключей.

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CategoryRefResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    code: str
    name: str


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: UUID
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    time_zone: str | None
    first_name: str | None
    last_name: str | None
    middle_name: str | None
    category: CategoryRefResponse | None
    updated_at: datetime


class UserResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: UUID
    username: str
    email: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CurrentUserResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    user: UserResponse
    profile: UserProfileResponse
    is_admin: bool


class UpdateProfileRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    country: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=100)
    republic: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    time_zone: str | None = Field(default=None, max_length=64)
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    middle_name: str | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=32)
    clear_fields: list[
        Literal[
            "country",
            "region",
            "republic",
            "city",
            "time_zone",
            "first_name",
            "last_name",
            "middle_name",
        ]
    ] = Field(default_factory=list)


class ApiKeyResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    key: str
    created_at: datetime


class ApiKeyMetadataResponse(BaseModel):
    """RFC-013: после создания секрет больше не возвращается."""

    model_config = ConfigDict(strict=True, extra="forbid")

    created_at: datetime


class MessageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    message: str
    revoked_tokens: int | None = None


class PublicUserProfileResponse(BaseModel):
    """Публичная часть профиля: без email, activity, time_zone и технических полей."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id: UUID
    username: str
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    first_name: str | None
    last_name: str | None
    middle_name: str | None
    full_name: str | None
    category: CategoryRefResponse | None
