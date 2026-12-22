# Use cases рейтингов пользователей.

from uuid import UUID

from app.application.dtos import (
    MyRatingDTO,
    RatingFilters,
    RatingPageDTO,
)
from app.application.observability import Logger, Tracer
from app.application.pagination import (
    RatingCursor,
    decode_rating_cursor,
    encode_rating_cursor,
)
from app.application.ports import (
    CommunityRepository,
    RatingRepository,
    UserRepository,
)
from app.application.use_cases.common import validate_limit, validation_error
from app.core.exceptions import DomainError
from app.domain.entities import RatingScope


def _normalize(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.strip().lower().split())
    return normalized or None


def _normalize_filters(filters: RatingFilters) -> RatingFilters:
    country = _normalize(filters.country)
    region = _normalize(filters.region)
    republic = _normalize(filters.republic)
    city = _normalize(filters.city)
    if filters.scope == RatingScope.GLOBAL:
        if any(value is not None for value in (country, region, republic, city)):
            raise validation_error("scope", "Для global geография не задаётся", location="query")
        if filters.community_id is not None:
            raise validation_error(
                "community_id", "Для global сообщество не задаётся", location="query"
            )
    elif filters.scope == RatingScope.CITY:
        if country is None or city is None:
            raise validation_error("city", "Для city нужны country и city", location="query")
        if filters.community_id is not None:
            raise validation_error(
                "community_id", "Для city сообщество не задаётся", location="query"
            )
    elif filters.scope == RatingScope.REGION:
        if country is None or region is None:
            raise validation_error("region", "Для region нужны country и region", location="query")
        if city is not None or republic is not None or filters.community_id is not None:
            raise validation_error("scope", "Лишние параметры для region", location="query")
    elif filters.scope == RatingScope.REPUBLIC:
        if country is None or republic is None:
            raise validation_error(
                "republic",
                "Для republic нужны country и republic",
                location="query",
            )
        if city is not None or region is not None or filters.community_id is not None:
            raise validation_error("scope", "Лишние параметры для republic", location="query")
    elif filters.scope == RatingScope.COMMUNITY:
        if filters.community_id is None:
            raise validation_error(
                "community_id",
                "Для community нужен community_id",
                location="query",
            )
        if any(value is not None for value in (country, region, republic, city)):
            raise validation_error(
                "community_id",
                "Для community география не задаётся",
                location="query",
            )
    return RatingFilters(
        scope=filters.scope,
        country=country,
        region=region,
        republic=republic,
        city=city,
        community_id=filters.community_id,
    )


def _cursor_matches(cursor: RatingCursor, filters: RatingFilters) -> bool:
    return (
        cursor.scope == filters.scope
        and cursor.country == filters.country
        and cursor.region == filters.region
        and cursor.republic == filters.republic
        and cursor.city == filters.city
        and cursor.community_id == filters.community_id
    )


class ListLeaderboardUseCase:
    def __init__(
        self,
        ratings: RatingRepository,
        communities: CommunityRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._ratings = ratings
        self._communities = communities
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        filters: RatingFilters,
        *,
        cursor: str | None,
        limit: int,
    ) -> RatingPageDTO:
        self._logger.info(
            "list_leaderboard.entering",
            scope=filters.scope.value,
            limit=limit,
        )
        with self._tracer.start_as_current_span("use_case.list_leaderboard"):
            validate_limit(limit)
            normalized = _normalize_filters(filters)
            if normalized.scope == RatingScope.COMMUNITY and (
                normalized.community_id is None
                or await self._communities.get_by_id(normalized.community_id) is None
            ):
                raise DomainError("COMMUNITY_NOT_FOUND", "Сообщество не найдено", 404)
            after = decode_rating_cursor(cursor) if cursor is not None else None
            if after is not None and not _cursor_matches(after, normalized):
                raise DomainError("INVALID_CURSOR", "Неверный курсор", 400)
            rows = await self._ratings.leaderboard(
                normalized,
                after=after,
                limit=limit + 1,
            )
            has_more = len(rows) > limit
            items = rows[:limit]
            next_cursor = (
                encode_rating_cursor(
                    scope=normalized.scope,
                    country=normalized.country,
                    region=normalized.region,
                    republic=normalized.republic,
                    city=normalized.city,
                    community_id=normalized.community_id,
                    score=items[-1].score,
                    user_id=items[-1].user_id,
                )
                if has_more and items
                else None
            )
            result = RatingPageDTO(
                items=items,
                next_cursor=next_cursor,
                has_more=has_more,
            )
        self._logger.info(
            "list_leaderboard.completed",
            scope=normalized.scope.value,
            result_count=len(result.items),
            has_more=result.has_more,
        )
        return result


class GetMyRatingUseCase:
    def __init__(
        self,
        ratings: RatingRepository,
        users: UserRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._ratings = ratings
        self._users = users
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID) -> MyRatingDTO:
        self._logger.info("get_my_rating.entering")
        with self._tracer.start_as_current_span("use_case.get_my_rating"):
            score = await self._ratings.get_score(user_id)
            profile = await self._users.get_profile(user_id)
            if score > 0:
                global_position = await self._ratings.get_position(
                    user_id,
                    RatingFilters(scope=RatingScope.GLOBAL),
                )
            else:
                global_position = None
            city_position = None
            region_position = None
            republic_position = None
            if score > 0 and profile is not None:
                country = _normalize(profile.country)
                region = _normalize(profile.region)
                republic = _normalize(profile.republic)
                city = _normalize(profile.city)
                if country is not None and city is not None:
                    city_position = await self._ratings.get_position(
                        user_id,
                        RatingFilters(
                            scope=RatingScope.CITY,
                            country=country,
                            region=region,
                            republic=republic,
                            city=city,
                        ),
                    )
                if country is not None and region is not None:
                    region_position = await self._ratings.get_position(
                        user_id,
                        RatingFilters(
                            scope=RatingScope.REGION,
                            country=country,
                            region=region,
                        ),
                    )
                if country is not None and republic is not None:
                    republic_position = await self._ratings.get_position(
                        user_id,
                        RatingFilters(
                            scope=RatingScope.REPUBLIC,
                            country=country,
                            republic=republic,
                        ),
                    )
            result = MyRatingDTO(
                score=score,
                global_position=global_position,
                city_position=city_position,
                region_position=region_position,
                republic_position=republic_position,
            )
        self._logger.info("get_my_rating.completed")
        return result
