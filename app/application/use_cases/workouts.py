# Use cases тренировок: бег и тренажёрный зал.

import math
from dataclasses import asdict, replace
from uuid import UUID, uuid4

from app.application.dtos import (
    CreateWorkoutCommand,
    UpdateWorkoutCommand,
    WorkoutDTO,
    WorkoutFilters,
    WorkoutPageDTO,
)
from app.application.fingerprint import filters_fingerprint
from app.application.observability import Logger, Tracer
from app.application.pagination import decode_workout_cursor, encode_workout_cursor
from app.application.ports import UnitOfWork, WorkoutRepository
from app.application.use_cases.common import (
    require_utc,
    sanitize_optional,
    sanitize_required,
    validate_limit,
    validation_error,
)
from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.domain.entities import Workout, WorkoutKind

_RUNNING_DETAIL_KEYS = {"heart_rate_avg", "elevation_gain_m", "rpe"}
_GYM_DETAIL_KEYS = {"rpe", "exercises"}


def _to_dto(workout: Workout) -> WorkoutDTO:
    return WorkoutDTO(
        id=workout.id,
        user_id=workout.user_id,
        kind=workout.kind,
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


def _validate_details(kind: WorkoutKind, details: dict[str, object]) -> None:
    allowed = _RUNNING_DETAIL_KEYS if kind == WorkoutKind.RUNNING else _GYM_DETAIL_KEYS
    if not set(details).issubset(allowed):
        raise validation_error("details", "Недопустимые поля деталей тренировки")


def _is_finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _normalize_details(
    kind: WorkoutKind,
    details: dict[str, object],
) -> dict[str, object]:
    _validate_details(kind, details)
    if kind == WorkoutKind.RUNNING:
        elevation = details.get("elevation_gain_m")
        if elevation is not None and not _is_finite_number(elevation):
            raise validation_error(
                "elevation_gain_m",
                "Значение должно быть конечным числом",
            )
        return details
    exercises = details.get("exercises")
    if not isinstance(exercises, list) or not exercises:
        raise validation_error("details", "Нужен непустой список упражнений")
    normalized_exercises: list[dict[str, object]] = []
    for exercise in exercises:
        if not isinstance(exercise, dict):
            raise validation_error("details", "Некорректное упражнение")
        name = exercise.get("name")
        if not isinstance(name, str):
            raise validation_error("details", "Некорректное название упражнения")
        normalized_exercise = dict(exercise)
        normalized_exercise["name"] = sanitize_required(name, "details", 150)
        normalized_exercises.append(normalized_exercise)
    result = dict(details)
    result["exercises"] = normalized_exercises
    return result


def _gym_volume(details: dict[str, object]) -> float:
    exercises = details.get("exercises")
    if not isinstance(exercises, list) or not exercises:
        raise validation_error("details", "Нужен непустой список упражнений")
    total = 0.0
    for exercise in exercises:
        if not isinstance(exercise, dict):
            raise validation_error("details", "Некорректное упражнение")
        sets = exercise.get("sets")
        if not isinstance(sets, list) or not sets:
            raise validation_error("details", "Нужен непустой список подходов")
        for set_item in sets:
            if not isinstance(set_item, dict):
                raise validation_error("details", "Некорректный подход")
            reps = set_item.get("reps")
            weight = set_item.get("weight_kg")
            if isinstance(reps, bool) or not isinstance(reps, int) or reps <= 0:
                raise validation_error("details", "Число повторов должно быть больше 0")
            if (
                isinstance(weight, bool)
                or not isinstance(weight, (int, float))
                or not math.isfinite(weight)
                or weight < 0
            ):
                raise validation_error("details", "Вес должен быть не меньше 0")
            total += float(reps) * float(weight)
    return total


def _validate_started_at(value: object) -> None:
    if value is None:
        raise validation_error("started_at", "Поле обязательно")


def _validate_duration(value: object) -> None:
    if value is None or isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise validation_error("duration_minutes", "Значение должно быть больше 0")


def _validate_calories(value: object) -> None:
    if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
        raise validation_error("calories", "Значение должно быть не меньше 0")


class CreateWorkoutUseCase:
    def __init__(
        self,
        workouts: WorkoutRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._workouts = workouts
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, cmd: CreateWorkoutCommand) -> WorkoutDTO:
        self._logger.info(
            "create_workout.entering",
            user_id=str(user_id),
            kind=cmd.kind.value,
        )
        with self._tracer.start_as_current_span("use_case.create_workout"):
            async with self._uow.transaction():
                now = now_utc()
                started_at = require_utc(cmd.started_at, "started_at")
                if started_at > now:
                    raise validation_error("started_at", "Дата не может быть в будущем")
                _validate_duration(cmd.duration_minutes)
                _validate_calories(cmd.calories)
                details = _normalize_details(cmd.kind, dict(cmd.details))
                distance = cmd.distance_km
                volume: float | None = None
                if cmd.kind == WorkoutKind.RUNNING:
                    if distance is None or not _is_finite_number(distance) or distance <= 0:
                        raise validation_error("distance_km", "Значение должно быть больше 0")
                else:
                    if distance is not None:
                        raise validation_error("distance_km", "Поле недопустимо для зала")
                    volume = _gym_volume(details)
                workout = Workout(
                    id=uuid4(),
                    user_id=user_id,
                    kind=cmd.kind,
                    started_at=started_at,
                    duration_minutes=cmd.duration_minutes,
                    calories=cmd.calories,
                    distance_km=distance,
                    total_volume_kg=volume,
                    details=details,
                    notes=sanitize_optional(cmd.notes, 2000),
                    created_at=now,
                    updated_at=now,
                )
                await self._workouts.add(workout)
                result = _to_dto(workout)
        self._logger.info(
            "create_workout.completed",
            user_id=str(user_id),
            workout_id=str(result.id),
            kind=result.kind.value,
        )
        return result


class GetWorkoutUseCase:
    def __init__(
        self,
        workouts: WorkoutRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._workouts = workouts
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, workout_id: UUID) -> WorkoutDTO:
        self._logger.info(
            "get_workout.entering",
            user_id=str(user_id),
            workout_id=str(workout_id),
        )
        with self._tracer.start_as_current_span("use_case.get_workout"):
            workout = await self._workouts.get_by_id(workout_id)
        if workout is None or workout.user_id != user_id:
            raise DomainError("WORKOUT_NOT_FOUND", "Тренировка не найдена", 404)
        self._logger.info(
            "get_workout.completed",
            user_id=str(user_id),
            workout_id=str(workout_id),
        )
        return _to_dto(workout)


class ListWorkoutsUseCase:
    def __init__(
        self,
        workouts: WorkoutRepository,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._workouts = workouts
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        user_id: UUID,
        filters: WorkoutFilters,
        *,
        cursor: str | None,
        limit: int,
    ) -> WorkoutPageDTO:
        self._logger.info(
            "list_workouts.entering",
            user_id=str(user_id),
            limit=limit,
        )
        with self._tracer.start_as_current_span("use_case.list_workouts"):
            validate_limit(limit)
            started_from = (
                require_utc(filters.started_from, "started_from", location="query")
                if filters.started_from is not None
                else None
            )
            started_to = (
                require_utc(filters.started_to, "started_to", location="query")
                if filters.started_to is not None
                else None
            )
            if started_from is not None and started_to is not None and started_from > started_to:
                raise validation_error(
                    "started_to",
                    "started_to должно быть не меньше started_from",
                    location="query",
                )
            normalized = WorkoutFilters(
                kind=filters.kind,
                started_from=started_from,
                started_to=started_to,
            )
            filters_hash = filters_fingerprint(asdict(normalized))
            after = decode_workout_cursor(cursor) if cursor is not None else None
            if after is not None and after.filters_hash != filters_hash:
                raise DomainError("INVALID_CURSOR", "Неверный курсор", 400)
            rows = await self._workouts.list_for_user(
                user_id,
                normalized,
                after=after,
                limit=limit + 1,
            )
            has_more = len(rows) > limit
            items = rows[:limit]
            next_cursor = (
                encode_workout_cursor(
                    items[-1].started_at,
                    items[-1].id,
                    filters_hash,
                )
                if has_more and items
                else None
            )
            result = WorkoutPageDTO(items=items, next_cursor=next_cursor, has_more=has_more)
        self._logger.info(
            "list_workouts.completed",
            user_id=str(user_id),
            result_count=len(result.items),
            has_more=result.has_more,
        )
        return result


class UpdateWorkoutUseCase:
    def __init__(
        self,
        workouts: WorkoutRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._workouts = workouts
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(
        self,
        user_id: UUID,
        workout_id: UUID,
        cmd: UpdateWorkoutCommand,
    ) -> WorkoutDTO:
        self._logger.info(
            "update_workout.entering",
            user_id=str(user_id),
            workout_id=str(workout_id),
            kind=cmd.kind.value,
            changed_fields=sorted(cmd.fields_set),
        )
        with self._tracer.start_as_current_span("use_case.update_workout"):
            async with self._uow.transaction():
                workout = await self._workouts.get_for_update(workout_id)
                if workout is None or workout.user_id != user_id:
                    raise DomainError("WORKOUT_NOT_FOUND", "Тренировка не найдена", 404)
                if cmd.kind != workout.kind:
                    raise validation_error("kind", "Вид тренировки менять нельзя")
                started_at = workout.started_at
                if "started_at" in cmd.fields_set:
                    if cmd.started_at is None:
                        raise validation_error("started_at", "Поле обязательно")
                    started_at = require_utc(cmd.started_at, "started_at")
                    if started_at > now_utc():
                        raise validation_error("started_at", "Дата не может быть в будущем")
                duration = workout.duration_minutes
                if "duration_minutes" in cmd.fields_set:
                    _validate_duration(cmd.duration_minutes)
                    assert cmd.duration_minutes is not None
                    duration = cmd.duration_minutes
                calories = workout.calories
                if "calories" in cmd.fields_set:
                    _validate_calories(cmd.calories)
                    calories = cmd.calories
                notes = workout.notes
                if "notes" in cmd.fields_set:
                    notes = sanitize_optional(cmd.notes, 2000)
                distance = workout.distance_km
                if "distance_km" in cmd.fields_set:
                    if workout.kind == WorkoutKind.GYM:
                        raise validation_error("distance_km", "Поле недопустимо для зала")
                    if (
                        cmd.distance_km is None
                        or not _is_finite_number(cmd.distance_km)
                        or cmd.distance_km <= 0
                    ):
                        raise validation_error("distance_km", "Значение должно быть больше 0")
                    distance = cmd.distance_km
                details = workout.details
                volume = workout.total_volume_kg
                if "details" in cmd.fields_set:
                    if cmd.details is None:
                        raise validation_error("details", "Поле обязательно")
                    details = _normalize_details(workout.kind, dict(cmd.details))
                    if workout.kind == WorkoutKind.GYM:
                        volume = _gym_volume(details)
                updated = replace(
                    workout,
                    started_at=started_at,
                    duration_minutes=duration,
                    calories=calories,
                    notes=notes,
                    distance_km=distance,
                    total_volume_kg=volume,
                    details=details,
                    updated_at=now_utc(),
                )
                await self._workouts.save(updated)
                result = _to_dto(updated)
        self._logger.info(
            "update_workout.completed",
            user_id=str(user_id),
            workout_id=str(workout_id),
        )
        return result


class DeleteWorkoutUseCase:
    def __init__(
        self,
        workouts: WorkoutRepository,
        uow: UnitOfWork,
        logger: Logger,
        tracer: Tracer,
    ) -> None:
        self._workouts = workouts
        self._uow = uow
        self._logger = logger
        self._tracer = tracer

    async def execute(self, user_id: UUID, workout_id: UUID) -> None:
        self._logger.info(
            "delete_workout.entering",
            user_id=str(user_id),
            workout_id=str(workout_id),
        )
        with self._tracer.start_as_current_span("use_case.delete_workout"):
            async with self._uow.transaction():
                workout = await self._workouts.get_for_update(workout_id)
                if workout is None or workout.user_id != user_id:
                    raise DomainError("WORKOUT_NOT_FOUND", "Тренировка не найдена", 404)
                await self._workouts.delete(workout_id)
        self._logger.info(
            "delete_workout.completed",
            user_id=str(user_id),
            workout_id=str(workout_id),
        )
