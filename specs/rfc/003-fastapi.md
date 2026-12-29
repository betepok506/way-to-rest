
# RFC-003: Основы архитектуры FastAPI

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/presentation/`, `app/application/`, `app/domain/`,
  `app/core/`, `app/infrastructure/`

## Контекст
FastAPI предоставляет мощные инструменты, но без дисциплины превращается в "спагетти-код". Необходимы строгие правила асинхронности, внедрения зависимостей (DI) и обработки ошибок.

## Ключевые решения

### 1. Асинхронность (Async/Await)
- **Правило:** Весь стек должен быть асинхронным. Запрещены блокирующие вызовы в `async def` функциях.
- **БД:** Использовать только асинхронные драйверы (`asyncpg`, `motor`).
- **HTTP:** Использовать только `httpx.AsyncClient`.
- **CPU-bound задачи:** Выносить в `ThreadPoolExecutor` через `asyncio.to_thread()` или в фоновые очереди (Celery/ARQ).

### 2. Внедрение зависимостей (Dependency Injection)
- Использовать `Depends` для получения сервисов, репозиториев, логгера и трассировщика.
- Избегать глобальных синглтонов для состояния, если его можно управлять через DI (это упрощает тестирование).
- Зависимости должны быть типизированы.

### 3. Структура модулей (Layout)
```
app/
├── domain/                  # Сущности и value-объекты (entities.py); только stdlib
├── core/                    # Ошибки, UTC-время, валидация, геоутилиты
│   ├── exceptions.py
│   ├── time.py
│   ├── validation.py
│   └── geo.py
├── application/             # Use cases, DTO, порты, курсоры, протоколы наблюдаемости
│   ├── use_cases/           # Сценарии (тонкие оркестраторы)
│   ├── ports.py             # Входящие/исходящие порты (Protocol)
│   ├── dtos.py              # DTO и команды
│   ├── pagination.py        # Кодеки cursor-пагинации
│   └── observability.py     # Logger/Tracer протоколы
├── infrastructure/          # Адаптеры
│   ├── config.py
│   ├── logging.py, tracing.py
│   ├── persistence/         # database.py, models.py, repositories/, unit_of_work.py
│   ├── security/            # JWT, пароли, API-ключи
│   └── geocoding/           # Nominatim-адаптер
└── presentation/            # Точки входа
    ├── main.py              # create_app(): composition root
    ├── routers/             # Тонкие FastAPI-роутеры
    ├── schemas/             # Pydantic-схемы запросов/ответов
    ├── api/                 # dependencies.py, middleware, exception_handlers.py
    └── cli/                 # CLI-команды (например, напоминания)
```

### 4. Схемы и валидация (Pydantic V2)
- Использовать строгую типизацию. Запрещен `Any` там, где можно указать конкретный тип.
- Body/response-схемы используют `model_config = ConfigDict(strict=True, extra='forbid')`.
  Query-модели FastAPI получают значения из строки запроса, поэтому для них
  `strict=False` устанавливается явно; `extra='forbid'` сохраняется. Это
  осознанное исключение, чтобы не ломать стандартное приведение query-параметров.
- Сложная валидация реализуется через `@model_validator` или `Annotated` с `BeforeValidator`.

### 5. Обработка ошибок
- Запрещено возвращать стек-трейсы (stack traces) клиенту в production.
- Все ошибки приводятся к единому формату ответа (например, RFC 7807 Problem Details или кастомный `ErrorResponse` с `code`, `message`, `details`).
- Использовать `@app.exception_handler` для перехвата кастомных исключений и маппинга их в HTTP-статусы.

## Инварианты (INV)
- **INV-003-01:** В `routers` нет бизнес-логики. Максимум: валидация входных данных, вызов `service.method()`, возврат ответа.
- **INV-003-02:** Любой асинхронный сервис, принимающий участие в обработке запроса, должен получать `logger` и `tracer` через DI или контекст, чтобы сохранять `trace_id`.
- **INV-003-03 (уточнено 2026-12-23):** Успешные ответы возвращают ресурс в корне тела (без обёртки `success`/`data`), ошибки — строго в формате RFC-005. Body- и response-схемы используют `ConfigDict(strict=True, extra="forbid")`. Query-модели используют `ConfigDict(strict=False, extra="forbid")`, потому что FastAPI передаёт query-значения строками; это единственное исключение.
  **Обоснование изменения.** Обёртка `success/data` дублирует HTTP-статус, добавляет лишний уровень вложенности и усложняет типизированные клиенты и OpenAPI. Единый контракт ошибок уже задан RFC-005; плоские ответы + строгие схемы проще в эксплуатации и не ломают существующих клиентов. Если envelope понадобится бизнесу, его следует вводить как отдельную версию API (v3), а не как техническое требование.
- **INV-003-04:** Запрещен `time.sleep()` в асинхронном коде (использовать `asyncio.sleep()`).

## Пример: Тонкий роутер + DI
```python
from fastapi import APIRouter, status

from app.presentation.api.dependencies import CreateEventUseCaseDep, PrincipalDep
from app.presentation.schemas.events import CreateEventRequest, EventResponse

router = APIRouter()

@router.post(
    "/events",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_event(
    body: CreateEventRequest,
    principal: PrincipalDep,
    use_case: CreateEventUseCaseDep,
) -> EventResponse:
    # Роутер только делегирует. Логика, спаны и логирование — в use case.
    event = await use_case.execute(principal.user_id, _create_command(body))
    return _event_response(event)
```
