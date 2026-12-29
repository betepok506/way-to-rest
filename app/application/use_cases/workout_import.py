# FEAT-014: импорт тренировок из GPX/TCX/FIT.

import asyncio
import hashlib
import math
from uuid import UUID, uuid4

from app.application.dtos import (
    WorkoutDTO,
    WorkoutImportCommand,
    WorkoutImportResultDTO,
    WorkoutSplitDTO,
    WorkoutTrackDTO,
)
from app.application.observability import Logger, Tracer
from app.application.ports import UnitOfWork, WorkoutFileParser, WorkoutRepository
from app.application.use_cases.common import (
    require_utc,
    sanitize_optional,
    validation_error,
)
from app.core.exceptions import DomainError
from app.core.time import now_utc
from app.domain.entities import (
    Workout,
    WorkoutKind,
    WorkoutSource,
    WorkoutSplit,
    WorkoutTrack,
)

_SOURCE_BY_EXTENSION = {
    "gpx": WorkoutSource.GPX,
    "tcx": WorkoutSource.TCX,
    "fit": WorkoutSource.FIT,
}


def _invalid_import(reason: str) -> DomainError:
    return DomainError(
        "WORKOUT_IMPORT_INVALID_FILE",
        "Не удалось прочитать файл тренировки",
        422,
        {"field": "file", "reason": reason},
    )


def _base_name(file_name: str) -> str:
    return file_name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]


def _extension(file_name: str) -> str:
    base_name = _base_name(file_name)
    if "." not in base_name:
        return ""
    return base_name.rsplit(".", 1)[-1].lower()


def _title_from_file(file_name: str) -> str | None:
    base_name = _base_name(file_name)
    if "." in base_name:
        base_name = base_name.rsplit(".", 1)[0]
    return sanitize_optional(base_name.replace("_", " "), 150)


def _workout_to_dto(workout: Workout) -> WorkoutDTO:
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
        title=workout.title,
        source=workout.source,
        external_id=workout.external_id,
        imported_at=workout.imported_at,
        moving_time_seconds=workout.moving_time_seconds,
        average_heart_rate=workout.average_heart_rate,
        max_heart_rate=workout.max_heart_rate,
        elevation_gain_m=workout.elevation_gain_m,
        average_speed_kmh=workout.average_speed_kmh,
        max_speed_kmh=workout.max_speed_kmh,
    )


def _track_to_dto(track: WorkoutTrack) -> WorkoutTrackDTO:
    return WorkoutTrackDTO(
        route=track.route,
        samples=track.samples,
        splits=[
            WorkoutSplitDTO(
                index=split.index,
                distance_km=split.distance_km,
                duration_seconds=split.duration_seconds,
                pace_seconds_per_km=split.pace_seconds_per_km,
                average_heart_rate=split.average_heart_rate,
            )
            for split in track.splits
        ],
        has_gps=track.has_gps,
        point_count=track.point_count,
        file_name=track.file_name,
    )


def _warnings_for_track(track: WorkoutTrack) -> tuple[str, ...]:
    warnings: list[str] = []
    if not track.has_gps:
        warnings.append("NO_GPS")
    stored_count = max(len(track.route), len(track.samples.get("time_s", [])))
    if stored_count < track.point_count:
        warnings.append("TRACK_DOWNSAMPLED")
    return tuple(sorted(warnings))


class ImportWorkoutUseCase:
    def __init__(
        self,
        workouts: WorkoutRepository,
        uow: UnitOfWork,
        parser: WorkoutFileParser,
        logger: Logger,
        tracer: Tracer,
        *,
        max_bytes: int,
    ) -> None:
        self._workouts = workouts
        self._uow = uow
        self._parser = parser
        self._logger = logger
        self._tracer = tracer
        self._max_bytes = max_bytes

    async def execute(
        self,
        user_id: UUID,
        cmd: WorkoutImportCommand,
    ) -> WorkoutImportResultDTO:
        file_format = _extension(cmd.file_name) or "unknown"
        self._logger.info(
            "import_workout.entering",
            user_id=str(user_id),
            file_format=file_format,
            size_bytes=len(cmd.content),
            has_title=cmd.title is not None,
            kind=cmd.kind.value if cmd.kind is not None else None,
        )
        with self._tracer.start_as_current_span("use_case.import_workout"):
            source = self._resolve_source(cmd.file_name)
            if not cmd.content:
                raise _invalid_import("empty_file")
            if len(cmd.content) > self._max_bytes:
                raise DomainError(
                    "PAYLOAD_TOO_LARGE",
                    "Размер файла превышает допустимый лимит",
                    413,
                    {"limit_bytes": self._max_bytes},
                )
            if cmd.kind == WorkoutKind.GYM:
                raise validation_error("kind", "Импорт тренировок зала не поддерживается")
            external_id = hashlib.sha256(cmd.content).hexdigest()

            existing = await self._workouts.get_by_external_id(
                user_id,
                source,
                external_id,
            )
            if existing is not None:
                existing_track = await self._workouts.get_track(existing.id)
                warnings = _warnings_for_track(existing_track) if existing_track is not None else ()
                self._logger.info(
                    "import_workout.completed",
                    user_id=str(user_id),
                    workout_id=str(existing.id),
                    kind=existing.kind.value,
                    already_imported=True,
                    warnings_count=len(warnings),
                )
                return WorkoutImportResultDTO(
                    workout=_workout_to_dto(existing),
                    track=_track_to_dto(existing_track) if existing_track else None,
                    already_imported=True,
                    warnings=warnings,
                )

            try:
                # INV-G04: разбор файла (CPU/XML/FIT) выносится из event loop.
                parsed = await asyncio.to_thread(
                    self._parser.parse,
                    cmd.file_name,
                    cmd.content,
                    kind_override=cmd.kind,
                )
            except DomainError as exc:
                self._logger.warning(
                    "import_workout.rejected",
                    user_id=str(user_id),
                    file_format=file_format,
                    error_code=exc.error_code,
                )
                raise

            started_at = require_utc(parsed.started_at, "started_at")
            if started_at > now_utc():
                raise _invalid_import("future_start")
            if parsed.kind == WorkoutKind.GYM:
                raise _invalid_import("unsupported_kind")
            if (
                not math.isfinite(parsed.distance_km)
                or parsed.distance_km <= 0
                or parsed.duration_minutes <= 0
            ):
                raise _invalid_import("no_summary")
            for heart_rate in (parsed.average_heart_rate, parsed.max_heart_rate):
                if heart_rate is not None and not 30 <= heart_rate <= 250:
                    raise _invalid_import("invalid_heart_rate")

            now = now_utc()
            workout_id = uuid4()
            title = (
                sanitize_optional(cmd.title, 150)
                or sanitize_optional(parsed.title, 150)
                or _title_from_file(cmd.file_name)
                or "Тренировка"
            )
            workout = Workout(
                id=workout_id,
                user_id=user_id,
                kind=parsed.kind,
                started_at=started_at,
                duration_minutes=parsed.duration_minutes,
                calories=parsed.calories,
                distance_km=parsed.distance_km,
                total_volume_kg=None,
                details={},
                notes=None,
                created_at=now,
                updated_at=now,
                title=title,
                source=source,
                external_id=external_id,
                imported_at=now,
                moving_time_seconds=parsed.moving_time_seconds,
                average_heart_rate=parsed.average_heart_rate,
                max_heart_rate=parsed.max_heart_rate,
                elevation_gain_m=parsed.elevation_gain_m,
                average_speed_kmh=parsed.average_speed_kmh,
                max_speed_kmh=parsed.max_speed_kmh,
            )
            track = WorkoutTrack(
                workout_id=workout_id,
                route=parsed.track.route,
                samples=parsed.track.samples,
                splits=[
                    WorkoutSplit(
                        index=split.index,
                        distance_km=split.distance_km,
                        duration_seconds=split.duration_seconds,
                        pace_seconds_per_km=split.pace_seconds_per_km,
                        average_heart_rate=split.average_heart_rate,
                    )
                    for split in parsed.track.splits
                ],
                has_gps=parsed.track.has_gps,
                point_count=parsed.track.point_count,
                file_name=_base_name(cmd.file_name)[:255] or None,
                created_at=now,
            )
            async with self._uow.transaction():
                await self._workouts.add(workout, track)
            result = WorkoutImportResultDTO(
                workout=_workout_to_dto(workout),
                track=_track_to_dto(track),
                already_imported=False,
                warnings=parsed.track.warnings,
            )
        self._logger.info(
            "import_workout.completed",
            user_id=str(user_id),
            workout_id=str(workout_id),
            kind=workout.kind.value,
            already_imported=False,
            warnings_count=len(result.warnings),
        )
        return result

    def _resolve_source(self, file_name: str) -> WorkoutSource:
        extension = _extension(file_name)
        source = _SOURCE_BY_EXTENSION.get(extension)
        if source is None:
            raise DomainError(
                "WORKOUT_IMPORT_UNSUPPORTED_FORMAT",
                "Формат файла тренировки не поддерживается",
                422,
                {"field": "file"},
            )
        return source
