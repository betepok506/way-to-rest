# RFC-008: Дата/время — всегда UTC.

from datetime import UTC, datetime


def now_utc() -> datetime:
    """Текущее время в UTC. Используй ВЕЗДЕ вместо datetime.now()."""
    return datetime.now(UTC)


def parse_iso(value: str) -> datetime:
    """Парсит ISO 8601 в UTC datetime."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.astimezone(UTC)
