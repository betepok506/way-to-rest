# FEAT-015: рейтинг участников, таблица лидеров, история и достижения.

from dataclasses import replace
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from app.application.dtos import (
    AchievementProgressDTO,
    RankingFilters,
    RankingHistoryPointDTO,
    RankingLeaderboardPageDTO,
    RankingMetaDTO,
    RankingRowDTO,
    RatingCategoryDTO,
    RatingTitleRefDTO,
    UserRankingDTO,
    UserWorkoutTotalsDTO,
)
from app.application.fingerprint import filters_fingerprint
from app.application.observability import Logger, Tracer
from app.application.pagination import decode_ranking_cursor, encode_ranking_cursor
from app.application.ports import (
    RankingRepository,
    RatingConfigRepository,
    UserRepository,
)
from app.application.use_cases.common import validate_limit
from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.core.validation import sanitize_string
from app.domain.entities import (
    AchievementMetric,
    RatingSport,
    RatingTitle,
    WorkoutKind,
)
from app.domain.rating import daily_rating_series, resolve_title, round_rating


def _normalize_text(value: str | None, max_length: int) -> str | None:
    if value is None:
        return None
    normalized = " ".join(sanitize_string(value, max_length).lower().split())
    return normalized or None


def _normalize_filters(filters: RankingFilters) -> RankingFilters:
    category = None
    if filters.category is not None:
        category = sanitize_string(filters.category, 32).upper() or None
    return RankingFilters(
        kind=filters.kind,
        category=category,
        city=_normalize_text(filters.city, 100),
        q=_normalize_text(filters.q, 100),
    )


def _fingerprint(filters: RankingFilters) -> str:
    return filters_fingerprint(
        {
            "kind": filters.kind.value if filters.kind is not None else None,
            "category": filters.category,
            "city": filters.city,
            "q": filters.q,
        }
    )


def _window_bounds(
    today: datetime,
    window_days: int,
) -> tuple[datetime, datetime]:
    start_date = today.date() - timedelta(days=window_days - 1)
    start = datetime.combine(start_date, time.min, tzinfo=UTC)
    return start, start + timedelta(days=window_days)


def _title_ref(title: RatingTitle | None) -> RatingTitleRefDTO | None:
    if title is None:
        return None
    return RatingTitleRefDTO(name=title.title, color=title.color)


def _achievement_progress(
    metric: AchievementMetric,
    totals: UserWorkoutTotalsDTO,
) -> float:
    match metric:
        case AchievementMetric.TOTAL_WORKOUTS:
            return float(totals.workouts_count)
        case AchievementMetric.TOTAL_DISTANCE_KM:
            return float(totals.distance_km)
        case AchievementMetric.TOTAL_DURATION_MINUTES:
            return float(totals.duration_minutes)
        case AchievementMetric.TOTAL_CALORIES:
            return float(totals.calories)


class ListRankingLeaderboardUseCase:
    def __init__(
        self,
        rankings: RankingRepository,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
        *,
        window_days: int,
    ) -> None:
        self._rankings = rankings
        self._config = config
        self._logger = logger
        self._tracer = tracer
        self._window_days = window_days

    async def execute(
        self,
        filters: RankingFilters,
        *,
        cursor: str | None,
        limit: int,
    ) -> RankingLeaderboardPageDTO:
        self._logger.info(
            "list_ranking_leaderboard.entering",
            kind=filters.kind.value if filters.kind is not None else "ALL",
            limit=limit,
        )
        with self._tracer.start_as_current_span("use_case.list_ranking_leaderboard"):
            validate_limit(limit)
            normalized = _normalize_filters(filters)
            window_start, window_end = _window_bounds(now_utc(), self._window_days)
            fingerprint = _fingerprint(normalized)
            after = decode_ranking_cursor(cursor) if cursor is not None else None
            if after is not None and after.filters_hash != fingerprint:
                raise DomainError("INVALID_CURSOR", "Неверный курсор", 400)
            rows = await self._rankings.leaderboard(
                normalized,
                after=after,
                limit=limit + 1,
                window_start=window_start,
                window_end=window_end,
            )
            has_more = len(rows) > limit
            page_rows = rows[:limit]
            sport = (
                RatingSport(normalized.kind.value)
                if normalized.kind is not None
                else RatingSport.ALL
            )
            titles = await self._config.list_titles(sport)
            items: list[RankingRowDTO] = [
                replace(
                    row,
                    title=_title_ref(resolve_title(titles, sport, row.rating)),
                )
                for row in page_rows
            ]
            next_cursor = None
            if has_more and items:
                last = items[-1]
                next_cursor = encode_ranking_cursor(
                    last.rating,
                    last.user_id,
                    fingerprint,
                )
            result = RankingLeaderboardPageDTO(
                items=items,
                next_cursor=next_cursor,
                has_more=has_more,
                window_days=self._window_days,
            )
        self._logger.info(
            "list_ranking_leaderboard.completed",
            kind=normalized.kind.value if normalized.kind is not None else "ALL",
            result_count=len(result.items),
            has_more=result.has_more,
        )
        return result


class GetRankingProfileUseCase:
    def __init__(
        self,
        users: UserRepository,
        rankings: RankingRepository,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
        *,
        window_days: int,
        history_days: int,
    ) -> None:
        self._users = users
        self._rankings = rankings
        self._config = config
        self._logger = logger
        self._tracer = tracer
        self._window_days = window_days
        self._history_days = history_days

    async def execute(
        self,
        username: str,
        kind: WorkoutKind | None,
    ) -> UserRankingDTO:
        self._logger.info(
            "get_ranking_profile.entering",
            kind=kind.value if kind is not None else "ALL",
        )
        with self._tracer.start_as_current_span("use_case.get_ranking_profile"):
            result = await self._execute(username, kind)
        self._logger.info(
            "get_ranking_profile.completed",
            kind=result.kind.value,
            history_points=len(result.history),
        )
        return result

    async def _execute(
        self,
        username: str,
        kind: WorkoutKind | None,
    ) -> UserRankingDTO:
        user = await self._users.get_by_username(username)
        if user is None or not user.is_active:
            raise DomainError("USER_NOT_FOUND", "Пользователь не найден", 404)
        profile = await self._users.get_profile(user.id)
        category = (
            await self._config.get_category(profile.category_id)
            if profile is not None and profile.category_id is not None
            else None
        )
        category_coefficient = category.coefficient if category is not None else Decimal("1")
        sport = RatingSport(kind.value) if kind is not None else RatingSport.ALL
        today = now_utc().date()
        history_start = today - timedelta(days=self._history_days - 1)
        fetch_start = history_start - timedelta(days=self._window_days - 1)
        daily = await self._rankings.get_user_daily_base_points(
            user.id,
            kind,
            start_date=fetch_start,
            end_date=today,
        )
        daily_base = {point.date: point.base_points for point in daily}
        series = daily_rating_series(
            daily_base,
            start_date=history_start,
            end_date=today,
            window_days=self._window_days,
            category_coefficient=category_coefficient,
        )
        history = [
            RankingHistoryPointDTO(date=point_date, rating=rating) for point_date, rating in series
        ]
        current_rating = (
            history[-1].rating if history else round_rating(Decimal("0"), category_coefficient)
        )
        window_start, window_end = _window_bounds(now_utc(), self._window_days)
        position = None
        if current_rating > 0:
            position = await self._rankings.get_user_position(
                user.id,
                kind,
                window_start=window_start,
                window_end=window_end,
            )
        titles = await self._config.list_titles(sport)
        title = _title_ref(resolve_title(titles, sport, current_rating))
        achievements = await self._achievement_progress(user.id)
        return UserRankingDTO(
            username=user.username,
            kind=sport,
            rating=current_rating,
            position=position,
            title=title,
            window_days=self._window_days,
            history_days=self._history_days,
            history=history,
            achievements=achievements,
        )

    async def _achievement_progress(
        self,
        user_id: UUID,
    ) -> list[AchievementProgressDTO]:
        definitions = await self._config.list_achievements()
        totals = await self._rankings.get_user_totals(user_id)
        result: list[AchievementProgressDTO] = []
        for achievement in definitions:
            progress = _achievement_progress(achievement.metric, totals)
            result.append(
                AchievementProgressDTO(
                    achievement=achievement,
                    unlocked=progress >= float(achievement.threshold),
                    progress=progress,
                )
            )
        return result


class GetRankingMetaUseCase:
    def __init__(
        self,
        rankings: RankingRepository,
        config: RatingConfigRepository,
        logger: Logger,
        tracer: Tracer,
        *,
        window_days: int,
        history_days: int,
    ) -> None:
        self._rankings = rankings
        self._config = config
        self._logger = logger
        self._tracer = tracer
        self._window_days = window_days
        self._history_days = history_days

    async def execute(self) -> RankingMetaDTO:
        self._logger.info("get_ranking_meta.entering")
        with self._tracer.start_as_current_span("use_case.get_ranking_meta"):
            categories = await self._config.list_categories()
            cities = await self._rankings.list_cities()
            result = RankingMetaDTO(
                categories=[
                    RatingCategoryDTO(code=category.code, name=category.name)
                    for category in categories
                ],
                cities=cities,
                window_days=self._window_days,
                history_days=self._history_days,
            )
        self._logger.info(
            "get_ranking_meta.completed",
            categories_count=len(result.categories),
            cities_count=len(result.cities),
        )
        return result
