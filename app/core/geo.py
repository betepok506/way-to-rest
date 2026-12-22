# FEAT-001: геофильтр и вычисление расстояния без внешних сервисов.

from dataclasses import dataclass
from math import asin, cos, degrees, radians, sin, sqrt

EARTH_RADIUS_KM = 6371.0088


@dataclass(frozen=True, slots=True)
class BoundingBox:
    min_latitude: float
    max_latitude: float
    longitude_ranges: tuple[tuple[float, float], ...]


def bounding_box(latitude: float, longitude: float, radius_km: float) -> BoundingBox:
    """Прямоугольник для префильтра. Диапазоны долготы могут пересекать ±180."""
    latitude_delta = degrees(radius_km / EARTH_RADIUS_KM)
    min_latitude = max(-90.0, latitude - latitude_delta)
    max_latitude = min(90.0, latitude + latitude_delta)

    cos_latitude = max(cos(radians(latitude)), 1e-6)
    longitude_delta = degrees(radius_km / (EARTH_RADIUS_KM * cos_latitude))
    if longitude_delta >= 180:
        return BoundingBox(
            min_latitude=min_latitude,
            max_latitude=max_latitude,
            longitude_ranges=((-180.0, 180.0),),
        )

    raw_min = longitude - longitude_delta
    raw_max = longitude + longitude_delta
    ranges: tuple[tuple[float, float], ...]
    if raw_min < -180:
        ranges = ((raw_min + 360, 180.0), (-180.0, raw_max))
    elif raw_max > 180:
        ranges = ((-180.0, raw_max - 360), (raw_min, 180.0))
    else:
        ranges = ((raw_min, raw_max),)
    return BoundingBox(
        min_latitude=min_latitude,
        max_latitude=max_latitude,
        longitude_ranges=ranges,
    )


def haversine_km(
    latitude_1: float,
    longitude_1: float,
    latitude_2: float,
    longitude_2: float,
) -> float:
    """Расстояние между точками WGS84 в километрах."""
    lat1 = radians(latitude_1)
    lat2 = radians(latitude_2)
    delta_lat = radians(latitude_2 - latitude_1)
    delta_lon = radians(longitude_2 - longitude_1)
    a = sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(min(1.0, a)))
