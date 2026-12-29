
# RFC-002: Распределенная трассировка (OTEL: Tempo + Langfuse)

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/infrastructure/tracing.py`
- **Зависимости:** RFC-001 (Логирование)

## Контекст
Необходимо отслеживать запросы across services. При этом инфраструктурные метрики (latency DB, HTTP calls) нужны SRE (Tempo/Jaeger), а бизнес-логика и LLM-вызовы нужны продуктовым командам (Langfuse). Смешивание их в одном бэкенде создает шум.

## Ключевые решения
1. **Единый `TracerProvider`** на процесс с `Sampler` `TraceIdRatioBased`;
   повторный `configure_tracing()` идемпотентен (INV-002-01).
2. **Один OTLP-экспорт из приложения** (`TRACING_OTLP_ENDPOINT`); маршрутизация в
   Tempo/Langfuse выполняется OpenTelemetry Collector (см. «Уточнение от
   2026-12-15»).
3. **Бизнес-спаны** создаются use cases через внедрённый OTel `Tracer`
   (`get_tracer()`) с scope `<service>.app` и `start_as_current_span`;
   инфраструктурные спаны — стандартные инструментации.
4. **Передача контекста** во внешние HTTP-вызовы — вручную через
   `opentelemetry.propagate.inject(headers)` (W3C `traceparent`/`baggage`);
   автоматическая инструментация `httpx` не подключена.
5. **Двухконтурный экспорт** (`LangfuseSpanProcessor`, `RootlessSpanProxy`,
   `BaggageSpanProcessor`) при необходимости реализуется вне процесса приложения —
   в Collector или отдельном сервисе.

## Инварианты (INV)
- **INV-002-01:** Запрещено создание более одного `TracerProvider` на процесс.
- **INV-002-02:** Все исходящие HTTP-запросы обязаны передавать `traceparent` и `baggage`
  в W3C-заголовках. Текущая реализация — ручной `opentelemetry.propagate.inject(headers)`
  (например, `app/infrastructure/geocoding/nominatim.py`); автоматическая инструментация
  `httpx` не подключена. Наличие `traceparent` при активном span проверяется тестом
  `tests/integration/test_nominatim_adapter.py::test_nominatim_injects_traceparent_from_active_span`.
- **INV-002-03:** Бизнес-спаны должны создаваться только через внедрённый трассер
  (scope `<service>.app`, `start_as_current_span`), чтобы попасть в Langfuse.
  Инфраструктурные спаны (DB, cache) создаются стандартными инструментациями и идут
  только в Tempo.
- **INV-002-04:** При использовании `start_as_current_span` OpenTelemetry сам записывает
  исключение и выставляет статус `ERROR`, если исключение выходит из блока. Ручная
  установка статуса/`record_exception` обязательна только при самостоятельном управлении
  span (например, `start_span` вне context manager, проглатывание исключения или
  частичный сбой). Текущая реализация использует `start_as_current_span`.

## Пример использования
```python
from app.infrastructure.tracing import configure_tracing

tracer = configure_tracing(
    service_name="waytorest-api",
    environment="production",
    otlp_endpoint="http://otel-collector:4318/v1/traces",
)

async def process_business_logic(item_id: str):
    with tracer.start_as_current_span("process_item") as span:
        span.set_attribute("item.id", item_id)
        # ... работа ...
```

## Уточнение от 2026-12-15 (production-контур)
- **Один экспорт из приложения.** Приложение экспортирует спаны по OTLP в одну точку
  (`TRACING_OTLP_ENDPOINT`). Двухконтурный экспорт (Tempo + Langfuse) и Langfuse-специфичный
  `LangfuseSpanProcessor` выполняются вне процесса приложения — в OpenTelemetry Collector
  (fan-out по бэкендам). `RootlessSpanProxy`/`BaggageSpanProcessor` при необходимости
  реализуются процессорами Collector'а или отдельным сервисом.
- **Обоснование.** Два BatchSpanProcessor в одном процессе удваивают буферы и очередь
  экспорта, создают общую точку отказа и требуют хранить ключи Langfuse в приложении;
  стандартная production-практика — единственный OTLP-канал до Collector'а, который
  маршрутизирует и фильтрует по `instrumentation_scope`. Это также упрощает смену
  наблюдаемости без изменения кода.
- **Статус остальных решений.** INV-002-01, INV-002-03 и INV-002-04 сохраняются.
  INV-002-02 (инъекция `traceparent`/`baggage` в исходящие HTTP-запросы) реализована
  вручную через `propagate.inject(headers)` в `NominatimReverseGeocoder`
  (`app/infrastructure/geocoding/nominatim.py`); автоматическая инструментация `httpx`
  не подключена (см. RFC-007).
