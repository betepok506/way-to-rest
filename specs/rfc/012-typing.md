# RFC-012: Типизация и линтеры

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `pyproject.toml`, `app/`, `tests/`
- **Зависимости:** RFC-003 (FastAPI), RFC-011 (Тестирование)

## 1. Стек
- **mypy** — строгая проверка типов (`strict = true`)
- **ruff** — линтер + форматтер (заменяет flake8, black, isort)
- **pyright** — альтернатива mypy (опционально)

## 2. Конфигурация (`pyproject.toml`)
```toml
[tool.mypy]
strict = true
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = true

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "W", "UP", "B", "A", "C4", "RET", "SIM"]
ignore = ["E501"]  # Длина строки контролируется форматтером
```

## 3. Правила типизации
```python
# ✅ Правильно
def get_user(user_id: str) -> User | None:
    ...

# ❌ Неправильно
def get_user(user_id):  # Нет типа
    ...

def get_user(user_id: Any) -> Any:  # Слишком широко
    ...
```

## 4. Инварианты
- **INV-12-01:** Все публичные функции обязаны иметь type hints (аргументы + return).
- **INV-12-02:** Запрещен `Any` там, где можно указать конкретный тип.
- **INV-12-03:** `mypy --strict` проходит без ошибок в CI.
- **INV-12-04:** `ruff check` и `ruff format --check` проходят без ошибок в CI.
- **INV-12-05:** Все импорты отсортированы через `ruff` (isort).
- **INV-12-06:** Длина строки не более 100 символов.
