"""Разбор Training Center Database (TCX)."""

import math
from datetime import UTC, datetime
from xml.etree.ElementTree import Element, ParseError

from defusedxml import ElementTree as DefusedElementTree
from defusedxml.common import DefusedXmlException

from app.application.dtos import ParsedWorkoutDTO
from app.domain.entities import WorkoutKind
from app.infrastructure.importers.common import (
    RawSample,
    build_parsed_workout,
    invalid_file,
)

_TCX_KIND_BY_SPORT = {
    "running": WorkoutKind.RUNNING,
    "biking": WorkoutKind.CYCLING,
    "cycling": WorkoutKind.CYCLING,
    "swimming": WorkoutKind.SWIMMING,
    "walking": WorkoutKind.WALKING,
    "hiking": WorkoutKind.HIKING,
    "other": WorkoutKind.OTHER,
}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(element: Element) -> str | None:
    value = element.text
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _child(element: Element | None, name: str) -> Element | None:
    if element is None:
        return None
    for child in element:
        if _local(child.tag) == name:
            return child
    return None


def _child_text(element: Element | None, *names: str) -> str | None:
    if element is None:
        return None
    for child in element:
        if _local(child.tag) in names:
            value = _text(child)
            if value is not None:
                return value
    return None


def _descendant_text(element: Element, name: str) -> str | None:
    for child in element.iter():
        if _local(child.tag) == name:
            value = _text(child)
            if value is not None:
                return value
    return None


def _optional_float(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        parsed = float(value)
    except ValueError:
        return None
    return parsed if math.isfinite(parsed) else None


def _optional_int(value: str | None) -> int | None:
    parsed = _optional_float(value)
    if parsed is None:
        return None
    return int(round(parsed))


def _parse_time(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _heart_rate(element: Element | None) -> int | None:
    if element is None:
        return None
    return _optional_int(_descendant_text(element, "Value"))


def parse_tcx(
    content: bytes,
    *,
    kind_override: WorkoutKind | None,
) -> ParsedWorkoutDTO:
    """Разбирает первую активность TCX."""
    if not content:
        raise invalid_file("empty_file")
    try:
        root = DefusedElementTree.fromstring(content)
    except (ParseError, DefusedXmlException) as exc:
        raise invalid_file("invalid_xml") from exc

    activity = next(
        (element for element in root.iter() if _local(element.tag) == "Activity"),
        None,
    )
    if activity is None:
        raise invalid_file("no_activity")

    laps = [element for element in activity.iter() if _local(element.tag) == "Lap"]
    total_distance = 0.0
    total_time = 0.0
    total_calories = 0.0
    max_speed: float | None = None
    average_hr: int | None = None
    average_hr_weight = 0.0
    max_hr: int | None = None
    for lap in laps:
        lap_distance = _optional_float(_child_text(lap, "DistanceMeters")) or 0.0
        lap_time = _optional_float(_child_text(lap, "TotalTimeSeconds")) or 0.0
        lap_calories = _optional_float(_child_text(lap, "Calories")) or 0.0
        total_distance += lap_distance
        total_time += lap_time
        total_calories += lap_calories
        lap_speed = _optional_float(_child_text(lap, "MaximumSpeed"))
        if lap_speed is not None and lap_speed > 0:
            max_speed = lap_speed if max_speed is None else max(max_speed, lap_speed)
        lap_average = _heart_rate(_child(lap, "AverageHeartRateBpm"))
        if lap_average is not None and lap_time > 0:
            average_hr_weight += lap_average * lap_time
            if average_hr is None:
                average_hr = 0
        lap_max = _heart_rate(_child(lap, "MaximumHeartRateBpm"))
        if lap_max is not None:
            max_hr = lap_max if max_hr is None else max(max_hr, lap_max)

    if average_hr is not None and total_time > 0:
        average_hr = int(round(average_hr_weight / total_time))

    start = _parse_time(_child_text(activity, "Id"))
    if start is None and laps:
        start = _parse_time(laps[0].get("StartTime"))

    samples: list[RawSample] = []
    for trackpoint in (
        element for element in activity.iter() if _local(element.tag) == "Trackpoint"
    ):
        position = _child(trackpoint, "Position")
        heart_rate_element = _child(trackpoint, "HeartRateBpm")
        cadence = _optional_float(_child_text(trackpoint, "Cadence"))
        if cadence is None:
            cadence = _optional_float(_descendant_text(trackpoint, "RunCadence"))
        samples.append(
            RawSample(
                time=_parse_time(_child_text(trackpoint, "Time")),
                lat=_optional_float(_child_text(position, "LatitudeDegrees")),
                lon=_optional_float(_child_text(position, "LongitudeDegrees")),
                elevation_m=_optional_float(_child_text(trackpoint, "AltitudeMeters")),
                distance_m=_optional_float(_child_text(trackpoint, "DistanceMeters")),
                heart_rate=_heart_rate(heart_rate_element),
                speed_mps=_optional_float(_descendant_text(trackpoint, "Speed")),
                cadence=cadence,
                power_w=_optional_float(_descendant_text(trackpoint, "Watts")),
            )
        )
    if not samples:
        raise invalid_file("no_points")

    kind = kind_override
    if kind is None:
        sport = (activity.get("Sport") or "").strip().lower()
        kind = _TCX_KIND_BY_SPORT.get(sport, WorkoutKind.OTHER)
    return build_parsed_workout(
        samples=samples,
        kind=kind,
        title=None,
        calories=int(round(total_calories)) if total_calories > 0 else None,
        explicit_started_at=start,
        explicit_duration_seconds=total_time if total_time > 0 else None,
        explicit_distance_m=total_distance if total_distance > 0 else None,
        explicit_average_heart_rate=average_hr,
        explicit_max_heart_rate=max_hr,
        explicit_max_speed_mps=max_speed,
    )
