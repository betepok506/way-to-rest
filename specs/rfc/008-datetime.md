# RFC-008: Дата и время (всегда UTC)

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/core/time.py`

## 1. Правила
- В БД хранятся ТОЛЬКО `TIMESTAMP WITH TIME ZONE` (Postgres) или `datetime.timezone.utc`.
- В коде используется ТОЛЬКО `datetime.now(UTC)` (или `now_utc()` из `app/core/time.py`).
- Naive datetime (без таймзоны) ЗАПРЕЩЕНЫ.
- При сериализации в JSON — ISO 8601 с `Z` на конце: `"2026-11-15T12:00:00Z"`.

## 2. Утилиты (`app/core/time.py`)
```python
from datetime import UTC, datetime

def now_utc() -> datetime:
    """Текущее время в UTC. Используй ВЕЗДЕ вместо datetime.now()."""
    return datetime.now(UTC)

def parse_iso(value: str) -> datetime:
    """Парсит ISO 8601 в UTC datetime."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.astimezone(UTC)
```

## 3. Pydantic-схемы
```python
from pydantic import BaseModel, Field
from datetime import datetime

class UserResponse(BaseModel):
    created_at: datetime = Field(..., json_schema_extra={"example": "2026-11-15T12:00:00Z"})
```

## 4. Инварианты
- **INV-08-01:** Запрещен `datetime.now()` без `timezone.utc`.
- **INV-08-02:** Запрещен `time.time()` для бизнес-логики (только для метрик).
- **INV-08-03:** Все колонки с датой в БД — `TIMESTAMP WITH TIME ZONE`.
- **INV-08-04:** При сравнении datetime обе стороны должны быть в UTC.
