# Тренировки пользователей: SQL и маппинг.

from uuid import UUID

from sqlalchemy import CursorResult, and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.dtos import WorkoutAggregateDTO, WorkoutDTO, WorkoutFilters
from app.application.pagination import WorkoutCursor
from app.domain.entities import (
    Workout,
    WorkoutKind,
    WorkoutSource,
    WorkoutSplit,
    WorkoutTrack,
)
from app.infrastructure.logging import get_logger
from app.infrastructure.persistence.database import write_transaction
from app.infrastructure.persistence.models import WorkoutORM, WorkoutTrackORM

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
        title=orm.title,
        source=WorkoutSource(orm.source),
        external_id=orm.external_id,
        imported_at=orm.imported_at,
        moving_time_seconds=orm.moving_time_seconds,
        average_heart_rate=orm.average_heart_rate,
        max_heart_rate=orm.max_heart_rate,
        elevation_gain_m=orm.elevation_gain_m,
        average_speed_kmh=orm.average_speed_kmh,
        max_speed_kmh=orm.max_speed_kmh,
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
        title=orm.title,
        source=WorkoutSource(orm.source),
        external_id=orm.external_id,
        imported_at=orm.imported_at,
        moving_time_seconds=orm.moving_time_seconds,
        average_heart_rate=orm.average_heart_rate,
        max_heart_rate=orm.max_heart_rate,
        elevation_gain_m=orm.elevation_gain_m,
        average_speed_kmh=orm.average_speed_kmh,
        max_speed_kmh=orm.max_speed_kmh,
    )


def _to_track_domain(orm: WorkoutTrackORM) -> WorkoutTrack:
    splits = [
        WorkoutSplit(
            index=int(str(item["index"])),
            distance_km=float(str(item["distance_km"])),
            duration_seconds=int(str(item["duration_seconds"])),
            pace_seconds_per_km=(
                float(str(item["pace_seconds_per_km"]))
                if item.get("pace_seconds_per_km") is not None
                else None
            ),
            average_heart_rate=(
                int(str(item["average_heart_rate"]))
                if item.get("average_heart_rate") is not None
                else None
            ),
        )
        for item in orm.splits
    ]
    return WorkoutTrack(
        workout_id=orm.workout_id,
        route=orm.route,
        samples=orm.samples,
        splits=splits,
        has_gps=orm.has_gps,
        point_count=orm.point_count,
        file_name=orm.file_name,
        created_at=orm.created_at,
    )


def _track_to_orm(track: WorkoutTrack) -> WorkoutTrackORM:
    return WorkoutTrackORM(
        workout_id=track.workout_id,
        route=track.route,
        samples=track.samples,
        splits=[
            {
                "index": split.index,
                "distance_km": split.distance_km,
                "duration_seconds": split.duration_seconds,
                "pace_seconds_per_km": split.pace_seconds_per_km,
                "average_heart_rate": split.average_heart_rate,
            }
            for split in track.splits
        ],
        has_gps=track.has_gps,
        point_count=track.point_count,
        file_name=track.file_name,
        created_at=track.created_at,
    )


class SqlWorkoutRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, workout: Workout, track: WorkoutTrack | None = None) -> None:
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
                    title=workout.title,
                    source=workout.source.value,
                    external_id=workout.external_id,
                    imported_at=workout.imported_at,
                    moving_time_seconds=workout.moving_time_seconds,
                    average_heart_rate=workout.average_heart_rate,
                    max_heart_rate=workout.max_heart_rate,
                    elevation_gain_m=workout.elevation_gain_m,
                    average_speed_kmh=workout.average_speed_kmh,
                    max_speed_kmh=workout.max_speed_kmh,
                    created_at=workout.created_at,
                    updated_at=workout.updated_at,
                )
            )
            if track is not None:
                self._session.add(_track_to_orm(track))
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

    async def get_by_external_id(
        self,
        user_id: UUID,
        source: WorkoutSource,
        external_id: str,
    ) -> Workout | None:
        logger.info(
            "workout_repository.get_by_external_id.entering",
            user_id=str(user_id),
            source=source.value,
        )
        result = await self._session.execute(
            select(WorkoutORM).where(
                WorkoutORM.user_id == user_id,
                WorkoutORM.source == source.value,
                WorkoutORM.external_id == external_id,
            )
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "workout_repository.get_by_external_id.completed",
            found=orm is not None,
        )
        return _to_domain(orm) if orm is not None else None

    async def get_track(self, workout_id: UUID) -> WorkoutTrack | None:
        logger.info("workout_repository.get_track.entering", workout_id=str(workout_id))
        result = await self._session.execute(
            select(WorkoutTrackORM).where(WorkoutTrackORM.workout_id == workout_id)
        )
        orm = result.scalar_one_or_none()
        logger.info(
            "workout_repository.get_track.completed",
            workout_id=str(workout_id),
            found=orm is not None,
        )
        return _to_track_domain(orm) if orm is not None else None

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
                orm.title = workout.title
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
        if filters.source is not None:
            stmt = stmt.where(WorkoutORM.source == filters.source.value)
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

    async def aggregate_for_user(self, user_id: UUID) -> list[WorkoutAggregateDTO]:
        """Суммы по месяцам (UTC) и видам для дашборда тренировок."""
        logger.info(
            "workout_repository.aggregate_for_user.entering",
            user_id=str(user_id),
        )
        month = func.date_trunc(
            "month",
            func.timezone("UTC", WorkoutORM.started_at),
        ).label("month")
        stmt = (
            select(
                month,
                WorkoutORM.kind.label("kind"),
                func.count().label("workouts_count"),
                func.coalesce(func.sum(WorkoutORM.duration_minutes), 0).label("duration_minutes"),
                func.coalesce(func.sum(WorkoutORM.distance_km), 0).label("distance_km"),
                func.coalesce(func.sum(WorkoutORM.calories), 0).label("calories"),
            )
            .where(WorkoutORM.user_id == user_id)
            .group_by(month, WorkoutORM.kind)
            .order_by(month, WorkoutORM.kind)
        )
        result = await self._session.execute(stmt)
        rows = [
            WorkoutAggregateDTO(
                month=row.month.date(),
                kind=WorkoutKind(row.kind),
                workouts_count=int(row.workouts_count),
                duration_minutes=int(row.duration_minutes),
                distance_km=float(row.distance_km),
                calories=int(row.calories),
            )
            for row in result.all()
        ]
        logger.info(
            "workout_repository.aggregate_for_user.completed",
            user_id=str(user_id),
            rows_count=len(rows),
        )
        return rows
