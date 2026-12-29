# FEAT-015: чистые правила расчёта рейтинга и выбора титула.

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.domain.entities import RatingSport, RatingTitle


def round_rating(base_points: Decimal, category_coefficient: Decimal) -> int:
    """Баллы пользователя: сумма базы × коэффициент категории, half-up."""
    value = (base_points * category_coefficient).quantize(
        Decimal("1"),
        rounding=ROUND_HALF_UP,
    )
    return int(value)


def resolve_title(
    titles: Sequence[RatingTitle],
    sport: RatingSport,
    rating: int,
) -> RatingTitle | None:
    """Титул с максимальным порогом, не превышающим рейтинг."""
    matching = [title for title in titles if title.sport == sport and title.min_points <= rating]
    if not matching:
        return None
    return max(matching, key=lambda title: title.min_points)


def daily_rating_series(
    daily_base: Mapping[date, Decimal],
    *,
    start_date: date,
    end_date: date,
    window_days: int,
    category_coefficient: Decimal,
) -> list[tuple[date, int]]:
    """Ежедневный рейтинг в скользящем окне на конец каждого дня.

    В `daily_base` должны быть данные минимум за
    `[start_date - (window_days - 1), end_date]`.
    """
    initial_start = start_date - timedelta(days=window_days - 1)
    window_base = sum(
        (
            daily_base.get(initial_start + timedelta(days=offset), Decimal("0"))
            for offset in range(window_days)
        ),
        Decimal("0"),
    )
    series: list[tuple[date, int]] = [(start_date, round_rating(window_base, category_coefficient))]
    current = start_date
    while current < end_date:
        current += timedelta(days=1)
        added = daily_base.get(current, Decimal("0"))
        removed = daily_base.get(current - timedelta(days=window_days), Decimal("0"))
        window_base = window_base + added - removed
        series.append((current, round_rating(window_base, category_coefficient)))
    return series
