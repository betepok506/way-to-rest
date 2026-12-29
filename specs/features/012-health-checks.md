# FEAT-012: Health checks и жизненный цикл приложения

## Метаданные

- **Код:** FEAT-012
- **Статус:** Implemented
- **Дата:** 2026-12-28
- **Область:** backend, эксплуатационные HTTP-endpoints и lifespan FastAPI
- **Связанные документы:**
  [ADR-002](../architecture/ADR-002-data-model.md),
  [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [FEAT-002](002-public-profile.md),
  [FEAT-007](007-web-field-handlers.md),
  [RFC-003](../rfc/003-fastapi.md),
  [RFC-005](../rfc/005-errors.md),
  [RFC-008](../rfc/008-datetime.md),
  [RFC-009](../rfc/009-health.md),
  [RFC-010](../rfc/010-idempotency.md),
  [RFC-013](../rfc/013-security.md),
  [RFC-014](../rfc/014-pagination.md),
  [001-deferred-hardening.md](../tasks/001-deferred-hardening.md),
  [аудит от 2026-12-28](../audit/2026-12-28-spec-compliance.md).
- **Реализация:**
  - роутер: [health.py](../../app/presentation/routers/health.py);
  - use case: [health.py](../../app/application/use_cases/health.py);
  - порт и адаптер БД: [ports.py](../../app/application/ports.py)
    (`DatabaseProbe`),
    [health_repository.py](../../app/infrastructure/persistence/repositories/health_repository.py)
    (`SqlDatabaseProbe`);
  - DI: [dependencies.py](../../app/presentation/api/dependencies.py);
  - lifespan и middlewares: [main.py](../../app/presentation/main.py),
    [rate_limit.py](../../app/presentation/api/rate_limit.py);
  - тесты: `tests/integration/test_health.py`,
    `tests/integration/test_rate_limit.py`, `tests/integration/test_startup.py`,
    `tests/test_architecture.py`, `tests/integration/test_migrations.py`.
- **План:** отдельного task-плана нет; функционал реализован в рамках
  RFC-009. Отсроченные вопросы rate limiting — в
  [001-deferred-hardening.md](../tasks/001-deferred-hardening.md) (DEF-005).

## 1. Цель

1. Оркестратор ДОЛЖЕН получать liveness по `GET /health` и readiness по
   `GET /ready`.
2. `/ready` ДОЛЖЕН проверять реальную доступность БД с таймаутом и возвращать
   безопасный 200 или 503 без деталей исключения.
3. При остановке приложение ДОЛЖНО корректно завершать фоновые задачи и
   освобождать ресурсы (engine, HTTP-клиент геокодера, tracing).
4. `/health` и `/ready` НЕ ДОЛЖНЫ требовать авторизацию и НЕ ДОЛЖНЫ
   ограничиваться rate limiting.
5. Production-конфигурация ДОЛЖНА проверяться fail-fast (JWT-ключи, CORS,
   документация) до обслуживания трафика.

## 2. Область

| Входит | Не входит |
|---|---|
| `GET /health` — liveness без обращения к БД | Проверка внешних зависимостей (Nominatim, Redis) |
| `GET /ready` — readiness с проверкой БД через порт/репозиторий | Метрики, алерты, SLO и дашборды |
| Таймаут readiness (`READINESS_CHECK_TIMEOUT_SECONDS`) | Kubernetes-манифесты и настройка probe |
| Освобождение ресурсов в `lifespan` при shutdown | Реализация rate limiter как сервиса — DEF-005 |
| Исключение health-путей из rate limiting | Изменение других публичных endpoints |
| Production startup-проверки (JWT-ключи, CORS, docs, security headers) | Аутентификация и профили — [FEAT-011](011-auth-profile-api-keys.md) |
| Логирование ошибок readiness | Ручное нагрузочное тестирование |

## 3. Данные и ограничения

- Отдельной таблицы/сущности у health checks нет: проверка выполняется
  запросом `SELECT 1` в отдельной сессии через `SqlDatabaseProbe`.
- Таймаут задаётся настройкой `READINESS_CHECK_TIMEOUT_SECONDS`
  (по умолчанию 2.0, допустимо `0 < x ≤ 30`).
- Ответы probes — фиксированный JSON без вложенных деталей:
  - `200 {"status":"ok"}` для `/health`;
  - `200 {"status":"ok","database":"up"}` для `/ready`;
  - `503 {"status":"unavailable","database":"error"}` для `/ready` при
    ошибке или таймауте.
- 503 — probe-контракт, а не формат `ErrorResponse` из
  [error-catalog.md](../contracts/error-catalog.md) §8; stack trace и текст
  исключения клиенту не передаются.
- Check readiness не изменяет данные и не открывает транзакцию изменения.

## 4. Инварианты

- **INV-F-01.** `/health` — liveness: пока процесс жив, возвращает
  `200 {"status":"ok"}` без обращения к БД и без авторизации.
- **INV-F-02.** `/ready` — readiness: при доступной БД возвращает
  `200 {"status":"ok","database":"up"}`, при недоступной/таймауте —
  `503 {"status":"unavailable","database":"error"}`. Других тел ответа для
  этих состояний нет.
- **INV-F-03.** Проверка БД выполняется через use case
  `CheckReadinessUseCase` и порт `DatabaseProbe`/`SqlDatabaseProbe`; SQL
  (`SELECT 1`) находится только в репозитории. Роутер и use case не содержат
  SQL и не работают с сессией напрямую (INV-G02, INV-06-03, ADR-001).
- **INV-F-04.** Readiness-проверка ограничена
  `READINESS_CHECK_TIMEOUT_SECONDS`; превышение таймаута даёт тот же
  безопасный 503 и не блокирует обработку дольше таймаута.
- **INV-F-05.** Ошибка проверки БД логируется событием `ready.db_check_failed`
  с `exc_info=True`; клиент не получает stack trace, SQL и текст исключения.
- **INV-F-06.** `/health`, `/ready`, `/docs`, `/redoc`, `/openapi.json`
  исключены из rate limiting и не получают `429`.
- **INV-F-07.** Приложение использует `lifespan` (не `on_event`). При
  shutdown логируется `app.shutdown`, отменяется фоновая задача очистки
  идемпотентности с ожиданием отмены, закрывается reverse-geocoder,
  освобождается engine (`dispose`) и останавливается tracing
  (`shutdown_tracing`).
- **INV-F-08.** Production startup fail-fast: отсутствие пары JWT-ключей даёт
  `InfraError JWT_KEYS_MISSING`; `CORS_ORIGINS=["*"]` в production отклоняется
  валидатором (INV-G11); `/docs`, `/redoc`, `/openapi.json` отключены, пока
  явно не включены; ответы содержат security headers, а API —
  `Cache-Control: no-store`.
- **INV-F-09.** Health-эндпоинты публичны: заголовок `Authorization` не
  требуется и не проверяется.

## 5. Бизнес-правила

- **BR-01.** `/health` отвечает только за живость процесса. Недоступность БД
  не должна делать liveness неуспешным (иначе оркестратор будет
  перезапускать под из-за зависимости).
- **BR-02.** `/ready` отражает готовность принимать трафик; единственная
  проверяемая зависимость — БД. Redis в проекте отсутствует; `INV-09-02`
  RFC-009 проверяет БД, а Redis подключается только при его появлении.
- **BR-03.** Ошибка readiness не должна превращаться в 500 или ронять
  приложение; она всегда преобразуется в probe-ответ 503.
- **BR-04.** При shutdown сначала прекращается приём трафика (это делает
  оркестратор), затем отменяются фоновые задачи и закрываются ресурсы;
  ошибки закрытия не должны маскировать завершение процесса.
- **BR-05.** Health-пути исключены из rate limiting, потому что оркестратор
  опрашивает их чаще пользовательских лимитов; это явно зафиксировано в
  api-v2 §5 и §9.
- **BR-06.** Production-переменные проверяются при создании приложения:
  секреты не генерируются в production, небезопасный CORS не допускается,
  документация по умолчанию выключена.

## 6. API и поведение

Точные контракты — в [api-v2.md](../contracts/api-v2.md) §9.12–§9.14 и
[error-catalog.md](../contracts/error-catalog.md) §8.

### 6.1. `GET /health`

- Публичный, без авторизации и rate limit.
- `200 {"status":"ok"}`.
- БД не проверяется.
- Возвращает эхо `X-Request-ID`, если заголовок передан.

### 6.2. `GET /ready`

- Публичный, без авторизации и rate limit.
- Проверяет БД через `CheckReadinessUseCase` → `DatabaseProbe.ping()`.
- `200 {"status":"ok","database":"up"}`.
- `503 {"status":"unavailable","database":"error"}` при ошибке или таймауте
  `READINESS_CHECK_TIMEOUT_SECONDS`.
- Ошибка логируется `ready.db_check_failed` с `exc_info=True`.

### 6.3. Жизненный цикл

- `lifespan` логирует `app.startup` и `app.shutdown`.
- На старте создаётся фоновая задача очистки истёкших idempotency-ключей.
- На shutdown: отмена задачи, `reverse_geocoder.close()`,
  `engine.dispose()`, `shutdown_tracing()`.
- Приложение не использует устаревшие `on_event("startup")`/`on_event("shutdown")`.

### 6.4. Production-конфигурация

- `JWT_PRIVATE_KEY_PATH` и `JWT_PUBLIC_KEY_PATH` обязательны; при отсутствии
  пары создание приложения падает с `JWT_KEYS_MISSING` (или
  `JWT_KEY_PAIR_INCOMPLETE`).
- `cors_origins=["*"]` при `environment="production"` отклоняется
  Pydantic-валидацией.
- `/docs`, `/redoc`, `/openapi.json` возвращают 404 в production.
- Заголовки: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Strict-Transport-Security` (production),
  `Cache-Control: no-store` для API.

## 7. Критерии приёмки

- **AC-01.** `GET /health` возвращает `200 {"status":"ok"}` без авторизации и
  без проверки БД.
- **AC-02.** `GET /ready` при доступной БД возвращает
  `200 {"status":"ok","database":"up"}`.
- **AC-03.** При недоступной БД `/ready` возвращает
  `503 {"status":"unavailable","database":"error"}` и логирует
  `ready.db_check_failed` с `exc_info=True`; тело не содержит деталей ошибки.
- **AC-04.** При превышении таймаута `/ready` возвращает тот же 503 и не
  зависает.
- **AC-05.** SQL и работа с сессией находятся вне роутера и use case:
  проверка выполняется через порт `DatabaseProbe` и репозиторий.
- **AC-06.** `/health` и `/ready` не ограничиваются rate limiting.
- **AC-07.** Shutdown через `lifespan` логирует `app.shutdown`, отменяет
  фоновую задачу, закрывает геокодер, освобождает engine и останавливает
  tracing.
- **AC-08.** Production startup: без JWT-ключей — fail-fast; CORS `*`
  запрещён; документация отключена; security headers и `Cache-Control:
  no-store` присутствуют.

## 8. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-01, INV-F-09 | `tests/integration/test_health.py::test_health_returns_ok`; `tests/integration/test_rate_limit.py::test_health_exempt_from_rate_limit`; `app/presentation/routers/health.py` | тест + код | подтверждено |
| AC-02 | INV-F-02, INV-F-09 | `tests/integration/test_health.py::test_ready_reports_database_up` | тест | подтверждено |
| AC-03 | INV-F-02, INV-F-05 | `tests/integration/test_health.py::test_ready_returns_503_when_database_unavailable`; `app/application/use_cases/health.py` | тест | подтверждено |
| AC-04 | INV-F-02, INV-F-04, INV-F-05 | `tests/integration/test_health.py::test_ready_returns_503_on_timeout` | тест | подтверждено |
| AC-05 | INV-F-03 | `tests/test_architecture.py::test_routers_do_not_contain_sql`; `::test_core_layers_do_not_contain_sql`; `app/application/use_cases/health.py`; `app/infrastructure/persistence/repositories/health_repository.py` | линтер (AST) + тест | подтверждено |
| AC-06 | INV-F-06 | `tests/integration/test_rate_limit.py::test_health_exempt_from_rate_limit`; `::test_ready_exempt_from_rate_limit`; `app/presentation/api/rate_limit.py` (`_EXEMPT_PATHS`) | тест + код | подтверждено |
| AC-07 | INV-F-07 | `tests/integration/test_health.py::test_lifespan_shutdown_cancels_cleanup_and_releases_resources`; `app/presentation/main.py` (`lifespan`); `app/presentation/api/idempotency.py` (`purge_expired_idempotency_keys`) | тест + код | подтверждено |
| AC-08 | INV-F-08 | `tests/integration/test_startup.py::test_production_requires_jwt_keys`; `::test_production_rejects_wildcard_cors`; `::test_production_disables_docs_and_sets_security_headers`; `::test_security_headers_present_without_hsts_in_development` | тест | подтверждено |

## 9. Пробелы и расхождения доказательств

Незакрытых пунктов нет: AC-01…AC-08 подтверждены автоматическими тестами и
проверками, статус — `Implemented`.

Закрытые в этой проверке пункты:

- **AC-06:** добавлен тест `test_rate_limit.py::test_ready_exempt_from_rate_limit`.
- **AC-07:** добавлен тест
  `test_health.py::test_lifespan_shutdown_cancels_cleanup_and_releases_resources`.

## 10. Проверки

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/python -m pytest \
  tests/integration/test_health.py \
  tests/integration/test_rate_limit.py \
  tests/integration/test_startup.py \
  tests/test_architecture.py \
  tests/integration/test_migrations.py
```

Ожидается: линтеры и mypy без ошибок, все перечисленные тесты проходят на
PostgreSQL (testcontainers). Прогон включает проверку `/ready` без 429 и
корректного завершения lifespan.

## 11. Не входит

- Проверка Redis и других внешних зависимостей: Redis в проекте не
  используется; `INV-09-02` RFC-009 проверяет БД.
- Метрики, трассировочные дашборды, SLO, алерты.
- Kubernetes-манифесты, настройка liveness/readiness probe и grace period.
- Реализация и масштабирование rate limiter (DEF-005).
- Логика auth/token/user — [FEAT-011](011-auth-profile-api-keys.md).
- Ручное нагрузочное тестирование и проверка поведения под трафиком.

## 12. Открытые вопросы

- **Production-проверки.** Нужно ли вынести тесты JWT-ключей, CORS и
  отключения docs из `test_startup.py` в отдельный набор эксплуатационных
  проверок и включить их в CI-скрипт деплоя.
- **Таймаут readiness.** Достаточно ли значения по умолчанию 2 секунды для
  production; нужна ли отдельная проверка границ настройки `0 < x ≤ 30`.
