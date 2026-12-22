# Схемы рейтингов.

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.entities import RatingScope


class LeaderboardParams(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    scope: RatingScope
    country: str | None = Field(default=None, min_length=1, max_length=100)
    region: str | None = Field(default=None, min_length=1, max_length=100)
    republic: str | None = Field(default=None, min_length=1, max_length=100)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    community_id: UUID | None = None
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)

    @model_validator(mode="after")
    def _validate_location(self) -> "LeaderboardParams":
        if self.scope == RatingScope.GLOBAL:
            if any(
                value is not None
                for value in (
                    self.country,
                    self.region,
                    self.republic,
                    self.city,
                    self.community_id,
                )
            ):
                raise ValueError("Для global дополнительные параметры не задаются")
        elif self.scope == RatingScope.CITY:
            if self.country is None or self.city is None:
                raise ValueError("Для city нужны country и city")
            if self.community_id is not None:
                raise ValueError("Для city сообщество не задаётся")
        elif self.scope == RatingScope.REGION:
            if self.country is None or self.region is None:
                raise ValueError("Для region нужны country и region")
            if self.city is not None or self.republic is not None or self.community_id is not None:
                raise ValueError("Лишние параметры для region")
        elif self.scope == RatingScope.REPUBLIC:
            if self.country is None or self.republic is None:
                raise ValueError("Для republic нужны country и republic")
            if self.city is not None or self.region is not None or self.community_id is not None:
                raise ValueError("Лишние параметры для republic")
        elif self.scope == RatingScope.COMMUNITY:
            if self.community_id is None:
                raise ValueError("Для community нужен community_id")
            if any(
                value is not None for value in (self.country, self.region, self.republic, self.city)
            ):
                raise ValueError("Для community география не задаётся")
        return self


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
