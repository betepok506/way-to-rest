# FEAT-001: Pydantic V2-схемы событий, участников и справочника видов спорта.

from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.entities import (
    AccessType,
    EventSortField,
    ParticipantStatus,
    SortOrder,
)

_REQUIRED_UPDATE_FIELDS = (
    "name",
    "description",
    "sport_type_id",
    "access_type",
    "starts_at",
    "ends_at",
    "address",
    "latitude",
    "longitude",
)


def _prepare_uuid(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return UUID(value)
        except ValueError as exc:
            raise ValueError("Некорректный UUID") from exc
    return value


def _prepare_datetime(value: object) -> object:
    if value is None:
        return None
    parsed = value
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Некорректная дата и время") from exc
    if isinstance(parsed, datetime):
        if parsed.tzinfo is None:
            raise ValueError("Дата и время должны содержать часовой пояс")
        return parsed.astimezone(UTC)
    return parsed


def _prepare_access_type(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return AccessType(value)
        except ValueError as exc:
            raise ValueError("Некорректный тип доступности") from exc
    return value


class CreateEventRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    description: str = Field(min_length=1, max_length=2000)
    sport_type_id: UUID
    access_type: AccessType
    starts_at: datetime
    ends_at: datetime
    time_zone: str | None = Field(default=None, max_length=64)
    place_name: str | None = Field(default=None, max_length=200)
    address: str = Field(min_length=1, max_length=500)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    equipment: str | None = Field(default=None, max_length=1000)
    restrictions: str | None = Field(default=None, max_length=1000)
    max_participants: int | None = Field(default=None, ge=1, le=10000)
    community_id: UUID | None = None

    @field_validator("sport_type_id", "community_id", mode="before")
    @classmethod
    def _validate_uuid(cls, value: object) -> object:
        return _prepare_uuid(value)

    @field_validator("starts_at", "ends_at", mode="before")
    @classmethod
    def _validate_datetime(cls, value: object) -> object:
        return _prepare_datetime(value)

    @field_validator("access_type", mode="before")
    @classmethod
    def _validate_access_type(cls, value: object) -> object:
        return _prepare_access_type(value)

    @model_validator(mode="after")
    def _validate_time_range(self) -> "CreateEventRequest":
        if self.starts_at >= self.ends_at:
            raise ValueError("ends_at должно быть больше starts_at")
        return self


class UpdateEventRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    sport_type_id: UUID | None = None
    access_type: AccessType | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    time_zone: str | None = Field(default=None, max_length=64)
    place_name: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, min_length=1, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    equipment: str | None = Field(default=None, max_length=1000)
    restrictions: str | None = Field(default=None, max_length=1000)
    max_participants: int | None = Field(default=None, ge=1, le=10000)

    @field_validator("sport_type_id", mode="before")
    @classmethod
    def _validate_uuid(cls, value: object) -> object:
        return _prepare_uuid(value)

    @field_validator("starts_at", "ends_at", mode="before")
    @classmethod
    def _validate_datetime(cls, value: object) -> object:
        return _prepare_datetime(value)

    @field_validator("access_type", mode="before")
    @classmethod
    def _validate_access_type(cls, value: object) -> object:
        return _prepare_access_type(value)

    @model_validator(mode="after")
    def _validate_patch(self) -> "UpdateEventRequest":
        for field in _REQUIRED_UPDATE_FIELDS:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"Поле {field} обязательно")
        if (
            self.starts_at is not None
            and self.ends_at is not None
            and self.starts_at >= self.ends_at
        ):
            raise ValueError("ends_at должно быть больше starts_at")
        return self


class PageParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)


class EventListParams(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    q: str | None = Field(default=None, min_length=1, max_length=100)
    sport_type_id: UUID | None = None
    access_type: AccessType | None = None
    author_id: UUID | None = None
    time_from: datetime | None = None
    time_to: datetime | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_km: float | None = Field(default=None, ge=0.1, le=500)
    min_latitude: float | None = Field(default=None, ge=-90, le=90)
    min_longitude: float | None = Field(default=None, ge=-180, le=180)
    max_latitude: float | None = Field(default=None, ge=-90, le=90)
    max_longitude: float | None = Field(default=None, ge=-180, le=180)
    community_id: UUID | None = None
    sort: EventSortField = EventSortField.STARTS_AT
    order: SortOrder = SortOrder.ASC
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)

    @field_validator("time_from", "time_to", mode="before")
    @classmethod
    def _validate_datetime(cls, value: object) -> object:
        return _prepare_datetime(value)

    @model_validator(mode="after")
    def _validate_query(self) -> "EventListParams":
        circle_values = (self.latitude, self.longitude, self.radius_km)
        bbox_values = (
            self.min_latitude,
            self.min_longitude,
            self.max_latitude,
            self.max_longitude,
        )
        has_circle = any(value is not None for value in circle_values)
        has_bbox = any(value is not None for value in bbox_values)
        if has_circle and not all(value is not None for value in circle_values):
            raise ValueError("latitude, longitude и radius_km задаются вместе")
        if has_bbox and not all(value is not None for value in bbox_values):
            raise ValueError("Границы bbox задаются вместе")
        if has_circle and has_bbox:
            raise ValueError("Геофильтр circle и bbox нельзя задавать одновременно")
        if (
            self.min_latitude is not None
            and self.max_latitude is not None
            and self.min_latitude >= self.max_latitude
        ):
            raise ValueError("max_latitude должен быть больше min_latitude")
        if (
            self.min_longitude is not None
            and self.max_longitude is not None
            and self.min_longitude >= self.max_longitude
        ):
            raise ValueError("max_longitude должен быть больше min_longitude")
        if (
            self.time_from is not None
            and self.time_to is not None
            and self.time_from >= self.time_to
        ):
            raise ValueError("time_to должно быть больше time_from")
        return self


class SportTypeResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: UUID
    code: str
    name: str
    sort_order: int


class SportTypePageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[SportTypeResponse]
    next_cursor: str | None
    has_more: bool


class EventResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: UUID
    author_id: UUID
    author_username: str
    name: str
    description: str
    sport_type_id: UUID
    sport_type_code: str
    sport_type_name: str
    access_type: AccessType
    starts_at: datetime
    ends_at: datetime
    time_zone: str | None
    place_name: str | None
    address: str
    latitude: float
    longitude: float
    equipment: str | None
    restrictions: str | None
    max_participants: int | None
    participants_count: int
    distance_km: float | None
    created_at: datetime
    updated_at: datetime
    community_id: UUID | None
    community_name: str | None


class EventPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[EventResponse]
    next_cursor: str | None
    has_more: bool


class ParticipationResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    event_id: UUID
    user_id: UUID
    status: ParticipantStatus
    participants_count: int
    created_at: datetime
    updated_at: datetime


class EventParticipantResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: UUID
    username: str
    status: ParticipantStatus
    created_at: datetime


class EventParticipantPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[EventParticipantResponse]
    next_cursor: str | None
    has_more: bool
