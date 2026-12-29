# FEAT-015: конфигурация рейтинга — коэффициенты видов, категории, титулы,
# достижения. Весь SQL — в репозитории (INV-G02/G03).

from decimal import Decimal
from uuid import UUID

from sqlalchemy import CursorResult, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.domain.entities import (
    Achievement,
    AchievementMetric,
    ParticipantCategory,
    RatingMetric,
    RatingSport,
    RatingTitle,
    SportRatingField,
    WorkoutKind,
)
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import (
    AchievementORM,
    ParticipantCategoryORM,
    RatingTitleORM,
    SportRatingFieldORM,
    UserProfileORM,
)

logger = get_logger(__name__)


def _category_to_domain(orm: ParticipantCategoryORM) -> ParticipantCategory:
    return ParticipantCategory(
        id=orm.id,
        code=orm.code,
        name=orm.name,
        coefficient=orm.coefficient,
        sort_order=orm.sort_order,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _sport_field_to_domain(orm: SportRatingFieldORM) -> SportRatingField:
    return SportRatingField(
        id=orm.id,
        sport=WorkoutKind(orm.sport),
        metric=RatingMetric(orm.metric),
        coefficient=orm.coefficient,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _title_to_domain(orm: RatingTitleORM) -> RatingTitle:
    return RatingTitle(
        id=orm.id,
        sport=RatingSport(orm.sport),
        title=orm.title,
        color=orm.color,
        min_points=orm.min_points,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _achievement_to_domain(orm: AchievementORM) -> Achievement:
    return Achievement(
        id=orm.id,
        code=orm.code,
        title=orm.title,
        description=orm.description,
        color=orm.color,
        metric=AchievementMetric(orm.metric),
        threshold=orm.threshold,
        sort_order=orm.sort_order,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _conflict(code: str, message: str) -> DomainError:
    return DomainError(code, message, 409)


class SqlRatingConfigRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # --- Поля коэффициентов видов ---

    async def list_sport_fields(self, sport: WorkoutKind) -> list[SportRatingField]:
        result = await self._session.execute(
            select(SportRatingFieldORM)
            .where(SportRatingFieldORM.sport == sport.value)
            .order_by(SportRatingFieldORM.created_at, SportRatingFieldORM.id)
        )
        return [_sport_field_to_domain(orm) for orm in result.scalars().all()]

    async def get_sport_field(self, field_id: UUID) -> SportRatingField | None:
        result = await self._session.execute(
            select(SportRatingFieldORM).where(SportRatingFieldORM.id == field_id)
        )
        orm = result.scalar_one_or_none()
        return _sport_field_to_domain(orm) if orm is not None else None

    async def get_sport_field_by_metric(
        self,
        sport: WorkoutKind,
        metric: RatingMetric,
    ) -> SportRatingField | None:
        result = await self._session.execute(
            select(SportRatingFieldORM).where(
                SportRatingFieldORM.sport == sport.value,
                SportRatingFieldORM.metric == metric.value,
            )
        )
        orm = result.scalar_one_or_none()
        return _sport_field_to_domain(orm) if orm is not None else None

    async def add_sport_field(self, field: SportRatingField) -> None:
        try:
            async with write_transaction(self._session):
                self._session.add(
                    SportRatingFieldORM(
                        id=field.id,
                        sport=field.sport.value,
                        metric=field.metric.value,
                        coefficient=field.coefficient,
                        created_at=field.created_at,
                        updated_at=field.updated_at,
                    )
                )
        except IntegrityError as exc:
            raise _conflict("RATING_FIELD_EXISTS", "Поле вида уже существует") from exc

    async def update_sport_field(
        self,
        field_id: UUID,
        coefficient: Decimal,
    ) -> SportRatingField | None:
        result = await self._session.execute(
            select(SportRatingFieldORM).where(SportRatingFieldORM.id == field_id)
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            return None
        async with write_transaction(self._session):
            orm.coefficient = coefficient
            orm.updated_at = now_utc()
        return _sport_field_to_domain(orm)

    async def delete_sport_field(self, field_id: UUID) -> bool:
        async with write_transaction(self._session) as session:
            result = await session.execute(
                delete(SportRatingFieldORM).where(SportRatingFieldORM.id == field_id)
            )
        return isinstance(result, CursorResult) and result.rowcount > 0

    # --- Категории участников ---

    async def list_categories(self) -> list[ParticipantCategory]:
        result = await self._session.execute(
            select(ParticipantCategoryORM).order_by(
                ParticipantCategoryORM.sort_order,
                ParticipantCategoryORM.id,
            )
        )
        return [_category_to_domain(orm) for orm in result.scalars().all()]

    async def get_category(self, category_id: UUID) -> ParticipantCategory | None:
        result = await self._session.execute(
            select(ParticipantCategoryORM).where(ParticipantCategoryORM.id == category_id)
        )
        orm = result.scalar_one_or_none()
        return _category_to_domain(orm) if orm is not None else None

    async def get_category_by_code(self, code: str) -> ParticipantCategory | None:
        result = await self._session.execute(
            select(ParticipantCategoryORM).where(ParticipantCategoryORM.code == code)
        )
        orm = result.scalar_one_or_none()
        return _category_to_domain(orm) if orm is not None else None

    async def get_category_by_name(self, name: str) -> ParticipantCategory | None:
        result = await self._session.execute(
            select(ParticipantCategoryORM).where(ParticipantCategoryORM.name == name)
        )
        orm = result.scalar_one_or_none()
        return _category_to_domain(orm) if orm is not None else None

    async def add_category(self, category: ParticipantCategory) -> None:
        try:
            async with write_transaction(self._session):
                self._session.add(
                    ParticipantCategoryORM(
                        id=category.id,
                        code=category.code,
                        name=category.name,
                        coefficient=category.coefficient,
                        sort_order=category.sort_order,
                        created_at=category.created_at,
                        updated_at=category.updated_at,
                    )
                )
        except IntegrityError as exc:
            raise _conflict(
                "PARTICIPANT_CATEGORY_EXISTS",
                "Категория с таким кодом или названием уже существует",
            ) from exc

    async def update_category(
        self,
        category_id: UUID,
        *,
        name: str | None,
        coefficient: Decimal | None,
    ) -> ParticipantCategory | None:
        result = await self._session.execute(
            select(ParticipantCategoryORM).where(ParticipantCategoryORM.id == category_id)
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            return None
        try:
            async with write_transaction(self._session):
                if name is not None:
                    orm.name = name
                if coefficient is not None:
                    orm.coefficient = coefficient
                orm.updated_at = now_utc()
        except IntegrityError as exc:
            raise _conflict(
                "PARTICIPANT_CATEGORY_EXISTS",
                "Категория с таким названием уже существует",
            ) from exc
        return _category_to_domain(orm)

    async def delete_category(self, category_id: UUID) -> bool:
        async with write_transaction(self._session) as session:
            result = await session.execute(
                delete(ParticipantCategoryORM).where(ParticipantCategoryORM.id == category_id)
            )
        return isinstance(result, CursorResult) and result.rowcount > 0

    async def count_profiles_with_category(self, category_id: UUID) -> int:
        result = await self._session.execute(
            select(func.count())
            .select_from(UserProfileORM)
            .where(UserProfileORM.category_id == category_id)
        )
        return int(result.scalar_one())

    # --- Титулы ---

    async def list_titles(self, sport: RatingSport) -> list[RatingTitle]:
        result = await self._session.execute(
            select(RatingTitleORM)
            .where(RatingTitleORM.sport == sport.value)
            .order_by(RatingTitleORM.min_points)
        )
        return [_title_to_domain(orm) for orm in result.scalars().all()]

    async def get_title(self, title_id: UUID) -> RatingTitle | None:
        result = await self._session.execute(
            select(RatingTitleORM).where(RatingTitleORM.id == title_id)
        )
        orm = result.scalar_one_or_none()
        return _title_to_domain(orm) if orm is not None else None

    async def get_title_by_min_points(
        self,
        sport: RatingSport,
        min_points: int,
    ) -> RatingTitle | None:
        result = await self._session.execute(
            select(RatingTitleORM).where(
                RatingTitleORM.sport == sport.value,
                RatingTitleORM.min_points == min_points,
            )
        )
        orm = result.scalar_one_or_none()
        return _title_to_domain(orm) if orm is not None else None

    async def get_title_by_name(
        self,
        sport: RatingSport,
        title: str,
    ) -> RatingTitle | None:
        result = await self._session.execute(
            select(RatingTitleORM).where(
                RatingTitleORM.sport == sport.value,
                RatingTitleORM.title == title,
            )
        )
        orm = result.scalar_one_or_none()
        return _title_to_domain(orm) if orm is not None else None

    async def add_title(self, title: RatingTitle) -> None:
        try:
            async with write_transaction(self._session):
                self._session.add(
                    RatingTitleORM(
                        id=title.id,
                        sport=title.sport.value,
                        title=title.title,
                        color=title.color,
                        min_points=title.min_points,
                        created_at=title.created_at,
                        updated_at=title.updated_at,
                    )
                )
        except IntegrityError as exc:
            raise _conflict("RATING_TITLE_EXISTS", "Титул уже существует") from exc

    async def update_title(
        self,
        title_id: UUID,
        *,
        title: str | None,
        color: str | None,
        min_points: int | None,
    ) -> RatingTitle | None:
        result = await self._session.execute(
            select(RatingTitleORM).where(RatingTitleORM.id == title_id)
        )
        orm = result.scalar_one_or_none()
        if orm is None:
            return None
        try:
            async with write_transaction(self._session):
                if title is not None:
                    orm.title = title
                if color is not None:
                    orm.color = color
                if min_points is not None:
                    orm.min_points = min_points
                orm.updated_at = now_utc()
        except IntegrityError as exc:
            raise _conflict("RATING_TITLE_EXISTS", "Титул уже существует") from exc
        return _title_to_domain(orm)

    async def delete_title(self, title_id: UUID) -> bool:
        async with write_transaction(self._session) as session:
            result = await session.execute(
                delete(RatingTitleORM).where(RatingTitleORM.id == title_id)
            )
        return isinstance(result, CursorResult) and result.rowcount > 0

    async def list_achievements(self) -> list[Achievement]:
        result = await self._session.execute(
            select(AchievementORM).order_by(
                AchievementORM.sort_order,
                AchievementORM.id,
            )
        )
        return [_achievement_to_domain(orm) for orm in result.scalars().all()]
