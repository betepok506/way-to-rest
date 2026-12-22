# Тренировки пользователей: SQL и маппинг.

from uuid import UUID

from sqlalchemy import CursorResult, and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.dtos import WorkoutDTO, WorkoutFilters
from app.application.pagination import WorkoutCursor
from app.domain.entities import Workout, WorkoutKind
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import WorkoutORM

logger = get_logger(__name__)


def _to_domain(orm: WorkoutORM) -> Workout:
    return Workout(
        id=orm.id,
        user_id=orm.user_id,
        kind=WorkoutKind(orm.kind),
        started_at=orm.started_at,
        duration_minutes=orm.duration_minutes,
        calories=orm.calories,
        distance_km=orm.distance_km,
        total_volume_kg=orm.total_volume_kg,
        details=orm.details,
        notes=orm.notes,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


def _to_dto(orm: WorkoutORM) -> WorkoutDTO:
    return WorkoutDTO(
        id=orm.id,
        user_id=orm.user_id,
        kind=WorkoutKind(orm.kind),
        started_at=orm.started_at,
        duration_minutes=orm.duration_minutes,
        calories=orm.calories,
        distance_km=orm.distance_km,
        total_volume_kg=orm.total_volume_kg,
        details=orm.details,
        notes=orm.notes,
        created_at=orm.created_at,
        updated_at=orm.updated_at,
    )


class SqlWorkoutRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, workout: Workout) -> None:
        logger.info(
            "workout_repository.add.entering",
            workout_id=str(workout.id),
            user_id=str(workout.user_id),
            kind=workout.kind.value,
        )
        async with write_transaction(self._session):
            self._session.add(
                WorkoutORM(
                    id=workout.id,
                    user_id=workout.user_id,
                    kind=workout.kind.value,
                    started_at=workout.started_at,
                    duration_minutes=workout.duration_minutes,
                    calories=workout.calories,
                    distance_km=workout.distance_km,
                    total_volume_kg=workout.total_volume_kg,
                    details=workout.details,
                    notes=workout.notes,
                    created_at=workout.created_at,
                    updated_at=workout.updated_at,
                )
            )
        logger.info(
            "workout_repository.add.completed",
            workout_id=str(workout.id),
        )

    async def get_by_id(self, workout_id: UUID) -> Workout | None:
        logger.info("workout_repository.get_by_id.entering", workout_id=str(workout_id))
        result = await self._session.execute(select(WorkoutORM).where(WorkoutORM.id == workout_id))
        orm = result.scalar_one_or_none()
        logger.info(
            "workout_repository.get_by_id.completed",
            workout_id=str(workout_id),
            found=orm is not None,
        )
        return _to_domain(orm) if orm is not None else None

    async def get_for_update(self, workout_id: UUID) -> Workout | None:
        logger.info(
            "workout_repository.get_for_update.entering",
            workout_id=str(workout_id),
        )
        result = await self._session.execute(
            select(WorkoutORM).where(WorkoutORM.id == workout_id).with_for_update()
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "workout_repository.get_for_update.completed",
            workout_id=str(workout_id),
            found=orm is not None,
        )
        return _to_domain(orm) if orm is not None else None

    async def save(self, workout: Workout) -> None:
        logger.info("workout_repository.save.entering", workout_id=str(workout.id))
        async with write_transaction(self._session):
            orm = await self._session.get(WorkoutORM, workout.id)
            if orm is not None:
                orm.started_at = workout.started_at
                orm.duration_minutes = workout.duration_minutes
                orm.calories = workout.calories
                orm.distance_km = workout.distance_km
                orm.total_volume_kg = workout.total_volume_kg
                orm.details = workout.details
                orm.notes = workout.notes
                orm.updated_at = workout.updated_at
        logger.info("workout_repository.save.completed", workout_id=str(workout.id))

    async def delete(self, workout_id: UUID) -> None:
        logger.info("workout_repository.delete.entering", workout_id=str(workout_id))
        async with write_transaction(self._session) as session:
            result = await session.execute(delete(WorkoutORM).where(WorkoutORM.id == workout_id))
        deleted = isinstance(result, CursorResult) and result.rowcount > 0
        logger.info(
            "workout_repository.delete.completed",
            workout_id=str(workout_id),
            deleted=deleted,
        )

    async def list_for_user(
        self,
        user_id: UUID,
        filters: WorkoutFilters,
        *,
        after: WorkoutCursor | None,
        limit: int,
    ) -> list[WorkoutDTO]:
        logger.info(
            "workout_repository.list_for_user.entering",
            user_id=str(user_id),
            limit=limit,
        )
        stmt = select(WorkoutORM).where(WorkoutORM.user_id == user_id)
        if filters.kind is not None:
            stmt = stmt.where(WorkoutORM.kind == filters.kind.value)
        if filters.started_from is not None:
            stmt = stmt.where(WorkoutORM.started_at >= filters.started_from)
        if filters.started_to is not None:
            stmt = stmt.where(WorkoutORM.started_at <= filters.started_to)
        if after is not None:
            stmt = stmt.where(
                or_(
                    WorkoutORM.started_at < after.started_at,
                    and_(
                        WorkoutORM.started_at == after.started_at,
                        WorkoutORM.id < after.id,
                    ),
                )
            )
        result = await self._session.execute(
            stmt.order_by(WorkoutORM.started_at.desc(), WorkoutORM.id.desc()).limit(limit)
        )
        rows = [_to_dto(orm) for orm in result.scalars().all()]
        logger.info(
            "workout_repository.list_for_user.completed",
            user_id=str(user_id),
            result_count=len(rows),
        )
        return rows
