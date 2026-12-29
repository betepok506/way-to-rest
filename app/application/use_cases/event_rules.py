"""FEAT-001: чистые правила событий и геофильтров.

Правила вынесены из use cases и presentation-схем, чтобы условные
проверки были в одном месте и не дублировались.
"""

from dataclasses import replace
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.application.dtos import EventDTO, EventFilters
from app.application.ports import SportTypeRepository
from app.application.use_cases.common import (
    require_utc,
    validation_error,
)
from app.core.exceptions import DomainError, InfraError
from app.core.validation import sanitize_string


def validate_time_zone(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = sanitize_string(value, 64)
    if not cleaned:
        raise DomainError(
            "INVALID_TIME_ZONE",
            "Некорректный часовой пояс",
            422,
            {"field": "time_zone"},
        )
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise DomainError(
            "INVALID_TIME_ZONE",
            "Некорректный часовой пояс",
            422,
            {"field": "time_zone"},
        ) from exc
    return cleaned


def validate_time_range(
    starts_at: datetime,
    ends_at: datetime,
    *,
    location: str = "body",
    start_field: str = "starts_at",
    end_field: str = "ends_at",
) -> None:
    if starts_at >= ends_at:
        raise validation_error(
            end_field,
            f"{end_field} должно быть больше {start_field}",
            location=location,
        )


def validate_max_participants(value: int | None) -> int | None:
    if value is not None and not 1 <= value <= 10000:
        raise validation_error("max_participants", "Допустимое значение: 1–10000")
    return value


def validate_latitude(value: float) -> float:
    if not -90 <= value <= 90:
        raise validation_error("latitude", "Допустимое значение: -90–90")
    return value


def validate_longitude(value: float) -> float:
    if not -180 <= value <= 180:
        raise validation_error("longitude", "Допустимое значение: -180–180")
    return value


async def ensure_active_sport_type(
    sport_types: SportTypeRepository,
    sport_type_id: UUID,
) -> None:
    sport_type = await sport_types.get_by_id(sport_type_id)
    if sport_type is None or not sport_type.is_active:
        raise DomainError(
            "SPORT_TYPE_NOT_FOUND",
            "Вид спорта не найден или отключён",
            404,
            {"field": "sport_type_id"},
        )


def validate_event_filters(filters: EventFilters) -> EventFilters:
    q = None
    if filters.q is not None:
        q = sanitize_string(filters.q, 100) or None

    time_from = (
        require_utc(filters.time_from, "time_from", location="query")
        if filters.time_from is not None
        else None
    )
    time_to = (
        require_utc(filters.time_to, "time_to", location="query")
        if filters.time_to is not None
        else None
    )
    if time_from is not None and time_to is not None:
        validate_time_range(
            time_from,
            time_to,
            location="query",
            start_field="time_from",
            end_field="time_to",
        )

    circle_values = (filters.latitude, filters.longitude, filters.radius_km)
    bbox_values = (
        filters.min_latitude,
        filters.min_longitude,
        filters.max_latitude,
        filters.max_longitude,
    )
    has_circle = any(value is not None for value in circle_values)
    has_bbox = any(value is not None for value in bbox_values)
    if has_circle and not all(value is not None for value in circle_values):
        raise validation_error(
            "latitude",
            "latitude, longitude и radius_km задаются вместе",
            location="query",
        )
    if has_bbox and not all(value is not None for value in bbox_values):
        raise validation_error(
            "min_latitude",
            "Границы bbox задаются вместе",
            location="query",
        )
    if has_circle and has_bbox:
        raise validation_error(
            "min_latitude",
            "Геофильтр circle и bbox нельзя задавать одновременно",
            location="query",
        )
    latitude = validate_latitude(filters.latitude) if filters.latitude is not None else None
    longitude = validate_longitude(filters.longitude) if filters.longitude is not None else None
    if filters.radius_km is not None and not 0.1 <= filters.radius_km <= 500:
        raise validation_error(
            "radius_km",
            "Допустимое значение: 0.1–500",
            location="query",
        )
    min_latitude = (
        validate_latitude(filters.min_latitude) if filters.min_latitude is not None else None
    )
    max_latitude = (
        validate_latitude(filters.max_latitude) if filters.max_latitude is not None else None
    )
    min_longitude = (
        validate_longitude(filters.min_longitude) if filters.min_longitude is not None else None
    )
    max_longitude = (
        validate_longitude(filters.max_longitude) if filters.max_longitude is not None else None
    )
    if min_latitude is not None and max_latitude is not None and min_latitude >= max_latitude:
        raise validation_error(
            "max_latitude",
            "max_latitude должен быть больше min_latitude",
            location="query",
        )
    if min_longitude is not None and max_longitude is not None and min_longitude >= max_longitude:
        raise validation_error(
            "max_longitude",
            "max_longitude должен быть больше min_longitude",
            location="query",
        )

    return replace(
        filters,
        q=q,
        time_from=time_from,
        time_to=time_to,
        latitude=latitude,
        longitude=longitude,
        min_latitude=min_latitude,
        min_longitude=min_longitude,
        max_latitude=max_latitude,
        max_longitude=max_longitude,
    )


def event_details_or_error(details: EventDTO | None) -> EventDTO:
    if details is None:
        raise InfraError(details={"event": "missing_after_write"})
    return details
