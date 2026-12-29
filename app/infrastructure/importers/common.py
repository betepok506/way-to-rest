# Общая обработка файлов тренировок: метрики, сплиты, прореживание.

import math
from dataclasses import dataclass
from datetime import UTC, datetime

from app.application.dtos import ParsedTrackDTO, ParsedWorkoutDTO, WorkoutSplitDTO
from app.core.exceptions import DomainError
from app.domain.entities import WorkoutKind

MAX_SOURCE_POINTS = 200_000
MAX_TRACK_POINTS = 5_000
MIN_MOVING_SPEED_MPS = 0.3
MAX_PLAUSIBLE_SPEED_MPS = 50.0
ELEVATION_THRESHOLD_M = 2.0
MIN_HEART_RATE = 30
MAX_HEART_RATE = 250


def unsupported_format() -> DomainError:
    return DomainError(
        "WORKOUT_IMPORT_UNSUPPORTED_FORMAT",
        "Формат файла тренировки не поддерживается",
        422,
        {"field": "file"},
    )


def invalid_file(reason: str) -> DomainError:
    return DomainError(
        "WORKOUT_IMPORT_INVALID_FILE",
        "Не удалось прочитать файл тренировки",
        422,
        {"field": "file", "reason": reason},
    )


@dataclass(slots=True)
class RawSample:
    """Одна точка активности до расчёта сводки."""

    time: datetime | None = None
    lat: float | None = None
    lon: float | None = None
    elevation_m: float | None = None
    distance_m: float | None = None
    heart_rate: int | None = None
    speed_mps: float | None = None
    cadence: float | None = None
    power_w: float | None = None


def to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _is_finite(value: float | None) -> bool:
    return value is not None and math.isfinite(value)


def _valid_coord(lat: float | None, lon: float | None) -> bool:
    if lat is None or lon is None or not math.isfinite(lat) or not math.isfinite(lon):
        return False
    if abs(lat) > 90 or abs(lon) > 180:
        return False
    return not (lat == 0 and lon == 0)


def is_valid_coordinate(lat: float | None, lon: float | None) -> bool:
    return _valid_coord(lat, lon)


def _clean_heart_rate(value: int | None) -> int | None:
    if value is None or not MIN_HEART_RATE <= value <= MAX_HEART_RATE:
        return None
    return value


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(min(1.0, a)))


def _time_key(sample: RawSample) -> float:
    assert sample.time is not None
    return to_utc(sample.time).timestamp()


def _route_points(samples: list[RawSample]) -> list[list[float]]:
    route: list[list[float]] = []
    previous: tuple[float, float, float] | None = None
    for sample in samples:
        if sample.time is None or not _valid_coord(sample.lat, sample.lon):
            continue
        assert sample.lat is not None and sample.lon is not None
        current = (sample.lat, sample.lon, to_utc(sample.time).timestamp())
        if previous is not None:
            meters = haversine_m(previous[0], previous[1], current[0], current[1])
            seconds = current[2] - previous[2]
            if seconds > 0 and meters / seconds > MAX_PLAUSIBLE_SPEED_MPS:
                continue
        route.append([round(current[0], 6), round(current[1], 6)])
        previous = current
    return route


def _distance_series(samples: list[RawSample]) -> list[float | None]:
    series: list[float | None] = []
    cumulative = 0.0
    previous_coord: tuple[float, float, float] | None = None
    for sample in samples:
        if (
            _is_finite(sample.distance_m)
            and sample.distance_m is not None
            and sample.distance_m >= 0
        ):
            cumulative = sample.distance_m
            series.append(cumulative)
            if sample.time is not None and _valid_coord(sample.lat, sample.lon):
                assert sample.lat is not None and sample.lon is not None
                previous_coord = (sample.lat, sample.lon, to_utc(sample.time).timestamp())
            continue
        if sample.time is not None and _valid_coord(sample.lat, sample.lon):
            assert sample.lat is not None and sample.lon is not None
            timestamp = to_utc(sample.time).timestamp()
            if previous_coord is not None:
                meters = haversine_m(
                    previous_coord[0],
                    previous_coord[1],
                    sample.lat,
                    sample.lon,
                )
                seconds = timestamp - previous_coord[2]
                if seconds > 0 and meters / seconds > MAX_PLAUSIBLE_SPEED_MPS:
                    series.append(None)
                    continue
                cumulative += meters
            previous_coord = (sample.lat, sample.lon, timestamp)
            series.append(cumulative)
            continue
        series.append(None)
    return series


def _elevation_gain(elevations: list[float]) -> float | None:
    if not elevations:
        return None
    gain = 0.0
    reference = elevations[0]
    for value in elevations:
        if value < reference:
            reference = value
        elif value - reference >= ELEVATION_THRESHOLD_M:
            gain += value - reference
            reference = value
    return round(gain, 1)


def _moving_time(
    timed: list[RawSample],
    times: list[float],
    distances: list[float | None],
    fallback_seconds: float,
) -> int:
    moving = 0.0
    for index in range(1, len(timed)):
        delta = times[index] - times[index - 1]
        if delta <= 0:
            continue
        speed: float | None = None
        previous_distance = distances[index - 1]
        current_distance = distances[index]
        if previous_distance is not None and current_distance is not None:
            speed = (current_distance - previous_distance) / delta
        if speed is None:
            sample_speed = timed[index].speed_mps
            if _is_finite(sample_speed) and sample_speed is not None:
                speed = sample_speed
        if speed is None or speed > MIN_MOVING_SPEED_MPS:
            moving += delta
    if moving <= 0:
        moving = fallback_seconds
    return int(round(moving))


def _speed_channel(
    timed: list[RawSample],
    times: list[float],
    distances: list[float | None],
) -> list[float | None]:
    explicit = [
        round(sample.speed_mps, 3)
        if _is_finite(sample.speed_mps) and sample.speed_mps is not None
        else None
        for sample in timed
    ]
    if any(value is not None for value in explicit):
        return explicit
    derived: list[float | None] = []
    for index in range(len(timed)):
        if index == 0:
            derived.append(None)
            continue
        delta = times[index] - times[index - 1]
        previous_distance = distances[index - 1]
        current_distance = distances[index]
        if delta > 0 and previous_distance is not None and current_distance is not None:
            derived.append(round((current_distance - previous_distance) / delta, 3))
        else:
            derived.append(None)
    return derived


def _max_speed_kmh(
    points: list[tuple[float, float]],
    explicit_mps: float | None,
) -> float | None:
    if _is_finite(explicit_mps) and explicit_mps is not None and explicit_mps > 0:
        return round(explicit_mps * 3.6, 2)
    if len(points) < 2:
        return None
    best = 0.0
    end = 1
    for start in range(len(points) - 1):
        end = max(end, start + 1)
        while end < len(points) and points[end][0] - points[start][0] < 10:
            end += 1
        if end < len(points):
            span = points[end][0] - points[start][0]
            if span > 0:
                best = max(best, (points[end][1] - points[start][1]) / span)
        delta = points[start + 1][0] - points[start][0]
        if delta > 0:
            best = max(best, (points[start + 1][1] - points[start][1]) / delta)
    return round(best * 3.6, 2) if best > 0 else None


def _build_splits(
    timed: list[RawSample],
    times: list[float],
    timed_distances: list[float | None],
) -> list[WorkoutSplitDTO]:
    points: list[tuple[float, float]] = []
    for index, distance in enumerate(timed_distances):
        if distance is None:
            continue
        if points and distance < points[-1][1]:
            continue
        points.append((times[index] - times[0], distance))
    if len(points) < 2 or points[-1][1] <= 0:
        return []
    total = points[-1][1]
    boundaries: list[float] = []
    boundary = 1000.0
    while boundary < total:
        for index in range(1, len(points)):
            prev_time, prev_distance = points[index - 1]
            curr_time, curr_distance = points[index]
            if prev_distance <= boundary <= curr_distance and curr_distance > prev_distance:
                fraction = (boundary - prev_distance) / (curr_distance - prev_distance)
                boundaries.append(prev_time + fraction * (curr_time - prev_time))
                break
        boundary += 1000.0
    splits: list[WorkoutSplitDTO] = []
    count = int(math.ceil(total / 1000.0))
    for index in range(count):
        start_distance = index * 1000.0
        end_distance = min((index + 1) * 1000.0, total)
        start_time = 0.0 if index == 0 else boundaries[index - 1]
        end_time = boundaries[index] if index < len(boundaries) else points[-1][0]
        duration = max(0.0, end_time - start_time)
        segment: list[int] = []
        for j, distance in enumerate(timed_distances):
            if distance is None:
                continue
            if not (start_distance < distance <= end_distance or (index == 0 and distance == 0)):
                continue
            heart_rate = _clean_heart_rate(timed[j].heart_rate)
            if heart_rate is not None:
                segment.append(heart_rate)
        average_heart_rate = int(round(sum(segment) / len(segment))) if segment else None
        distance_km = round((end_distance - start_distance) / 1000.0, 3)
        pace = round(duration / distance_km, 1) if distance_km > 0 and duration > 0 else None
        splits.append(
            WorkoutSplitDTO(
                index=index + 1,
                distance_km=distance_km,
                duration_seconds=int(round(duration)),
                pace_seconds_per_km=pace,
                average_heart_rate=average_heart_rate,
            )
        )
    return splits


def _downsample_indices(count: int, limit: int) -> list[int]:
    if count <= limit:
        return list(range(count))
    if limit <= 1:
        return [count - 1]
    return sorted({round(i * (count - 1) / (limit - 1)) for i in range(limit)})


def build_parsed_workout(
    *,
    samples: list[RawSample],
    kind: WorkoutKind,
    title: str | None,
    calories: int | None,
    explicit_started_at: datetime | None = None,
    explicit_duration_seconds: float | None = None,
    explicit_distance_m: float | None = None,
    explicit_moving_time_seconds: int | None = None,
    explicit_elevation_gain_m: float | None = None,
    explicit_average_heart_rate: int | None = None,
    explicit_max_heart_rate: int | None = None,
    explicit_max_speed_mps: float | None = None,
) -> ParsedWorkoutDTO:
    """Считает сводку и трек из нормализованных точек файла."""
    if not samples:
        raise invalid_file("no_points")
    if len(samples) > MAX_SOURCE_POINTS:
        raise invalid_file("too_many_points")
    timed = [sample for sample in samples if sample.time is not None]
    if not timed:
        raise invalid_file("no_time")
    timed.sort(key=_time_key)
    times = [_time_key(sample) for sample in timed]
    if explicit_started_at is not None:
        started_at = to_utc(explicit_started_at)
    else:
        first_time = timed[0].time
        assert first_time is not None
        started_at = to_utc(first_time)
    duration_seconds = (
        explicit_duration_seconds
        if explicit_duration_seconds is not None and explicit_duration_seconds > 0
        else times[-1] - times[0]
    )
    if duration_seconds <= 0:
        raise invalid_file("no_duration")

    timed_distances = _distance_series(timed)
    explicit_distance = (
        explicit_distance_m
        if _is_finite(explicit_distance_m)
        and explicit_distance_m is not None
        and explicit_distance_m > 0
        else None
    )
    known_distances = [distance for distance in timed_distances if distance is not None]
    distance_m = (
        explicit_distance
        if explicit_distance is not None
        else (known_distances[-1] if known_distances else 0.0)
    )
    if distance_m <= 0:
        raise invalid_file("no_distance")
    distance_km = round(distance_m / 1000.0, 3)
    if distance_km <= 0:
        raise invalid_file("no_distance")

    moving_seconds = (
        explicit_moving_time_seconds
        if explicit_moving_time_seconds is not None and explicit_moving_time_seconds > 0
        else _moving_time(timed, times, timed_distances, duration_seconds)
    )
    moving_seconds = max(1, min(moving_seconds, int(round(duration_seconds))))
    average_speed_kmh = round(distance_km / (moving_seconds / 3600.0), 2)

    heart_rates = [
        heart_rate
        for heart_rate in (_clean_heart_rate(sample.heart_rate) for sample in timed)
        if heart_rate is not None
    ]
    average_heart_rate = (
        _clean_heart_rate(explicit_average_heart_rate)
        if explicit_average_heart_rate is not None
        else (int(round(sum(heart_rates) / len(heart_rates))) if heart_rates else None)
    )
    max_heart_rate = (
        _clean_heart_rate(explicit_max_heart_rate)
        if explicit_max_heart_rate is not None
        else (max(heart_rates) if heart_rates else None)
    )

    elevations = [
        sample.elevation_m
        for sample in timed
        if _is_finite(sample.elevation_m) and sample.elevation_m is not None
    ]
    elevation_gain = (
        round(explicit_elevation_gain_m, 1)
        if explicit_elevation_gain_m is not None
        and _is_finite(explicit_elevation_gain_m)
        and explicit_elevation_gain_m >= 0
        else _elevation_gain(elevations)
    )

    route = _route_points(timed)
    points = [
        (times[index] - times[0], distance)
        for index, distance in enumerate(timed_distances)
        if distance is not None
    ]
    max_speed_kmh = _max_speed_kmh(points, explicit_max_speed_mps)
    splits = _build_splits(timed, times, timed_distances)

    speed_channel = _speed_channel(timed, times, timed_distances)
    channels: dict[str, list[float | int | None]] = {
        "time_s": [int(round(value - times[0])) for value in times],
    }
    optional_channels: dict[str, list[float | int | None]] = {
        "distance_m": list(timed_distances),
        "elevation_m": [
            round(sample.elevation_m, 1)
            if _is_finite(sample.elevation_m) and sample.elevation_m is not None
            else None
            for sample in timed
        ],
        "heart_rate": [_clean_heart_rate(sample.heart_rate) for sample in timed],
        "speed_mps": speed_channel,
        "cadence": [sample.cadence for sample in timed],
        "power_w": [sample.power_w for sample in timed],
    }
    for name, values in optional_channels.items():
        if any(value is not None for value in values):
            channels[name] = values

    warnings: list[str] = []
    sample_indices = _downsample_indices(len(times), MAX_TRACK_POINTS)
    if len(sample_indices) < len(times):
        warnings.append("TRACK_DOWNSAMPLED")
    stored_channels = {
        name: [values[index] for index in sample_indices] for name, values in channels.items()
    }
    route_indices = _downsample_indices(len(route), MAX_TRACK_POINTS)
    stored_route = [route[index] for index in route_indices]
    if len(stored_route) < len(route):
        warnings.append("TRACK_DOWNSAMPLED")
    warnings = sorted(set(warnings))
    if not stored_route:
        warnings.append("NO_GPS")
        warnings = sorted(set(warnings))

    track = ParsedTrackDTO(
        route=stored_route,
        samples=stored_channels,
        splits=splits,
        has_gps=bool(stored_route),
        point_count=len(samples),
        warnings=tuple(warnings),
    )
    return ParsedWorkoutDTO(
        kind=kind,
        title=title,
        started_at=started_at,
        duration_minutes=max(1, int(math.ceil(duration_seconds / 60.0))),
        moving_time_seconds=moving_seconds,
        calories=calories,
        distance_km=distance_km,
        elevation_gain_m=elevation_gain,
        average_heart_rate=average_heart_rate,
        max_heart_rate=max_heart_rate,
        average_speed_kmh=average_speed_kmh,
        max_speed_kmh=max_speed_kmh,
        track=track,
    )
