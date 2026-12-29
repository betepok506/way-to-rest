# FEAT-015: схемы публичных рейтингов.

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain.entities import RatingSport, WorkoutKind


class RankingLeaderboardParams(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=False,
        str_strip_whitespace=True,
    )

    kind: WorkoutKind | None = None
    category: str | None = Field(default=None, min_length=2, max_length=32)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    q: str | None = Field(default=None, min_length=1, max_length=100)
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)


class RankingTitleResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    name: str
    color: str


class RankingCategoryResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    code: str
    name: str


class RankingRowResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    user_id: UUID
    username: str
    full_name: str | None
    city: str | None
    category: RankingCategoryResponse | None
    rating: int
    position: int
    title: RankingTitleResponse | None


class RankingLeaderboardPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[RankingRowResponse]
    next_cursor: str | None
    has_more: bool
    window_days: int


class RankingMetaResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    categories: list[RankingCategoryResponse]
    cities: list[str]
    window_days: int
    history_days: int


class RankingHistoryPointResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    date: date
    rating: int


class RankingAchievementResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    code: str
    title: str
    description: str
    color: str
    unlocked: bool
    progress: float
    target: float


class UserRankingResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    username: str
    kind: RatingSport
    rating: int
    position: int | None
    title: RankingTitleResponse | None
    window_days: int
    history_days: int
    history: list[RankingHistoryPointResponse]
    achievements: list[RankingAchievementResponse]
