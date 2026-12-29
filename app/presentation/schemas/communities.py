# Схемы групп, сообществ и федераций.

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.entities import CommunityKind, CommunityRole
from app.presentation.schemas.common import prepare_uuid


def _prepare_kind(value: object) -> object:
    if isinstance(value, str):
        try:
            return CommunityKind(value)
        except ValueError as exc:
            raise ValueError("Некорректный вид сообщества") from exc
    return value


def _prepare_role(value: object) -> object:
    if isinstance(value, str):
        try:
            return CommunityRole(value)
        except ValueError as exc:
            raise ValueError("Некорректная роль") from exc
    return value


class CreateCommunityRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    kind: CommunityKind
    country: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=100)
    republic: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)

    @field_validator("kind", mode="before")
    @classmethod
    def _validate_kind(cls, value: object) -> object:
        return _prepare_kind(value)


class UpdateCommunityRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    country: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=100)
    republic: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def _validate_patch(self) -> "UpdateCommunityRequest":
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Поле name обязательно")
        return self


class CommunityListParams(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=False, str_strip_whitespace=True)

    q: str | None = Field(default=None, min_length=1, max_length=100)
    kind: CommunityKind | None = None
    city: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)

    @field_validator("kind", mode="before")
    @classmethod
    def _validate_kind(cls, value: object) -> object:
        return _prepare_kind(value)


class CommunityResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: UUID
    name: str
    description: str | None
    kind: CommunityKind
    owner_id: UUID
    owner_username: str
    country: str | None
    region: str | None
    republic: str | None
    city: str | None
    members_count: int
    created_at: datetime
    updated_at: datetime


class CommunityPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[CommunityResponse]
    next_cursor: str | None
    has_more: bool


class CommunityMemberResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: UUID
    username: str
    role: CommunityRole
    created_at: datetime


class CommunityMemberPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[CommunityMemberResponse]
    next_cursor: str | None
    has_more: bool


class CommunityMemberRoleRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    role: CommunityRole

    @field_validator("role", mode="before")
    @classmethod
    def _validate_role(cls, value: object) -> object:
        return _prepare_role(value)

    @field_validator("role")
    @classmethod
    def _validate_allowed_role(cls, value: CommunityRole) -> CommunityRole:
        if value not in {CommunityRole.ADMIN, CommunityRole.MEMBER}:
            raise ValueError("Допустимые роли: ADMIN, MEMBER")
        return value


class CommunityOwnershipRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    new_owner_id: UUID

    @field_validator("new_owner_id", mode="before")
    @classmethod
    def _validate_uuid(cls, value: object) -> object:
        return prepare_uuid(value)
