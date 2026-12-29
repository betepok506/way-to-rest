# FEAT-015: схемы админки коэффициентов и титулов.

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.entities import RatingMetric, RatingSport, WorkoutKind

_COLOR_PATTERN = r"^#[0-9A-Fa-f]{6}$"
_CODE_PATTERN = r"^[A-Za-z][A-Za-z0-9_]{1,31}$"
_MAX_COEFFICIENT = 1_000_000.0


def _prepare_enum(value: object, enum_type: type[WorkoutKind]) -> object:
    if isinstance(value, str):
        try:
            return enum_type(value)
        except ValueError as exc:
            raise ValueError("Некорректное значение справочника") from exc
    return value


class AdminOverviewResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    users_count: int
    active_users_count: int


class SportFieldCreateRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    sport: WorkoutKind
    metric: RatingMetric
    coefficient: float = Field(ge=0, le=_MAX_COEFFICIENT, allow_inf_nan=False)

    @field_validator("sport", mode="before")
    @classmethod
    def _validate_sport(cls, value: object) -> object:
        return _prepare_enum(value, WorkoutKind)

    @field_validator("metric", mode="before")
    @classmethod
    def _validate_metric(cls, value: object) -> object:
        if isinstance(value, str):
            try:
                return RatingMetric(value)
            except ValueError as exc:
                raise ValueError("Некорректная метрика") from exc
        return value


class SportFieldUpdateRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    coefficient: float = Field(ge=0, le=_MAX_COEFFICIENT, allow_inf_nan=False)


class SportFieldResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: UUID
    sport: WorkoutKind
    metric: RatingMetric
    coefficient: float
    created_at: datetime
    updated_at: datetime


class SportFieldPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[SportFieldResponse]
    next_cursor: str | None
    has_more: bool


class ParticipantCategoryCreateRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    code: str = Field(pattern=_CODE_PATTERN, max_length=32)
    name: str = Field(min_length=1, max_length=100)
    coefficient: float = Field(gt=0, le=_MAX_COEFFICIENT, allow_inf_nan=False)


class ParticipantCategoryUpdateRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    coefficient: float | None = Field(
        default=None,
        gt=0,
        le=_MAX_COEFFICIENT,
        allow_inf_nan=False,
    )


class ParticipantCategoryResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: UUID
    code: str
    name: str
    coefficient: float
    sort_order: int
    created_at: datetime
    updated_at: datetime


class ParticipantCategoryPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[ParticipantCategoryResponse]
    next_cursor: str | None
    has_more: bool


class RatingTitleCreateRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    sport: RatingSport
    title: str = Field(min_length=1, max_length=100)
    color: str = Field(pattern=_COLOR_PATTERN)
    min_points: int = Field(ge=0)

    @field_validator("sport", mode="before")
    @classmethod
    def _validate_sport(cls, value: object) -> object:
        if isinstance(value, str):
            try:
                return RatingSport(value)
            except ValueError as exc:
                raise ValueError("Некорректный вид") from exc
        return value


class RatingTitleUpdateRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=100)
    color: str | None = Field(default=None, pattern=_COLOR_PATTERN)
    min_points: int | None = Field(default=None, ge=0)


class RatingTitleResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: UUID
    sport: RatingSport
    title: str
    color: str
    min_points: int
    created_at: datetime
    updated_at: datetime


class RatingTitlePageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[RatingTitleResponse]
    next_cursor: str | None
    has_more: bool
