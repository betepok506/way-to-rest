# RFC-007: HTTP-клиенты для внешних сервисов

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/infrastructure/geocoding/nominatim.py`
- **Зависимости:** RFC-002 (Трассировка), RFC-008 (UTC)

## 1. Стек
- **Клиент:** `httpx.AsyncClient` (только async, только с таймаутом)
- **Retry:** `tenacity` с экспоненциальной задержкой — только если сценарий требует
  повторов; в текущей реализации retry не применяется (FEAT-010 требует запросов к
  Nominatim без retry).
- **Трассировка:** ручная инъекция W3C-контекста (`traceparent`/`baggage`) через
  `opentelemetry.propagate.inject(headers)`; автоматическая инструментация
  `HTTPXClientInstrumentor` не подключена (RFC-002, INV-002-02).

## 2. Базовый клиент (шаблон)
```python
# app/infrastructure/geocoding/nominatim.py (фрагмент)
import httpx
from opentelemetry import propagate

class BaseHTTPClient:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.client = httpx.AsyncClient(
            base_url=base_url,
            timeout=httpx.Timeout(timeout, connect=5.0),  # INV-07-01
            headers={"User-Agent": "waytorest-api/0.1.0"},
        )
    
    async def get(self, path: str, **kwargs) -> httpx.Response:
        headers = dict(kwargs.pop("headers", {}))
        propagate.inject(headers)  # traceparent/baggage (INV-07-03)
        return await self.client.get(path, headers=headers, **kwargs)

# Если сценарию нужен retry — только через tenacity:
# @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
```

## 3. Инварианты
- **INV-07-01:** Запрещен `httpx.AsyncClient()` без `timeout`. Всегда явный таймаут.
- **INV-07-02:** Запрещен `requests` (синхронный). Только `httpx.AsyncClient`.
- **INV-07-03:** Все исходящие HTTP-запросы обязаны передавать trace-контекст
  (`traceparent`/`baggage`). В текущей реализации это ручной
  `propagate.inject(headers)` (`app/infrastructure/geocoding/nominatim.py`);
  наличие `traceparent` при активном span проверяется тестом
  `tests/integration/test_nominatim_adapter.py::test_nominatim_injects_traceparent_from_active_span`.
  Автоматическая инструментация `httpx` не используется.
- **INV-07-04:** Retry-политики, если реализуются, — только через `tenacity`, не через
  `while True`. Сейчас retry не используется; FEAT-010 явно требует работу с Nominatim
  без повторов.
- **INV-07-05:** Клиент — singleton на приложение, не создается на каждый запрос.
- **INV-07-06:** Ответы внешних API всегда валидируются через Pydantic-схему перед использованием.
