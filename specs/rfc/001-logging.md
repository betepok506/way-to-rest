# RFC-001: Структурированное логирование и контекст

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/infrastructure/logging.py`
- **Зависимости:** RFC-002 (Трассировка)

## Контекст
Логи должны быть машиночитаемыми в production (JSON) и удобными для разработчика локально (Console). Они обязаны автоматически коррелировать с трейсами OpenTelemetry без ручного пробрасывания `trace_id`.

## Ключевые решения
1. Используется единая точка инициализации `configure_logging()`, вызываемая один раз при старте.
2. Формат вывода определяется автоматически: `json` для `environment="production"`, `console` с цветами для остальных.
3. Контекст запроса (`request_id`, `user_id`) управляется через `structlog.contextvars` и контекстный менеджер `request_context()`.
4. Ключи `service`, `environment`, `trace_id`, `span_id` зарезервированы (`_RESERVED_KEYS`) и не могут быть перезаписаны извне.
5. Интеграция со stdlib logging (uvicorn, httpx) через `ProcessorFormatter` с `foreign_pre_chain`.

## Инварианты (INV)
- **INV-001-01:** В коде запрещен `print()`. Только `get_logger(__name__)`.
- **INV-001-02:** Если активен OTEL-спан, каждый лог обязан содержать `trace_id` и `span_id` (обеспечивается процессором `_add_trace_context`).
- **INV-001-03:** Контекст запроса (`request_context`) должен быть очищен после завершения обработки запроса (гарантируется `finally` в middleware).
- **INV-001-04:** Секреты и PII не должны попадать в логи (валидируется на уровне code review или статического анализа).

## Пример использования
```python
from app.infrastructure.logging import get_logger, request_context

logger = get_logger(__name__)

async def handle_request(req_id: str, user_id: str):
    with request_context(request_id=req_id, user_id=user_id):
        logger.info("request.started")
        # ... бизнес-логика ...
        logger.info("request.finished", duration_ms=150)
```
