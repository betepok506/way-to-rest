# Общие проверки use cases новых продуктовых этапов.

from datetime import UTC, datetime

from app.core.exceptions import DomainError
from app.core.validation import sanitize_string


def validation_error(
    field: str,
    message: str,
    *,
    location: str = "body",
) -> DomainError:
    return DomainError(
        "VALIDATION_ERROR",
        "Ошибка валидации данных",
        422,
        {"errors": [{"loc": [location, field], "msg": message}]},
    )


def sanitize_required(value: str, field: str, max_length: int) -> str:
    cleaned = sanitize_string(value, max_length)
    if not cleaned:
        raise validation_error(field, "Поле не должно быть пустым")
    return cleaned


def sanitize_optional(value: str | None, max_length: int) -> str | None:
    if value is None:
        return None
    cleaned = sanitize_string(value, max_length)
    return cleaned or None


def require_utc(value: datetime, field: str, *, location: str = "body") -> datetime:
    if value.tzinfo is None:
        raise validation_error(
            field,
            "Дата и время должны содержать часовой пояс",
            location=location,
        )
    return value.astimezone(UTC)


def validate_limit(limit: int) -> None:
    if not 1 <= limit <= 100:
        raise validation_error("limit", "Допустимое значение: 1–100", location="query")
