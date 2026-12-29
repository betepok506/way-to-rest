"""Разбор FIT-файлов через fitdecode."""

import io
import math
from datetime import UTC, datetime

import fitdecode

from app.application.dtos import ParsedWorkoutDTO
from app.domain.entities import WorkoutKind
from app.infrastructure.importers.common import (
    RawSample,
    build_parsed_workout,
    invalid_file,
)

_FIT_KIND_BY_SPORT = {
    "running": WorkoutKind.RUNNING,
    "cycling": WorkoutKind.CYCLING,
    "swimming": WorkoutKind.SWIMMING,
    "walking": WorkoutKind.WALKING,
    "hiking": WorkoutKind.HIKING,
}
_SEMICIRCLES_PER_DEGREE = 1 << 31


def _value(frame: fitdecode.FitDataMessage, name: str) -> object:
    try:
        return frame.get_value(name)
    except KeyError:
        return None


def _number(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        parsed = float(value)
        return parsed if math.isfinite(parsed) else None
    return None


def _integer(value: object) -> int | None:
    parsed = _number(value)
    return int(round(parsed)) if parsed is not None else None


def _time(value: object) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _coordinates(latitude: object, longitude: object) -> tuple[float | None, float | None]:
    lat_value = _number(latitude)
    lon_value = _number(longitude)
    if lat_value is None or lon_value is None:
        return None, None
    return (
        lat_value * 180.0 / _SEMICIRCLES_PER_DEGREE,
        lon_value * 180.0 / _SEMICIRCLES_PER_DEGREE,
    )


def parse_fit(
    content: bytes,
    *,
    kind_override: WorkoutKind | None,
) -> ParsedWorkoutDTO:
    """Разбирает FIT-активность."""
    if not content:
        raise invalid_file("empty_file")
    records: list[RawSample] = []
    sessions: list[fitdecode.FitDataMessage] = []
    laps: list[fitdecode.FitDataMessage] = []
    file_type: str | None = None
    try:
        with fitdecode.FitReader(
            io.BytesIO(content),
            check_crc=fitdecode.CrcCheck.DISABLED,
        ) as reader:
            for frame in reader:
                if not isinstance(frame, fitdecode.FitDataMessage):
                    continue
                if frame.name == "file_id":
                    raw_type = _value(frame, "type")
                    if raw_type is not None:
                        file_type = str(raw_type).lower()
                elif frame.name == "record":
                    latitude, longitude = _coordinates(
                        _value(frame, "position_lat"),
                        _value(frame, "position_long"),
                    )
                    elevation = _number(_value(frame, "enhanced_altitude"))
                    if elevation is None:
                        elevation = _number(_value(frame, "altitude"))
                    speed = _number(_value(frame, "enhanced_speed"))
                    if speed is None:
                        speed = _number(_value(frame, "speed"))
                    records.append(
                        RawSample(
                            time=_time(_value(frame, "timestamp")),
                            lat=latitude,
                            lon=longitude,
                            elevation_m=elevation,
                            distance_m=_number(_value(frame, "distance")),
                            heart_rate=_integer(_value(frame, "heart_rate")),
                            speed_mps=speed,
                            cadence=_number(_value(frame, "cadence")),
                            power_w=_number(_value(frame, "power")),
                        )
                    )
                elif frame.name == "session":
                    sessions.append(frame)
                elif frame.name == "lap":
                    laps.append(frame)
    except fitdecode.FitError as exc:
        raise invalid_file("invalid_fit") from exc

    if file_type is not None and file_type != "activity":
        raise invalid_file("not_activity")
    if not records:
        raise invalid_file("no_points")

    session = sessions[0] if sessions else None
    started_at: datetime | None = None
    duration_seconds: float | None = None
    distance_m: float | None = None
    calories: int | None = None
    moving_seconds: int | None = None
    average_heart_rate: int | None = None
    max_heart_rate: int | None = None
    max_speed: float | None = None
    elevation_gain: float | None = None
    sport_value: object = None
    if session is not None:
        started_at = _time(_value(session, "start_time"))
        duration_seconds = _number(_value(session, "total_elapsed_time"))
        moving_seconds = _integer(_value(session, "total_timer_time"))
        distance_m = _number(_value(session, "total_distance"))
        calories = _integer(_value(session, "total_calories"))
        average_heart_rate = _integer(_value(session, "avg_heart_rate"))
        max_heart_rate = _integer(_value(session, "max_heart_rate"))
        max_speed = _number(_value(session, "enhanced_max_speed"))
        if max_speed is None:
            max_speed = _number(_value(session, "max_speed"))
        elevation_gain = _number(_value(session, "total_ascent"))
        sport_value = _value(session, "sport")
    elif laps:
        started_at = _time(_value(laps[0], "start_time"))
        lap_durations = [
            duration
            for duration in (_number(_value(lap, "total_elapsed_time")) for lap in laps)
            if duration is not None
        ]
        if lap_durations:
            duration_seconds = sum(lap_durations)
        lap_distances = [
            distance
            for distance in (_number(_value(lap, "total_distance")) for lap in laps)
            if distance is not None
        ]
        if lap_distances:
            distance_m = sum(lap_distances)
        lap_calories = [
            calories_value
            for calories_value in (_integer(_value(lap, "total_calories")) for lap in laps)
            if calories_value is not None
        ]
        if lap_calories:
            calories = sum(lap_calories)

    if kind_override is not None:
        kind = kind_override
    else:
        kind = _FIT_KIND_BY_SPORT.get(
            str(sport_value).lower() if sport_value is not None else "",
            WorkoutKind.OTHER,
        )
    return build_parsed_workout(
        samples=records,
        kind=kind,
        title=None,
        calories=calories if calories is not None and calories > 0 else None,
        explicit_started_at=started_at,
        explicit_duration_seconds=duration_seconds,
        explicit_distance_m=distance_m,
        explicit_moving_time_seconds=moving_seconds,
        explicit_elevation_gain_m=elevation_gain,
        explicit_average_heart_rate=average_heart_rate,
        explicit_max_heart_rate=max_heart_rate,
        explicit_max_speed_mps=max_speed,
    )
