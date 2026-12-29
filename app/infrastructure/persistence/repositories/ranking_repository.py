# FEAT-015: агрегация рейтинга, таблицы лидеров, истории и достижений.
# Весь SQL — в репозитории (INV-G02/G03).

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Integer,
    Numeric,
    and_,
    case,
    cast,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement

from app.application.dtos import (
    RankingFilters,
    RankingRowDTO,
    RatingCategoryDTO,
    RatingDailyBaseDTO,
    UserWorkoutTotalsDTO,
)
from app.application.pagination import RankingCursor
from app.domain.entities import RatingMetric, WorkoutKind
from app.infrastructure.persistence.models import (
    ParticipantCategoryORM,
    SportRatingFieldORM,
    UserORM,
    UserProfileORM,
    WorkoutORM,
)


def _metric_value(fields: type[SportRatingFieldORM]) -> ColumnElement[Decimal]:
    branches: list[tuple[ColumnElement[bool], ColumnElement[Decimal]]] = []
    for metric, column in (
        (RatingMetric.DURATION_MINUTES, WorkoutORM.duration_minutes),
        (RatingMetric.MOVING_TIME_SECONDS, WorkoutORM.moving_time_seconds),
        (RatingMetric.DISTANCE_KM, WorkoutORM.distance_km),
        (RatingMetric.CALORIES, WorkoutORM.calories),
        (RatingMetric.AVERAGE_HEART_RATE, WorkoutORM.average_heart_rate),
        (RatingMetric.MAX_HEART_RATE, WorkoutORM.max_heart_rate),
        (RatingMetric.ELEVATION_GAIN_M, WorkoutORM.elevation_gain_m),
        (RatingMetric.AVERAGE_SPEED_KMH, WorkoutORM.average_speed_kmh),
        (RatingMetric.MAX_SPEED_KMH, WorkoutORM.max_speed_kmh),
        (RatingMetric.TOTAL_VOLUME_KG, WorkoutORM.total_volume_kg),
    ):
        value = func.coalesce(cast(column, Numeric), literal(Decimal("0")))
        branches.append((fields.metric == metric.value, value))
    return case(*branches, else_=literal(Decimal("0")))


def _normalized_city() -> ColumnElement[str]:
    return func.lower(func.regexp_replace(func.btrim(UserProfileORM.city), r"\s+", " ", "g"))


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _search_tokens(q: str | None) -> list[str]:
    if q is None:
        return []
    tokens = q.lower().split()
    return [f"%{_escape_like(token)}%" for token in tokens]


class SqlRankingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def leaderboard(
        self,
        filters: RankingFilters,
        *,
        after: RankingCursor | None,
        limit: int,
        window_start: datetime,
        window_end: datetime,
    ) -> list[RankingRowDTO]:
        fields = aliased(SportRatingFieldORM)
        points_stmt = (
            select(
                WorkoutORM.user_id.label("user_id"),
                func.sum(_metric_value(fields) * fields.coefficient).label("base_points"),
            )
            .select_from(WorkoutORM)
            .join(fields, fields.sport == WorkoutORM.kind)
            .where(
                WorkoutORM.started_at >= window_start,
                WorkoutORM.started_at < window_end,
            )
            .group_by(WorkoutORM.user_id)
        )
        if filters.kind is not None:
            points_stmt = points_stmt.where(WorkoutORM.kind == filters.kind.value)
        points = points_stmt.subquery("points")

        rating = func.round(
            points.c.base_points
            * func.coalesce(ParticipantCategoryORM.coefficient, literal(Decimal("1"))),
            0,
        ).cast(Integer)
        full_name = func.nullif(
            func.concat_ws(
                " ",
                UserProfileORM.last_name,
                UserProfileORM.first_name,
                UserProfileORM.middle_name,
            ),
            "",
        )
        rated_stmt = (
            select(
                UserORM.id.label("user_id"),
                UserORM.username.label("username"),
                full_name.label("full_name"),
                func.nullif(func.btrim(UserProfileORM.city), "").label("city"),
                ParticipantCategoryORM.code.label("category_code"),
                ParticipantCategoryORM.name.label("category_name"),
                UserProfileORM.last_name.label("last_name"),
                UserProfileORM.first_name.label("first_name"),
                UserProfileORM.middle_name.label("middle_name"),
                rating.label("rating"),
            )
            .select_from(UserORM)
            .join(points, points.c.user_id == UserORM.id)
            .outerjoin(UserProfileORM, UserProfileORM.user_id == UserORM.id)
            .outerjoin(
                ParticipantCategoryORM,
                ParticipantCategoryORM.id == UserProfileORM.category_id,
            )
            .where(UserORM.is_active.is_(True))
        )
        if filters.category is not None:
            rated_stmt = rated_stmt.where(ParticipantCategoryORM.code == filters.category)
        if filters.city is not None:
            rated_stmt = rated_stmt.where(_normalized_city() == filters.city)
        rated = rated_stmt.subquery("rated")
        filtered = (
            select(
                rated.c.user_id,
                rated.c.username,
                rated.c.full_name,
                rated.c.city,
                rated.c.category_code,
                rated.c.category_name,
                rated.c.last_name,
                rated.c.first_name,
                rated.c.middle_name,
                rated.c.rating,
            )
            .where(rated.c.rating > 0)
            .subquery("filtered")
        )
        rank = (
            func.row_number()
            .over(order_by=(filtered.c.rating.desc(), filtered.c.user_id.asc()))
            .label("position")
        )
        ranked = select(
            filtered.c.user_id,
            filtered.c.username,
            filtered.c.full_name,
            filtered.c.city,
            filtered.c.category_code,
            filtered.c.category_name,
            filtered.c.last_name,
            filtered.c.first_name,
            filtered.c.middle_name,
            filtered.c.rating,
            rank,
        ).subquery("ranked")

        stmt = select(
            ranked.c.user_id,
            ranked.c.username,
            ranked.c.full_name,
            ranked.c.city,
            ranked.c.category_code,
            ranked.c.category_name,
            ranked.c.rating,
            ranked.c.position,
        )
        search_conditions: list[ColumnElement[bool]] = []
        for pattern in _search_tokens(filters.q):
            search_conditions.append(
                or_(
                    func.lower(ranked.c.username).like(pattern, escape="\\"),
                    func.coalesce(func.lower(ranked.c.last_name), "").like(
                        pattern,
                        escape="\\",
                    ),
                    func.coalesce(func.lower(ranked.c.first_name), "").like(
                        pattern,
                        escape="\\",
                    ),
                    func.coalesce(func.lower(ranked.c.middle_name), "").like(
                        pattern,
                        escape="\\",
                    ),
                )
            )
        if search_conditions:
            stmt = stmt.where(and_(*search_conditions))
        if after is not None:
            stmt = stmt.where(
                or_(
                    ranked.c.rating < after.rating,
                    and_(
                        ranked.c.rating == after.rating,
                        ranked.c.user_id > after.user_id,
                    ),
                )
            )
        result = await self._session.execute(
            stmt.order_by(ranked.c.rating.desc(), ranked.c.user_id.asc()).limit(limit)
        )
        rows: list[RankingRowDTO] = []
        for row in result.all():
            category = (
                RatingCategoryDTO(code=row.category_code, name=row.category_name)
                if row.category_code is not None and row.category_name is not None
                else None
            )
            rows.append(
                RankingRowDTO(
                    user_id=row.user_id,
                    username=row.username,
                    full_name=row.full_name or None,
                    city=row.city or None,
                    category=category,
                    rating=int(row.rating),
                    position=int(row.position),
                )
            )
        return rows

    async def get_user_position(
        self,
        user_id: UUID,
        kind: WorkoutKind | None,
        *,
        window_start: datetime,
        window_end: datetime,
    ) -> int | None:
        fields = aliased(SportRatingFieldORM)
        points_stmt = (
            select(
                WorkoutORM.user_id.label("user_id"),
                func.sum(_metric_value(fields) * fields.coefficient).label("base_points"),
            )
            .select_from(WorkoutORM)
            .join(fields, fields.sport == WorkoutORM.kind)
            .where(
                WorkoutORM.started_at >= window_start,
                WorkoutORM.started_at < window_end,
            )
            .group_by(WorkoutORM.user_id)
        )
        if kind is not None:
            points_stmt = points_stmt.where(WorkoutORM.kind == kind.value)
        points = points_stmt.subquery("points")
        rating = func.round(
            points.c.base_points
            * func.coalesce(ParticipantCategoryORM.coefficient, literal(Decimal("1"))),
            0,
        ).cast(Integer)
        rated = (
            select(
                UserORM.id.label("user_id"),
                rating.label("rating"),
            )
            .select_from(UserORM)
            .join(points, points.c.user_id == UserORM.id)
            .outerjoin(UserProfileORM, UserProfileORM.user_id == UserORM.id)
            .outerjoin(
                ParticipantCategoryORM,
                ParticipantCategoryORM.id == UserProfileORM.category_id,
            )
            .where(UserORM.is_active.is_(True))
            .subquery("rated")
        )
        filtered = (
            select(rated.c.user_id, rated.c.rating).where(rated.c.rating > 0).subquery("filtered")
        )
        rank = (
            func.row_number()
            .over(order_by=(filtered.c.rating.desc(), filtered.c.user_id.asc()))
            .label("position")
        )
        ranked = select(filtered.c.user_id, rank).subquery("ranked")
        result = await self._session.execute(
            select(ranked.c.position).where(ranked.c.user_id == user_id)
        )
        value = result.scalar_one_or_none()
        return int(value) if value is not None else None

    async def get_user_daily_base_points(
        self,
        user_id: UUID,
        kind: WorkoutKind | None,
        *,
        start_date: date,
        end_date: date,
    ) -> list[RatingDailyBaseDTO]:
        start = datetime.combine(start_date, time.min, tzinfo=UTC)
        end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC)
        fields = aliased(SportRatingFieldORM)
        day = func.date(func.timezone("UTC", WorkoutORM.started_at)).label("day")
        stmt = (
            select(
                day,
                func.sum(_metric_value(fields) * fields.coefficient).label("base_points"),
            )
            .select_from(WorkoutORM)
            .join(fields, fields.sport == WorkoutORM.kind)
            .where(
                WorkoutORM.user_id == user_id,
                WorkoutORM.started_at >= start,
                WorkoutORM.started_at < end,
            )
            .group_by(day)
            .order_by(day)
        )
        if kind is not None:
            stmt = stmt.where(WorkoutORM.kind == kind.value)
        result = await self._session.execute(stmt)
        return [
            RatingDailyBaseDTO(date=row.day, base_points=row.base_points) for row in result.all()
        ]

    async def get_user_totals(self, user_id: UUID) -> UserWorkoutTotalsDTO:
        result = await self._session.execute(
            select(
                func.count(WorkoutORM.id).label("workouts"),
                func.coalesce(func.sum(WorkoutORM.distance_km), 0).label("distance"),
                func.coalesce(func.sum(WorkoutORM.duration_minutes), 0).label("duration"),
                func.coalesce(func.sum(WorkoutORM.calories), 0).label("calories"),
            ).where(WorkoutORM.user_id == user_id)
        )
        row = result.one()
        return UserWorkoutTotalsDTO(
            workouts_count=int(row.workouts),
            distance_km=float(row.distance),
            duration_minutes=int(row.duration),
            calories=int(row.calories),
        )

    async def list_cities(self) -> list[str]:
        city = func.btrim(UserProfileORM.city)
        result = await self._session.execute(
            select(city)
            .select_from(UserProfileORM)
            .join(UserORM, UserORM.id == UserProfileORM.user_id)
            .where(
                UserORM.is_active.is_(True),
                UserProfileORM.city.is_not(None),
                func.length(city) > 0,
            )
            .distinct()
            .order_by(city)
        )
        return [str(value) for value in result.scalars().all()]
