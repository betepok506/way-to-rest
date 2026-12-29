# ADR-001: Архитектура и границы слоёв

## Метаданные

- **Статус:** Active
- **Дата:** 2026-12-15
- **Дата ревизии:** 2026-12-28
- **Область:** всё приложение `app/`
- **Связанные документы:** [AGENTS.md](../../AGENTS.md), RFC-001…RFC-014,
  `specs/architecture/ADR-002-data-model.md`, `specs/contracts/api-v2.md`
- **Назначение:** зафиксировать фактическое устройство проекта и правила, которые
  обязательно соблюдать при добавлении новых сценариев и адаптеров.

## Контекст

Проект развивается по Spec-Driven Development. Код должен оставаться реализацией
спецификаций, а не единственным источником правил. В AGENTS.md задан гексагональный
контур (`domain` → `application` → `infrastructure` / `presentation`) и инварианты
INV-G01…INV-G20, однако конкретная карта модулей, правила DI, порядок middleware и
границы транзакций нигде не описаны одним документом. В результате решения
приходится восстанавливать по коду и RFC, а новые разработчики могут нарушить границы
случайно.

На момент ревизии ADR реализованы: аутентификация (JWT + API-ключи), профиль
пользователя, health/readiness, rate limiting, идемпотентность операций,
структурированное логирование и трассировка, события и карта (FEAT-001/FEAT-008),
уведомления (FEAT-003), сообщества и федерации (FEAT-004), тренировки (FEAT-005),
рейтинги (FEAT-006), создание события и обратное геокодирование (FEAT-009/FEAT-010).
Вне текущего объёма остаются результаты соревнований, расширенная аналитика и
справочники.

## Решение

### 1. Слои и направление зависимостей

Зависимости направлены строго внутрь. Внешний слой может знать о внутреннем, но не
наоборот.

| Слой | Что содержит | Может импортировать | Запрещено импортировать |
|---|---|---|---|
| `app/domain` | доменные сущности и value-объекты (`entities.py`) | только stdlib | `app.*` (включая `core`), FastAPI, SQLAlchemy, Pydantic, Structlog, OpenTelemetry |
| `app/core` | общие ошибки, работа со временем, валидация (`exceptions.py`, `time.py`, `validation.py`) | только stdlib | `app.domain`, `app.application`, `app.infrastructure`, `app.presentation`, фреймворки |
| `app/application` | use cases, DTO, входящие/исходящие порты, протоколы наблюдаемости | `application`, `domain`, `core`, stdlib | `infrastructure`, `presentation`, FastAPI, SQLAlchemy, Structlog, OpenTelemetry |
| `app/infrastructure` | адаптеры: конфигурация, БД, репозитории, безопасность, логирование, трассировка | `infrastructure`, `application`, `domain`, `core`, stdlib, сторонние библиотеки | `presentation` |
| `app/presentation` | фабрика приложения, роутеры, схемы, middleware, DI, обработчики ошибок | все слои | бизнес-логика в роутерах и middleware |
| `migrations/` | Alembic-окружение и версии миграций | `infrastructure` (config/models), stdlib, Alembic | `presentation` |
| `tests/` | интеграционные и e2e-тесты | любые слои | — (исключение для тестового кода) |

Базовое правило: **если слой `application` или `domain` вынужден импортировать
`infrastructure`, это ошибка проектирования**. Внешние зависимости должны приходить
через порты (`app/application/ports.py`) или протоколы наблюдаемости
(`app/application/observability.py`).

### 2. Явные порты и инверсия зависимостей

- Use cases получают репозитории, хешер паролей, издателя токенов, генератор API-ключей
  через конструктор. Контракты описаны `Protocol` в `app/application/ports.py`.
- Логгер и трассер внедряются через `Logger`/`Tracer` из
  `app/application/observability.py`. Use case не импортирует Structlog/OpenTelemetry
  и не создаёт зависимости на уровне модуля.
- Адаптеры (`SqlUserRepository`, `JwtTokenIssuer`, `BcryptPasswordHasher` и т.п.)
  реализуют порты структурно; наследование от `Protocol` не требуется.
- DTO и доменные сущности не покидают приложение в виде ORM-объектов (INV-G03).
  Репозитории преобразуют ORM → доменная сущность на своей границе.

### 3. Composition root и DI

Единственная точка сборки приложения — `create_app(settings: Settings | None)` в
`app/presentation/main.py`:

- модуль не создаёт глобальный `app`; uvicorn запускается с
  `--factory app.presentation.main:create_app`;
- `Settings` передаётся аргументом (для тестов) или берётся из `get_settings()`;
- адаптеры создаются в фабрике и складываются в `app.state`:
  `settings`, `engine`, `sessionmaker`, `token_issuer`, `password_hasher`,
  `api_key_generator`, `api_key_hasher`, `reverse_geocoder`;
- на каждый HTTP-запрос `get_session` из `app/presentation/api/dependencies.py` создаёт
  отдельную `AsyncSession`; фабрики use cases получают её и адаптеры через DI;
- запуск/остановка ресурсов — в `lifespan` (`create_app`): очистка истёкших
  idempotency-ключей, `reverse_geocoder.close()`, `engine.dispose()`,
  `shutdown_tracing()`;
- middleware и обработчики исключений регистрируются в `create_app`;
- маршруты подключаются только в `create_app`.

**Правило:** роутеры не создают репозитории и не открывают сессии вручную; они получают
готовый use case через `Annotated[..., Depends(...)]`.

### 4. Порядок middleware

Starlette вставляет middleware в начало списка через `add_middleware`, поэтому
**последний добавленный оказывается самым внешним**. Текущий порядок выполнения
(снаружи внутрь):

`RequestContextMiddleware` → `CORSMiddleware` → `RateLimitMiddleware` →
`BodyLimitMiddleware` → `IdempotencyMiddleware` → `ExceptionMiddleware`/router

Правила, которые нельзя нарушать при изменении порядка:

1. **RequestContext — снаружи пользовательских middleware.** Он формирует/принимает
   `X-Request-ID`, пишет `request.entering`/`request.completed`, добавляет
   security-заголовки, `Cache-Control: no-store` для `/api/*` и HSTS в production.
   Поэтому `429` и ответы idempotency получают `request_id`.
2. **CORS — снаружи rate limit и idempotency.** Ответ `429` и replay-ответ должны
   получать CORS-заголовки; preflight обрабатывается до расходования лимита.
3. **RateLimit — снаружи BodyLimit и idempotency.** Повтор с `Idempotency-Key` тоже
   считается запросом к сервису и подчиняется лимиту. BodyLimit расположен внутри
   rate limit, чтобы отказ по размеру тела учитывался лимитером.
4. **BodyLimit — pure ASGI middleware, читает тело до idempotency.** При превышении
   `MAX_BODY_SIZE_BYTES` возвращает единый `413 PAYLOAD_TOO_LARGE` (RFC-005) с
   `trace_id` и стандартными заголовками, поскольку находится внутри RequestContext и
   CORS. Тело буферизуется в памяти в пределах лимита; для потоковых загрузок в
   будущем потребуется отдельное решение.
5. **Idempotency — pure ASGI middleware.** Она читает тело запроса (получая его уже
   проверенным BodyLimit) и перехватывает ответ.
   `sessionmaker`/`token_issuer` берутся из `scope["app"].state` в момент запроса —
   это позволяет подменять зависимости в тестах.
6. `ServerErrorMiddleware` и телеметрия FastAPI находятся **вне** пользовательских
   middleware. Следствие: 500, сформированный на этом уровне, не обязан иметь все
   пользовательские заголовки (в теле остаётся `trace_id`); это известный долг ниже.

### 5. Асинхронность и неблокирующий ввод-вывод

- В `async def` запрещены блокирующие вызовы (INV-G04): только async SQLAlchemy,
  `httpx.AsyncClient` (например, адаптер геокодера Nominatim), `asyncio.sleep`
  (INV-G05).
- Блокирующие CPU-операции (bcrypt, подпись/проверка JWT) выполняются через
  `anyio.to_thread.run_sync` в адаптерах.
- Время — только UTC: `app/core/time.py` (`now_utc`), все datetime в ответах и БД —
  timezone-aware (RFC-008, INV-G17).
- Внешний HTTP-клиент — `NominatimReverseGeocoder`
  (`app/infrastructure/geocoding/nominatim.py`): `httpx.AsyncClient` с явным
  таймаутом, `propagate.inject(headers)` для trace-контекста; retry не применяется
  (FEAT-010, RFC-007).

### 6. Сессии и транзакции

- Сессия БД — на запрос (`AsyncSession`), создаётся в DI и закрывается после ответа.
  Глобальной сессии нет (INV-06-04).
- Репозитории выполняют запись через `write_transaction`
  (`app/infrastructure/persistence/database.py`): явный `async with session.begin()`,
  с предварительным закрытием implicit-транзакции, открытой предшествующим SELECT.
- Роутеры и use cases не вызывают `commit()` напрямую.
- **Граница транзакции — use case (Unit of Work).** Порт `UnitOfWork`
  (`app/application/ports.py`) реализован `SqlAlchemyUnitOfWork`
  (`app/infrastructure/persistence/unit_of_work.py`). Изменяющие use cases входят в
  `async with self._uow.transaction()`; при исключении транзакция откатывается,
  после успеха — коммитится. Репозитории внутри активного UoW работают через
  savepoint (`write_transaction` -> `begin_nested`), поэтому промежуточные коммиты
  не фиксируют данные.
- Изменяющие use cases входят в UoW: регистрация, логин, refresh, logout,
  обновление профиля, управление API-ключом, события и участие в них, сообщества
  и роли, тренировки, уведомления. Read-only use cases (`/me`, `/token/verify`,
  чтение метаданных ключа, списки и публичные карточки) UoW не открывают.
- Регистрация больше не создаёт API-ключ неявно (см. RFC-013/API v2); ключ
  выпускается только явным `POST /api/v2/user/api-key`.
- В тестах используется внешняя транзакция с savepoint (`join_transaction_mode=
  "create_savepoint"`), поэтому коммит репозитория не фиксирует данные вне теста.

### 7. Ошибки

- Иерархия ошибок — `AppError` → `DomainError` / `InfraError` в `app/core/exceptions.py`.
  В use cases и адаптерах запрещено бросать `ValueError`/`Exception` для бизнес-ошибок
  (INV-05-01, INV-G18).
- Инфраструктура может преобразовывать технические исключения (например,
  `IntegrityError`) в `DomainError`.
- `app/presentation/api/exception_handlers.py` преобразует `AppError`, ошибки валидации
  и `StarletteHTTPException` в единый формат RFC-005; неперехваченные исключения дают
  `500 INTERNAL_ERROR` без stack trace (INV-G19).
- Ошибки логируются с `trace_id`; 4xx — warning, 5xx и неперехваченные — error с
  `exc_info=True` (INV-G20).
- Детали валидации содержат только `loc` и `msg` (INV-05-04).

### 8. Наблюдаемость

- Логи — через `get_logger(__name__)`; `trace_id`/`span_id` добавляет processor из
  RFC-001. Запрещены `print()` (INV-G06) и ручная передача `trace_id`.
- Бизнес-спаны создаются use cases через внедрённый трассер (RFC-002), scope
  `<service>.app`. Инфраструктурные спаны — стандартные инструментации.
- Экспорт — один OTLP-контур; маршрутизация в Tempo/Langfuse выполняется
  OpenTelemetry Collector (уточнение RFC-002).
- PII и сырые IP в логи не пишутся; для rate limit логируется усечённый хеш IP.

### 9. Конфигурация и секреты

- Только `Settings` из `app/infrastructure/config.py` (INV-G09); `os.getenv()` в
  приложении запрещён. Секреты — `SecretStr` (INV-G10), не логируются.
- Параметры production проверяются при валидации настроек: запрет CORS `"*"`,
  fail-fast отсутствия JWT-ключей, отключение `/docs` по умолчанию, ограничение размера
  тела запроса.
- Конфигурация окружения и значения по умолчанию фиксируются в
  `specs/architecture/ADR-004-configuration-and-environments.md` (ещё не создан) и
  `.env.example`.

### 10. Рассмотренные альтернативы

| Альтернатива | Почему отклонена |
|---|---|
| Классические слои с ORM прямо в сервисах | Нарушает INV-G03 и изоляцию домена; БД протекает в бизнес-логику |
| Глобальные синглтоны репозиториев/сессий | Нарушает INV-06-04, усложняет тесты и транзакции |
| Сторонний DI-контейнер | Явный конструкторный DI проще и прозрачнее для текущего масштаба |
| Глобальный `app` на уровне модуля | Не позволяет передавать `Settings` в тестах; ломает фабрику |
| UoW на уровне каждого репозитория (транзакция на вызов) | Отклонено после ревью: не даёт атомарности составных операций; заменено use-case UoW (`SqlAlchemyUnitOfWork`) |

## Последствия

Положительные:

- Application и domain не зависят от инфраструктуры; use cases тестируемы через новые
  адаптеры и подмену `app.state`.
- Единый composition root упрощает тесты (`build_test_settings`), запуск через
  factory и контроль жизненного цикла.
- Порядок middleware и единые обработчики ошибок дают предсказуемые заголовки/логи
  для 429, idempotency и клиентских ошибок.
- Unit of Work обеспечивает атомарность составных операций (например, refresh:
  blacklist старого + новый outstanding; ротация API-ключа: удаление старых +
  создание нового).

Отрицательные / долги:

- Часть инфраструктурных решений (single OTLP, per-process rate limit) требует
  правильной конфигурации развёртывания (Collector, Gateway/Redis).
- 500, сформированный `ServerErrorMiddleware`, проходит вне пользовательского контура
  заголовков (тело при этом соответствует RFC-005 и содержит `trace_id`).

## Инварианты и чек-лист для ревью

Направление импортов и запреты антипаттернов (`print`, `os.getenv`, `time.sleep`,
`create_all`, `requests`, naive datetime, SQL в роутерах) проверяются автоматически:
`tests/test_architecture.py` (AST-скан `app/**`, запускается обычным `pytest`).

1. Новый код в `domain`/`application` не импортирует `infrastructure`/`presentation`.
2. Роутер только валидирует вход, вызывает use case и маппит DTO → схему ответа.
3. Новая зависимость use case описана портом/DTO и внедряется через DI.
4. Любая запись в БД — через репозиторий и `write_transaction`.
5. Новая ошибка — наследник `AppError`; ответ клиенту не содержит stack trace.
6. Логи — через `get_logger`; PII/секреты/сырой IP не пишутся.
7. Время — UTC; блокирующие вызовы — через `anyio.to_thread`.
8. Новый middleware добавляется с учётом обратного порядка `add_middleware` и
   проверяется на 401/413/429/500.

## Открытые вопросы

1. **Доменные инварианты:** переносить ли валидацию из use cases в сущности `domain`
   (сейчас `domain` — dataclasses без методов)?
2. **Слой `core`:** оставлять его только для stdlib-утилит или разрешить импорт
   `domain` (сейчас запрещено)?
3. **Структура будущих доменных модулей:** где размещать порты и use cases для
   тренировок/результатов/аналитики — в `app/domain`/`app/application` по фичам или
   отдельными пакетами?
4. **BodyLimit и streaming:** текущая реализация буферизует тело до 1 МиБ; для
   загрузки файлов/стриминга потребуется потоковый лимитер.
