# RFC-011: Стратегия тестирования

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `tests/`, `tests/conftest.py`, `tests/factories.py`
- **Зависимости:** RFC-006 (БД), RFC-012 (Типизация)

## 1. Принцип
**Интеграционные тесты > Unit-тесты с моками.** Тестируем реальное поведение, а не изолированные функции.

## 2. Стек
- **pytest** + **pytest-asyncio** (для async тестов)
- **httpx.AsyncClient** (для тестирования API)
- **testcontainers** (Postgres; Redis — если появится в инфраструктуре)
- **factory_boy** (генерация тестовых данных)

## 3. Структура тестов
```text
tests/
├── integration/       # Интеграционные (API + БД + внешние сервисы)
│   ├── test_auth_api.py
│   ├── test_events_api.py
│   └── ...
├── e2e/              # End-to-end (полные сценарии)
│   └── test_user_flow.py
├── factories.py      # factory_boy-фабрики тестовых данных
└── conftest.py       # Фикстуры (Postgres, миграции, client)
```

## 4. Пример интеграционного теста
```python
# tests/integration/test_user_api.py
import pytest
from httpx import AsyncClient
from tests.factories import RegisterPayloadFactory

@pytest.mark.asyncio
async def test_register_user(client: AsyncClient) -> None:
    # Arrange
    payload = RegisterPayloadFactory()
    
    # Act
    response = await client.post("/api/v2/auth/register", json=payload)
    
    # Assert
    assert response.status_code == 201
    data = response.json()
    assert data["username"] == payload["username"]
    assert "id" in data
```

Отдельные архитектурные проверки — `tests/test_architecture.py` (направление импортов,
запреты `print`/`os.getenv`/`time.sleep`/`create_all`/`requests`, naive datetime),
проверка миграций — `tests/integration/test_migrations.py`.

## 5. Инварианты
- **INV-11-01:** Запрещены unit-тесты на моки для бизнес-логики. Только интеграционные.
- **INV-11-02:** Все API-тесты используют реальный `httpx.AsyncClient`, не `TestClient` (sync).
- **INV-11-03:** БД для тестов поднимается через `testcontainers` (Postgres в Docker).
- **INV-11-04:** Тестовые данные создаются через `factory_boy`, не хардкодятся.
- **INV-11-05:** Каждый тест изолирован: транзакция откатывается после теста.
- **INV-11-06:** Покрытие кода не менее 80% (проверяется в CI через `pytest-cov`).
