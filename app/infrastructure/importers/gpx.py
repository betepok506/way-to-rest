"""Разбор GPX 1.1 (экспорт Garmin/Strava/других сервисов)."""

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
    is_valid_coordinate,
)

_GPX_KIND_BY_TYPE = {
    "running": WorkoutKind.RUNNING,
    "run": WorkoutKind.RUNNING,
    "jogging": WorkoutKind.RUNNING,
    "cycling": WorkoutKind.CYCLING,
    "biking": WorkoutKind.CYCLING,
    "bike": WorkoutKind.CYCLING,
    "swimming": WorkoutKind.SWIMMING,
    "walking": WorkoutKind.WALKING,
    "hiking": WorkoutKind.HIKING,
}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(element: Element) -> str | None:
    value = element.text
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _first_text(element: Element, name: str) -> str | None:
    for child in element:
        if _local(child.tag) == name:
            return _text(child)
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


def parse_gpx(
    content: bytes,
    *,
    kind_override: WorkoutKind | None,
) -> ParsedWorkoutDTO:
    """Разбирает первый трек GPX."""
    if not content:
        raise invalid_file("empty_file")
    try:
        root = DefusedElementTree.fromstring(content)
    except (ParseError, DefusedXmlException) as exc:
        raise invalid_file("invalid_xml") from exc

    points = [element for element in root.iter() if _local(element.tag) == "trkpt"]
    if not points:
        raise invalid_file("no_points")

    name: str | None = None
    type_name: str | None = None
    for element in root.iter():
        local_name = _local(element.tag)
        if local_name == "name" and name is None:
            name = _text(element)
        if local_name == "type" and type_name is None:
            type_name = _text(element)

    samples: list[RawSample] = []
    for point in points:
        latitude = _optional_float(point.get("lat"))
        longitude = _optional_float(point.get("lon"))
        samples.append(
            RawSample(
                time=_parse_time(_first_text(point, "time")),
                lat=latitude,
                lon=longitude,
                elevation_m=_optional_float(_first_text(point, "ele")),
                heart_rate=_optional_int(_descendant_text(point, "hr")),
                cadence=_optional_float(_descendant_text(point, "cad")),
                speed_mps=_optional_float(_descendant_text(point, "speed")),
            )
        )
    if not any(is_valid_coordinate(sample.lat, sample.lon) for sample in samples):
        raise invalid_file("no_gps")

    kind = (
        kind_override
        if kind_override is not None
        else _GPX_KIND_BY_TYPE.get((type_name or "").strip().lower(), WorkoutKind.RUNNING)
    )
    return build_parsed_workout(
        samples=samples,
        kind=kind,
        title=name,
        calories=None,
    )
