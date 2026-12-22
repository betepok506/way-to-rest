# Рейтинги: агрегация тренировок по пользователям и scope.

from uuid import UUID

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql.elements import ColumnElement

from app.application.dtos import RatingDTO, RatingFilters
from app.application.pagination import RatingCursor
from app.domain.entities import RatingScope
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.models import (
    CommunityMemberORM,
    UserORM,
    UserProfileORM,
    WorkoutORM,
)

logger = get_logger(__name__)


def _normalized(column: InstrumentedAttribute[str | None]) -> ColumnElement[str]:
    return func.lower(func.regexp_replace(func.btrim(column), r"\s+", " ", "g"))


class SqlRatingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _base_query(
        self,
        filters: RatingFilters,
    ) -> Select[UUID, str, int]:
        score = func.sum(WorkoutORM.duration_minutes).label("score")
        stmt = (
            select(WorkoutORM.user_id, UserORM.username, score)
            .join(UserORM, UserORM.id == WorkoutORM.user_id)
            .where(UserORM.is_active.is_(True))
        )
        if filters.scope in {RatingScope.CITY, RatingScope.REGION, RatingScope.REPUBLIC}:
            stmt = stmt.join(UserProfileORM, UserProfileORM.user_id == WorkoutORM.user_id)
            if filters.country is not None:
                stmt = stmt.where(_normalized(UserProfileORM.country) == filters.country)
            if filters.region is not None:
                stmt = stmt.where(_normalized(UserProfileORM.region) == filters.region)
            if filters.republic is not None:
                stmt = stmt.where(_normalized(UserProfileORM.republic) == filters.republic)
            if filters.city is not None:
                stmt = stmt.where(_normalized(UserProfileORM.city) == filters.city)
        elif filters.scope == RatingScope.COMMUNITY:
            stmt = stmt.join(
                CommunityMemberORM,
                CommunityMemberORM.user_id == WorkoutORM.user_id,
            ).where(CommunityMemberORM.community_id == filters.community_id)
        return stmt.group_by(WorkoutORM.user_id, UserORM.username).having(
            func.sum(WorkoutORM.duration_minutes) > 0
        )

    async def leaderboard(
        self,
        filters: RatingFilters,
        *,
        after: RatingCursor | None,
        limit: int,
    ) -> list[RatingDTO]:
        logger.info(
            "rating_repository.leaderboard.entering",
            scope=filters.scope.value,
            limit=limit,
        )
        base = self._base_query(filters).subquery()
        rank = (
            func.row_number()
            .over(order_by=(base.c.score.desc(), base.c.user_id.asc()))
            .label("position")
        )
        ranked = select(
            base.c.user_id,
            base.c.username,
            base.c.score,
            rank,
        ).subquery()
        stmt = select(
            ranked.c.user_id,
            ranked.c.username,
            ranked.c.score,
            ranked.c.position,
        )
        if after is not None:
            stmt = stmt.where(
                or_(
                    ranked.c.score < after.score,
                    and_(
                        ranked.c.score == after.score,
                        ranked.c.user_id > after.user_id,
                    ),
                )
            )
        result = await self._session.execute(
            stmt.order_by(ranked.c.score.desc(), ranked.c.user_id.asc()).limit(limit)
        )
        rows = [
            RatingDTO(
                user_id=row[0],
                username=row[1],
                score=row[2],
                position=row[3],
            )
            for row in result.all()
        ]
        logger.info(
            "rating_repository.leaderboard.completed",
            scope=filters.scope.value,
            result_count=len(rows),
        )
        return rows

    async def get_score(self, user_id: UUID) -> int:
        logger.info("rating_repository.get_score.entering")
        result = await self._session.execute(
            select(func.coalesce(func.sum(WorkoutORM.duration_minutes), 0)).where(
                WorkoutORM.user_id == user_id
            )
        )
        score = int(result.scalar_one())
        logger.info("rating_repository.get_score.completed")
        return score

    async def get_position(
        self,
        user_id: UUID,
        filters: RatingFilters,
    ) -> int | None:
        logger.info(
            "rating_repository.get_position.entering",
            scope=filters.scope.value,
        )
        base = self._base_query(filters).subquery()
        rank = (
            func.row_number()
            .over(order_by=(base.c.score.desc(), base.c.user_id.asc()))
            .label("position")
        )
        ranked = select(base.c.user_id, rank).subquery()
        result = await self._session.execute(
            select(ranked.c.position).where(ranked.c.user_id == user_id)
        )
        value = result.scalar_one_or_none()
        position = int(value) if value is not None else None
        logger.info(
            "rating_repository.get_position.completed",
            scope=filters.scope.value,
            found=position is not None,
        )
        return position
