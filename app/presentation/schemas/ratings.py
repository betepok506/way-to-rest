# Схемы рейтингов.

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain.entities import RatingScope


class LeaderboardParams(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=False, str_strip_whitespace=True)

    scope: RatingScope
    country: str | None = Field(default=None, min_length=1, max_length=100)
    region: str | None = Field(default=None, min_length=1, max_length=100)
    republic: str | None = Field(default=None, min_length=1, max_length=100)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    community_id: UUID | None = None
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)


class LeaderboardItemResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: UUID
    username: str
    score: int
    position: int


class LeaderboardPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[LeaderboardItemResponse]
    next_cursor: str | None
    has_more: bool


class MyRatingResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    score: int
    global_position: int | None
    city_position: int | None
    region_position: int | None
    republic_position: int | None
