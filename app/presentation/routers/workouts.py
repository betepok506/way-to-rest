# Роутер тренировок пользователя.

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status

from app.application.dtos import (
    CreateWorkoutCommand,
    UpdateWorkoutCommand,
    WorkoutDetailDTO,
    WorkoutDTO,
    WorkoutFilters,
    WorkoutImportCommand,
    WorkoutSummaryDTO,
)
from app.domain.entities import WorkoutKind
from app.presentation.api.dependencies import (
    CreateWorkoutUseCaseDep,
    DeleteWorkoutUseCaseDep,
    GetWorkoutSummaryUseCaseDep,
    GetWorkoutUseCaseDep,
    ImportWorkoutUseCaseDep,
    ListWorkoutsUseCaseDep,
    PrincipalDep,
    UpdateWorkoutUseCaseDep,
)
from app.presentation.schemas.user import MessageResponse
from app.presentation.schemas.workouts import (
    CardioWorkoutDetails,
    CreateRunningWorkoutRequest,
    CreateWorkoutRequest,
    GymWorkoutDetails,
    UpdateCardioWorkoutRequest,
    UpdateWorkoutRequest,
    WorkoutDetailResponse,
    WorkoutImportResponse,
    WorkoutKindSummaryResponse,
    WorkoutListParams,
    WorkoutMonthlySummaryResponse,
    WorkoutPageResponse,
    WorkoutResponse,
    WorkoutSplitResponse,
    WorkoutSummaryResponse,
    WorkoutTotalsResponse,
    WorkoutTrackResponse,
)

router = APIRouter(prefix="/api/v2/workouts", tags=["workouts"])


def _workout_response(workout: WorkoutDTO) -> WorkoutResponse:
    details = (
        GymWorkoutDetails.model_validate(workout.details)
        if workout.kind == WorkoutKind.GYM
        else CardioWorkoutDetails.model_validate(workout.details)
    )
    return WorkoutResponse(
        id=workout.id,
        user_id=workout.user_id,
        kind=workout.kind,
        title=workout.title,
        source=workout.source,
        imported_at=workout.imported_at,
        started_at=workout.started_at,
        duration_minutes=workout.duration_minutes,
        moving_time_seconds=workout.moving_time_seconds,
        calories=workout.calories,
        distance_km=workout.distance_km,
        total_volume_kg=workout.total_volume_kg,
        elevation_gain_m=workout.elevation_gain_m,
        average_heart_rate=workout.average_heart_rate,
        max_heart_rate=workout.max_heart_rate,
        average_speed_kmh=workout.average_speed_kmh,
        max_speed_kmh=workout.max_speed_kmh,
        details=details,
        notes=workout.notes,
        created_at=workout.created_at,
        updated_at=workout.updated_at,
    )


def _workout_detail_response(detail: WorkoutDetailDTO) -> WorkoutDetailResponse:
    base = _workout_response(detail.workout)
    track = (
        WorkoutTrackResponse(
            route=detail.track.route,
            samples=detail.track.samples,
            splits=[
                WorkoutSplitResponse(
                    index=split.index,
                    distance_km=split.distance_km,
                    duration_seconds=split.duration_seconds,
                    pace_seconds_per_km=split.pace_seconds_per_km,
                    average_heart_rate=split.average_heart_rate,
                )
                for split in detail.track.splits
            ],
            has_gps=detail.track.has_gps,
            point_count=detail.track.point_count,
            file_name=detail.track.file_name,
        )
        if detail.track is not None
        else None
    )
    return WorkoutDetailResponse(**base.model_dump(), track=track)


def _workout_summary_response(summary: WorkoutSummaryDTO) -> WorkoutSummaryResponse:
    return WorkoutSummaryResponse(
        totals=WorkoutTotalsResponse(
            workouts_count=summary.totals.workouts_count,
            duration_minutes=summary.totals.duration_minutes,
            distance_km=summary.totals.distance_km,
            calories=summary.totals.calories,
        ),
        monthly=[
            WorkoutMonthlySummaryResponse(
                month=item.month,
                workouts_count=item.workouts_count,
                duration_minutes=item.duration_minutes,
                distance_km=item.distance_km,
                calories=item.calories,
            )
            for item in summary.monthly
        ],
        kinds=[
            WorkoutKindSummaryResponse(
                kind=item.kind,
                workouts_count=item.workouts_count,
                duration_minutes=item.duration_minutes,
                distance_km=item.distance_km,
                calories=item.calories,
            )
            for item in summary.kinds
        ],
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
            title=body.title,
        )
    return CreateWorkoutCommand(
        kind=WorkoutKind.GYM,
        started_at=body.started_at,
        duration_minutes=body.duration_minutes,
        calories=body.calories,
        notes=body.notes,
        distance_km=None,
        details=body.details.model_dump(exclude_none=True),
        title=body.title,
    )


def _update_command(body: UpdateWorkoutRequest) -> UpdateWorkoutCommand:
    if isinstance(body, UpdateCardioWorkoutRequest):
        details = body.details.model_dump(exclude_none=True) if body.details is not None else None
        return UpdateWorkoutCommand(
            kind=WorkoutKind(body.kind),
            started_at=body.started_at,
            duration_minutes=body.duration_minutes,
            calories=body.calories,
            notes=body.notes,
            distance_km=body.distance_km,
            details=details,
            fields_set=frozenset(body.model_fields_set),
            title=body.title,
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
        title=body.title,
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
            source=params.source,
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
    "/summary",
    response_model=WorkoutSummaryResponse,
    summary="Сводка тренировок для дашборда",
)
async def get_workout_summary(
    principal: PrincipalDep,
    use_case: GetWorkoutSummaryUseCaseDep,
) -> WorkoutSummaryResponse:
    summary = await use_case.execute(principal.user_id)
    return _workout_summary_response(summary)


@router.post(
    "/import",
    response_model=WorkoutImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Импортировать тренировку из GPX/TCX/FIT",
    responses={
        status.HTTP_200_OK: {
            "model": WorkoutImportResponse,
            "description": "Файл уже был импортирован ранее",
        }
    },
)
async def import_workout(
    response: Response,
    principal: PrincipalDep,
    use_case: ImportWorkoutUseCaseDep,
    file: Annotated[UploadFile, File(description="GPX, TCX или FIT файл")],
    title: Annotated[str | None, Form(max_length=150)] = None,
    kind: Annotated[WorkoutKind | None, Form()] = None,
) -> WorkoutImportResponse:
    result = await use_case.execute(
        principal.user_id,
        WorkoutImportCommand(
            file_name=file.filename or "",
            content=await file.read(),
            title=title,
            kind=kind,
        ),
    )
    response.status_code = (
        status.HTTP_200_OK if result.already_imported else status.HTTP_201_CREATED
    )
    return WorkoutImportResponse(
        workout=_workout_detail_response(
            WorkoutDetailDTO(workout=result.workout, track=result.track)
        ),
        already_imported=result.already_imported,
        warnings=list(result.warnings),
    )


@router.get(
    "/{workout_id}",
    response_model=WorkoutDetailResponse,
    summary="Получить свою тренировку",
)
async def get_workout(
    workout_id: UUID,
    principal: PrincipalDep,
    use_case: GetWorkoutUseCaseDep,
) -> WorkoutDetailResponse:
    return _workout_detail_response(await use_case.execute(principal.user_id, workout_id))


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
