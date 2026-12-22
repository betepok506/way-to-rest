# Схемы тренировок: discriminated union по виду и специфические details.

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from app.domain.entities import WorkoutKind
from app.presentation.schemas.common import prepare_datetime


class RunningWorkoutDetails(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    heart_rate_avg: int | None = Field(default=None, ge=30, le=250)
    elevation_gain_m: float | None = Field(default=None, ge=0)
    rpe: int | None = Field(default=None, ge=1, le=10)


class GymSet(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    reps: int = Field(gt=0)
    weight_kg: float = Field(ge=0)


class GymExercise(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    sets: list[GymSet] = Field(min_length=1)


class GymWorkoutDetails(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    rpe: int | None = Field(default=None, ge=1, le=10)
    exercises: list[GymExercise] = Field(min_length=1)


class CreateRunningWorkoutRequest(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    kind: Literal["RUNNING"]
    started_at: datetime
    duration_minutes: int = Field(gt=0)
    calories: int | None = Field(default=None, ge=0)
    distance_km: float = Field(gt=0)
    details: RunningWorkoutDetails = Field(default_factory=RunningWorkoutDetails)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("started_at", mode="before")
    @classmethod
    def _validate_datetime(cls, value: object) -> object:
        return prepare_datetime(value)


class CreateGymWorkoutRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    kind: Literal["GYM"]
    started_at: datetime
    duration_minutes: int = Field(gt=0)
    calories: int | None = Field(default=None, ge=0)
    details: GymWorkoutDetails
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("started_at", mode="before")
    @classmethod
    def _validate_datetime(cls, value: object) -> object:
        return prepare_datetime(value)


CreateWorkoutRequest = Annotated[
    CreateRunningWorkoutRequest | CreateGymWorkoutRequest,
    Field(discriminator="kind"),
]


class UpdateRunningWorkoutRequest(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )

    kind: Literal["RUNNING"]
    started_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, gt=0)
    calories: int | None = Field(default=None, ge=0)
    distance_km: float | None = Field(default=None, gt=0)
    details: RunningWorkoutDetails | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("started_at", mode="before")
    @classmethod
    def _validate_datetime(cls, value: object) -> object:
        return prepare_datetime(value)

    @model_validator(mode="after")
    def _validate_patch(self) -> "UpdateRunningWorkoutRequest":
        for field in ("started_at", "duration_minutes", "distance_km", "details"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"Поле {field} обязательно")
        return self


class UpdateGymWorkoutRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    kind: Literal["GYM"]
    started_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, gt=0)
    calories: int | None = Field(default=None, ge=0)
    details: GymWorkoutDetails | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("started_at", mode="before")
    @classmethod
    def _validate_datetime(cls, value: object) -> object:
        return prepare_datetime(value)

    @model_validator(mode="after")
    def _validate_patch(self) -> "UpdateGymWorkoutRequest":
        for field in ("started_at", "duration_minutes", "details"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"Поле {field} обязательно")
        return self


UpdateWorkoutRequest = Annotated[
    UpdateRunningWorkoutRequest | UpdateGymWorkoutRequest,
    Field(discriminator="kind"),
]


class WorkoutListParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: WorkoutKind | None = None
    started_from: datetime | None = None
    started_to: datetime | None = None
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)

    @field_validator("started_from", "started_to", mode="before")
    @classmethod
    def _validate_datetime(cls, value: object) -> object:
        return prepare_datetime(value)

    @model_validator(mode="after")
    def _validate_range(self) -> "WorkoutListParams":
        if (
            self.started_from is not None
            and self.started_to is not None
            and self.started_from > self.started_to
        ):
            raise ValueError("started_to должно быть не меньше started_from")
        return self


class WorkoutResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    id: UUID
    user_id: UUID
    kind: WorkoutKind
    started_at: datetime
    duration_minutes: int
    calories: int | None
    distance_km: float | None
    total_volume_kg: float | None
    details: RunningWorkoutDetails | GymWorkoutDetails
    notes: str | None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def _validate_details_kind(self) -> "WorkoutResponse":
        if self.kind == WorkoutKind.RUNNING and not isinstance(
            self.details,
            RunningWorkoutDetails,
        ):
            raise ValueError("Для RUNNING нужны детали бега")
        if self.kind == WorkoutKind.GYM and not isinstance(
            self.details,
            GymWorkoutDetails,
        ):
            raise ValueError("Для GYM нужны детали зала")
        return self

    @field_serializer("details")
    def _serialize_details(
        self,
        details: RunningWorkoutDetails | GymWorkoutDetails,
    ) -> dict[str, object]:
        return details.model_dump(exclude_none=True)


class WorkoutPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[WorkoutResponse]
    next_cursor: str | None
    has_more: bool
