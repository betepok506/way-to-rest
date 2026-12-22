# RFC-013-03: sanitize всех пользовательских строк перед сохранением в БД.

import re

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def sanitize_string(value: str, max_length: int = 1000) -> str:
    """Удаляет control-символы, обрезает пробелы и ограничивает длину."""
    return _CONTROL_CHARS.sub("", value).strip()[:max_length]
