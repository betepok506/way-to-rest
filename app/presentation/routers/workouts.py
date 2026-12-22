# Роутер тренировок пользователя.

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.application.dtos import (
    CreateWorkoutCommand,
    UpdateWorkoutCommand,
    WorkoutDTO,
    WorkoutFilters,
)
from app.domain.entities import WorkoutKind
from app.presentation.api.dependencies import (
    CreateWorkoutUseCaseDep,
    DeleteWorkoutUseCaseDep,
    GetWorkoutUseCaseDep,
    ListWorkoutsUseCaseDep,
    PrincipalDep,
    UpdateWorkoutUseCaseDep,
)
from app.presentation.schemas.user import MessageResponse
from app.presentation.schemas.workouts import (
    CreateRunningWorkoutRequest,
    CreateWorkoutRequest,
    GymWorkoutDetails,
    RunningWorkoutDetails,
    UpdateRunningWorkoutRequest,
    UpdateWorkoutRequest,
    WorkoutListParams,
    WorkoutPageResponse,
    WorkoutResponse,
)

router = APIRouter(prefix="/api/v2/workouts", tags=["workouts"])


def _workout_response(workout: WorkoutDTO) -> WorkoutResponse:
    details = (
        RunningWorkoutDetails.model_validate(workout.details)
        if workout.kind == WorkoutKind.RUNNING
        else GymWorkoutDetails.model_validate(workout.details)
    )
    return WorkoutResponse(
        id=workout.id,
        user_id=workout.user_id,
        kind=workout.kind,
        started_at=workout.started_at,
        duration_minutes=workout.duration_minutes,
        calories=workout.calories,
        distance_km=workout.distance_km,
        total_volume_kg=workout.total_volume_kg,
        details=details,
        notes=workout.notes,
        created_at=workout.created_at,
        updated_at=workout.updated_at,
    )


def _create_command(body: CreateWorkoutRequest) -> CreateWorkoutCommand:
    if isinstance(body, CreateRunningWorkoutRequest):
        return CreateWorkoutCommand(
            kind=WorkoutKind.RUNNING,
            started_at=body.started_at,
            duration_minutes=body.duration_minutes,
            calories=body.calories,
            notes=body.notes,
            distance_km=body.distance_km,
            details=body.details.model_dump(exclude_none=True),
        )
    return CreateWorkoutCommand(
        kind=WorkoutKind.GYM,
        started_at=body.started_at,
        duration_minutes=body.duration_minutes,
        calories=body.calories,
        notes=body.notes,
        distance_km=None,
        details=body.details.model_dump(exclude_none=True),
    )


def _update_command(body: UpdateWorkoutRequest) -> UpdateWorkoutCommand:
    if isinstance(body, UpdateRunningWorkoutRequest):
        details = body.details.model_dump(exclude_none=True) if body.details is not None else None
        return UpdateWorkoutCommand(
            kind=WorkoutKind.RUNNING,
            started_at=body.started_at,
            duration_minutes=body.duration_minutes,
            calories=body.calories,
            notes=body.notes,
            distance_km=body.distance_km,
            details=details,
            fields_set=frozenset(body.model_fields_set),
        )
    details = body.details.model_dump(exclude_none=True) if body.details is not None else None
    return UpdateWorkoutCommand(
        kind=WorkoutKind.GYM,
        started_at=body.started_at,
        duration_minutes=body.duration_minutes,
        calories=body.calories,
        notes=body.notes,
        distance_km=None,
        details=details,
        fields_set=frozenset(body.model_fields_set),
    )


@router.post(
    "",
    response_model=WorkoutResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать тренировку",
)
async def create_workout(
    body: CreateWorkoutRequest,
    principal: PrincipalDep,
    use_case: CreateWorkoutUseCaseDep,
) -> WorkoutResponse:
    workout = await use_case.execute(principal.user_id, _create_command(body))
    return _workout_response(workout)


@router.get(
    "",
    response_model=WorkoutPageResponse,
    summary="Список своих тренировок",
)
async def list_workouts(
    params: Annotated[WorkoutListParams, Query()],
    principal: PrincipalDep,
    use_case: ListWorkoutsUseCaseDep,
) -> WorkoutPageResponse:
    page = await use_case.execute(
        principal.user_id,
        WorkoutFilters(
            kind=params.kind,
            started_from=params.started_from,
            started_to=params.started_to,
        ),
        cursor=params.cursor,
        limit=params.limit,
    )
    return WorkoutPageResponse(
        items=[_workout_response(item) for item in page.items],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


@router.get(
    "/{workout_id}",
    response_model=WorkoutResponse,
    summary="Получить свою тренировку",
)
async def get_workout(
    workout_id: UUID,
    principal: PrincipalDep,
    use_case: GetWorkoutUseCaseDep,
) -> WorkoutResponse:
    return _workout_response(await use_case.execute(principal.user_id, workout_id))


@router.patch(
    "/{workout_id}",
    response_model=WorkoutResponse,
    summary="Изменить свою тренировку",
)
async def update_workout(
    workout_id: UUID,
    body: UpdateWorkoutRequest,
    principal: PrincipalDep,
    use_case: UpdateWorkoutUseCaseDep,
) -> WorkoutResponse:
    workout = await use_case.execute(
        principal.user_id,
        workout_id,
        _update_command(body),
    )
    return _workout_response(workout)


@router.delete(
    "/{workout_id}",
    response_model=MessageResponse,
    summary="Удалить свою тренировку",
)
async def delete_workout(
    workout_id: UUID,
    principal: PrincipalDep,
    use_case: DeleteWorkoutUseCaseDep,
) -> MessageResponse:
    await use_case.execute(principal.user_id, workout_id)
    return MessageResponse(message="Тренировка удалена")
