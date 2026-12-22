# Общие Pydantic-преобразователи для новых схем API v2.

from datetime import UTC, datetime
from uuid import UUID


def prepare_uuid(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return UUID(value)
        except ValueError as exc:
            raise ValueError("Некорректный UUID") from exc
    return value


def prepare_datetime(value: object) -> object:
    if value is None:
        return None
    parsed = value
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Некорректная дата и время") from exc
    if isinstance(parsed, datetime):
        if parsed.tzinfo is None:
            raise ValueError("Дата и время должны содержать часовой пояс")
        return parsed.astimezone(UTC)
    return parsed
