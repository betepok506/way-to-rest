# FEAT-010: Обратное геокодирование адреса события

## Метаданные

- **Код:** FEAT-010
- **Статус:** Implemented
- **Дата:** 2026-12-26
- **Дата проверки доказательств:** 2026-12-28
- **Область:** backend, REST API v2, frontend-форма события
- **Связанные документы:** [FEAT-001](001-events-and-map.md),
  [FEAT-007](007-web-field-handlers.md),
  [FEAT-009](009-event-creation.md),
  [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [RFC-007](../rfc/007-http-client.md),
  [RFC-013](../rfc/013-security.md)

## 1. Цель

1. Сервер ДОЛЖЕН возвращать адрес по координатам точки события.
2. Внешний запрос ДОЛЖЕН выполняться только из backend, без CORS-зависимости
   браузера.
3. Пользователь ДОЛЖЕН получать адрес автоматически после выбора точки на
   карте. Ручное редактирование адреса сохраняется.
4. Сбой внешнего сервиса НЕ ДОЛЖЕН блокировать создание события.

## 2. API

### 2.1. `GET /api/v2/geocoding/reverse`

- Требует аутентификацию: `Bearer` или `Token`.
- Параметры:
  - `latitude` — число от −90 до 90, обязательно;
  - `longitude` — число от −180 до 180, обязательно.
- Неизвестные query-параметры дают `422 VALIDATION_ERROR`.
- Успех: `200 ReverseGeocodeResponse`.
- Ответ:

```json
{
  "address": "улица Богдана Хмельницкого, Саранск, Мордовия, Россия"
}
```

- `address` — непустая строка до 500 символов, очищенная от управляющих
  символов. Это адрес для поля `address` события.
- Ошибки: `401`, `403`, `404 ADDRESS_NOT_FOUND`, `422 VALIDATION_ERROR`,
  `429`, `500 INFRA_ERROR` при недоступности или неверном ответе провайдера.
- Провайдер и его ошибки НЕ раскрываются клиенту.
- Запрос не изменяет БД и не создаёт сущностей.
- Эндпоинт защищён общим rate limit. Дополнительно применяются кэш и
  ограничение частоты обращений к провайдеру.

## 3. Внешний сервис

- Провайдер по умолчанию — OpenStreetMap Nominatim:
  `GET https://nominatim.openstreetmap.org/reverse`.
- Базовый URL, User-Agent, таймаут, минимальный интервал и TTL кэша задаются
  через `get_settings()`.
- Прокси задаётся явно через `GEOCODER_PROXY`; переменные окружения прокси
  браузера не читаются автоматически.
- Исходящий запрос:
  - `httpx.AsyncClient` с явным таймаутом;
  - заголовок `User-Agent` из конфигурации;
  - `Accept-Language: ru`;
  - `format=jsonv2`, `addressdetails=1`, `lat`, `lon`;
  - trace-контекст через W3C propagation, если доступен;
  - без автоматического retry.
- Клиент создаётся один раз на приложение и закрывается при shutdown.
- Ответ валидируется Pydantic-схемой до использования.
- Адрес берётся из `display_name`, очищается и ограничивается 500 символами.
- Пустой `display_name` или ответ с `error` считается отсутствием адреса.
- HTTP-ошибка, таймаут, сетевая ошибка или невалидный JSON дают
  `INFRA_ERROR` без деталей провайдера.
- Для Nominatim соблюдается лимит не более одного запроса в секунду. Повторные
  запросы по тем же координатам до истечения TTL берутся из кэша.
- Координаты и адрес в логи не пишутся. Фактические события:
  - `reverse_geocode.request_completed` — `status` (`ok`/`empty`),
    `duration_ms`, `cache_hit` (для обычного ответа и кэш-хита);
  - `reverse_geocode.provider_failed` — `status="error"`, `duration_ms`,
    `cache_hit=False`, `error_type` (имя исключения, без текста ошибки и
    координат);
  - use case пишет `reverse_geocode.entering` и
    `reverse_geocode.completed` без координат и адреса.
- Сырые сообщения провайдера, координаты и текст адреса в логи не попадают
  (глобальный `INV-G10`).

## 4. Frontend

- Автозаполнение выполняется по FEAT-009.
- `reverseGeocode` в `eventsApi.ts` обращается к backend с текущим access-токеном.
- Запрос выполняется при появлении двух валидных координат:
  - после клика по карте;
  - после ручного ввода координат.
- Перед запросом действует debounce 600 мс; предыдущий запрос отменяется через
  `AbortController`.
- Ответ не перезаписывает адрес, который пользователь изменил после начала
  запроса.
- Состояния: ожидание, загрузка, успех (адрес подставлен в поле; отдельная
  подпись «успех» не показывается — запрет лишней подписи по FEAT-009),
  ошибка. Ошибка не блокирует отправку.
- При ошибке доступна кнопка «Повторить».
- Значения координат и тексты адресов не логируются.

## 5. Архитектура

| Слой | Компонент | Путь |
|---|---|---|
| Application | Порт обратного геокодера | `app/application/ports.py` |
| Application | Use case | `app/application/use_cases/geocoding.py` |
| Application | DTO ответа | `app/application/dtos.py` |
| Infrastructure | Nominatim-адаптер | `app/infrastructure/geocoding/nominatim.py` |
| Presentation | Схемы | `app/presentation/schemas/geocoding.py` |
| Presentation | Роутер | `app/presentation/routers/geocoding.py` |
| Presentation | DI и сборка | `app/presentation/api/dependencies.py`, `app/presentation/main.py` |

- Роутер тонкий: валидация, вызов use case, формирование ответа.
- Use case принимает порт, логгер и трассер через конструктор.
- Внешний адаптер не импортируется в domain/application.
- Use case создаёт бизнес-спан.

## 6. Конфигурация

- `GEOCODER_BASE_URL` — базовый URL, по умолчанию Nominatim.
- `GEOCODER_PROXY` — необязательный HTTP-прокси для исходящих запросов.
- `GEOCODER_USER_AGENT` — идентификатор приложения для провайдера.
- `GEOCODER_TIMEOUT_SECONDS` — таймаут HTTP-запроса.
- `GEOCODER_MIN_INTERVAL_SECONDS` — минимальный интервал между запросами.
- `GEOCODER_CACHE_TTL_SECONDS` — TTL кэша адресов.

Значения по умолчанию безопасны для локальной разработки. Для production
нужно указать контакт в User-Agent и проверить политику провайдера.

## Инварианты

Инварианты переиспользуют требования разделов 2–6 и
[FEAT-009](009-event-creation.md); глобальные ограничения — в
[AGENTS.md](../../AGENTS.md) (`INV-G*`).

- **INV-F-01.** `GET /api/v2/geocoding/reverse` требует аутентификацию:
  без токена — `401`, неизвестные query-параметры и координаты вне
  диапазонов — `422 VALIDATION_ERROR` (раздел 2).
- **INV-F-02.** Успешный ответ — `200 ReverseGeocodeResponse` с непустым
  `address` до 500 символов, очищенным от управляющих символов; запрос не
  изменяет БД и не создаёт сущностей (разделы 2, 3).
- **INV-F-03.** Пустой `display_name` или ответ с `error` считаются
  отсутствием адреса и дают `404 ADDRESS_NOT_FOUND`. HTTP-ошибка, таймаут,
  сетевая ошибка и невалидный JSON дают безопасный `500 INFRA_ERROR` без
  деталей провайдера (раздел 3; глобальный `INV-G19`).
- **INV-F-04.** Исходящий запрос выполняется только из backend через
  `httpx.AsyncClient` с явным таймаутом: `User-Agent` из настроек,
  `Accept-Language: ru`, `format=jsonv2`, `addressdetails=1`, `lat`, `lon`,
  trace-контекст через W3C propagation; автоматического retry нет (раздел 3;
  глобальный `INV-G08`).
- **INV-F-05.** Ответ провайдера валидируется Pydantic-схемой до
  использования; адрес берётся из `display_name` (раздел 3).
- **INV-F-06.** Повторные запросы по тем же координатам до истечения TTL
  берутся из кэша, в том числе отрицательный результат; частота обращений к
  провайдеру ограничена, для Nominatim — не более одного запроса в секунду
  (разделы 2–3).
- **INV-F-07.** Адаптер логирует только `reverse_geocode.request_completed`
  (`status`, `duration_ms`, `cache_hit`) и
  `reverse_geocode.provider_failed` (`status="error"`, `duration_ms`,
  `cache_hit=False`, `error_type`); use case — `reverse_geocode.entering` и
  `reverse_geocode.completed` без координат и адреса (раздел 3; глобальный
  `INV-G10`).
- **INV-F-08.** Frontend запрашивает адрес только после появления двух
  валидных координат, с debounce 600 мс и отменой предыдущего запроса; ответ
  не перезаписывает введённый пользователем адрес, ошибка не блокирует
  отправку и допускает повтор; координаты и адреса не логируются
  (раздел 4).
- **INV-F-09.** Use case принимает порт, логгер и трассер через конструктор,
  роутер тонкий, внешний адаптер не импортируется в domain/application,
  бизнес-спан создаётся в use case (раздел 5).

## Критерии приёмки

- **AC-01.** Без авторизации эндпоинт возвращает `401`, авторизованный запрос
  обрабатывается (INV-F-01).
- **AC-02.** Корректные координаты возвращают `200` и адрес по контракту;
  адрес очищен и ограничен 500 символами (INV-F-02, INV-F-05).
- **AC-03.** Отсутствие адреса и ответ провайдера с `error` дают
  `404 ADDRESS_NOT_FOUND` (INV-F-03).
- **AC-04.** Координаты вне диапазонов и лишний query-параметр дают
  `422 VALIDATION_ERROR` (INV-F-01).
- **AC-05.** Ошибка порта/провайдера возвращает безопасный `500 INFRA_ERROR`
  без раскрытия провайдера (INV-F-03).
- **AC-06.** Исходящий запрос содержит `User-Agent`, `Accept-Language: ru`,
  параметры Nominatim, `traceparent`, явный таймаут и не выполняет retry
  (INV-F-04).
- **AC-07.** Повторные координаты берутся из кэша, отрицательный результат
  кэшируется, минимальный интервал между запросами соблюдается (INV-F-06).
- **AC-08.** Логируются только события и поля из раздела 3 без координат,
  адреса и текста ошибки (INV-F-07).
- **AC-09.** Frontend подставляет адрес с debounce 600 мс и отменой старого
  запроса, не перезаписывает ручной ввод, показывает безопасную ошибку с
  повтором и не блокирует создание события (INV-F-08).
- **AC-10.** Запрос не изменяет БД; эндпоинт защищён общим rate limit
  (INV-F-02, INV-F-06).
- **AC-11.** Параметры провайдера, прокси, User-Agent, таймаут, интервал и
  TTL задаются через `get_settings()`; клиент создаётся один раз на
  приложение и закрывается при shutdown (INV-F-04, INV-F-05).
- **AC-12.** Роутер тонкий, use case создаёт спан, адаптер не импортируется в
  domain/application (INV-F-09).
- **AC-13.** Тесты API и адаптера, а также frontend-тесты проходят
  (INV-F-01…INV-F-09).

## Доказательства

Пути указаны от корня репозитория.

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-01 | `tests/integration/test_geocoding_api.py::test_reverse_geocode_requires_auth`; `app/presentation/api/dependencies.py` (`PrincipalDep`) | тест + код | подтверждено |
| AC-02 | INV-F-02, INV-F-05 | `tests/integration/test_geocoding_api.py::test_reverse_geocode_returns_address`, `test_reverse_geocode_sanitizes_and_bounds_address`; `tests/integration/test_nominatim_adapter.py::test_nominatim_returns_address_and_sends_user_agent`, `test_nominatim_bounds_address_to_500_characters` (499/500/501); `tests/integration/test_geocoding_use_case.py::test_reverse_geocode_use_case_sanitizes_and_truncates_address`; `app/application/use_cases/geocoding.py` (`sanitize_string`); `app/presentation/schemas/geocoding.py` (`max_length=500`) | тест + код | подтверждено |
| AC-03 | INV-F-03 | `tests/integration/test_geocoding_api.py::test_reverse_geocode_not_found`; `tests/integration/test_nominatim_adapter.py::test_nominatim_negative_cache_returns_none` (`error`), `test_nominatim_missing_or_empty_display_name_returns_none` (нет поля, пустая и пробельная строка); `tests/integration/test_geocoding_use_case.py::test_reverse_geocode_use_case_rejects_empty_address` | тест | подтверждено |
| AC-04 | INV-F-01 | `tests/integration/test_geocoding_api.py::test_reverse_geocode_validates_query` (координата 91 и лишний параметр) | тест | подтверждено |
| AC-05 | INV-F-03 | `tests/integration/test_geocoding_api.py::test_reverse_geocode_provider_failure_is_safe`; `tests/integration/test_nominatim_adapter.py::test_nominatim_http_error_is_infra_error`, `test_nominatim_timeout_is_infra_error`, `test_nominatim_invalid_json_is_infra_error` | тест | подтверждено |
| AC-06 | INV-F-04 | `tests/integration/test_nominatim_adapter.py::test_nominatim_returns_address_and_sends_user_agent` (`User-Agent`, `Accept-Language`, `format`, `addressdetails`, `lat`, `lon`), `test_nominatim_injects_traceparent_from_active_span`, `test_nominatim_builds_client_with_configured_timeout_and_proxy` (явный таймаут и прокси), `test_nominatim_http_error_is_infra_error`, `test_nominatim_timeout_is_infra_error` (ровно один запрос — retry нет) | тест | подтверждено |
| AC-07 | INV-F-06 | `tests/integration/test_nominatim_adapter.py::test_nominatim_caches_repeated_coordinates`, `test_nominatim_negative_cache_returns_none`, `test_nominatim_logs_empty_result_without_coordinates` (отрицательный кэш пустого адреса), `test_nominatim_enforces_minimum_interval` | тест | подтверждено |
| AC-08 | INV-F-07 | `tests/integration/test_nominatim_adapter.py::test_nominatim_logs_completed_and_cache_hit_without_coordinates`, `test_nominatim_logs_empty_result_without_coordinates`, `test_nominatim_logs_provider_failure_without_coordinates` (состав полей и отсутствие координат/адреса); `tests/integration/test_geocoding_use_case.py::test_reverse_geocode_use_case_logs_and_creates_span_without_coordinates` (`entering`/`completed` без координат и адреса) | тест | подтверждено |
| AC-09 | INV-F-08 | `frontend/src/features/events/EventCreatePage.test.tsx` (`подставляет адрес по координатам из query`, `откладывает запрос геокодера на 600 мс`, `отменяет устаревший запрос геокодера при изменении координат`, `не перезаписывает адрес, введённый после выбора точки`, `показывает ошибку геокодера и позволяет повторить запрос`, `разрешает отправить форму после ошибки геокодера`); `frontend/src/features/events/eventsApi.test.ts` (`запрашивает адрес по координатам`, `распознаёт отмену запроса и не раскрывает сырые ошибки`) | тест | подтверждено |
| AC-10 | INV-F-02, INV-F-06 | `app/application/use_cases/geocoding.py` (нет обращений к репозиторию/БД); `app/presentation/main.py` (`RateLimitMiddleware`); `tests/integration/test_geocoding_api.py::test_reverse_geocode_is_rate_limited` (429 после N запросов, `RATE_LIMIT_EXCEEDED`, `trace_id`, `Retry-After`); `tests/integration/test_rate_limit.py::test_default_rate_limit_scope_applies_to_public_endpoints` | код + тест | подтверждено |
| AC-11 | INV-F-04, INV-F-05 | `app/infrastructure/config.py` (`GEOCODER_*`); `app/presentation/main.py` (создание и закрытие адаптера в lifespan); `app/infrastructure/geocoding/nominatim.py` (`_get_client`, `close`); `tests/integration/test_geocoding_api.py::test_geocoder_settings_defaults`, `test_geocoder_settings_read_from_environment`, `test_create_app_wires_geocoder_settings`, `test_app_shutdown_closes_geocoder_client`; `tests/integration/test_nominatim_adapter.py::test_nominatim_builds_client_with_configured_timeout_and_proxy`; `tests/integration/test_health.py::test_lifespan_shutdown_cancels_cleanup_and_releases_resources` | тест + код | подтверждено |
| AC-12 | INV-F-09 | `app/presentation/routers/geocoding.py`, `app/application/use_cases/geocoding.py` (`execute`), `app/application/ports.py` (`ReverseGeocoder`); `tests/integration/test_geocoding_use_case.py::test_reverse_geocode_use_case_logs_and_creates_span_without_coordinates` (спан `use_case.reverse_geocode`) | код + тест | подтверждено |
| AC-13 | INV-F-01…INV-F-09 | `tests/integration/test_geocoding_api.py` (11 тестов), `tests/integration/test_nominatim_adapter.py` (18 тестов), `tests/integration/test_geocoding_use_case.py` (6 тестов); `frontend/src/features/events/EventCreatePage.test.tsx`, `frontend/src/features/events/eventsApi.test.ts`; прогон 2026-12-28 | тест | подтверждено |

## Пробелы и расхождения доказательств

Открытых пробелов нет. E2E-тесты намеренно используют мок `reverseGeocode` и
не вызывают внешний Nominatim; это ограничение среды, а не незакрытый
критерий.

## 7. Проверки

- Интеграционные тесты API:
  - без авторизации — `401`;
  - корректные координаты — `200` и адрес;
  - отсутствие результата — `404 ADDRESS_NOT_FOUND`;
  - неверные координаты и лишний параметр — `422`;
  - ошибка порта — безопасный `500`.
- Тесты адаптера с mock transport:
  - успешный ответ;
  - пустой ответ и `error`;
  - таймаут/HTTP-ошибка/невалидный JSON;
  - кэш и минимальный интервал;
  - граница 500 символов (499/500/501);
  - наличие User-Agent и W3C `traceparent`;
  - события логирования без координат, включая `status=empty`;
  - создание клиента с явным таймаутом и прокси, закрытие клиента.
- Тесты use case:
  - очистка и ограничение адреса;
  - `404` для пустого адреса;
  - спан и события `entering`/`completed` без координат и адреса.
- Тесты конфигурации и жизненного цикла:
  - значения и env-переопределения `GEOCODER_*`;
  - передача настроек в адаптер при сборке приложения;
  - закрытие клиента при shutdown.
- Rate limit:
  - `/api/v2/geocoding/reverse` отвечает `429` после исчерпания
    default-лимита.
- Frontend:
  - автозаполнение после выбора точки;
  - debounce и отмена старого запроса;
  - пользовательский ввод не перезаписывается;
  - ошибка не блокирует форму;
  - отсутствие координат в логах.

## 8. Не входит

- прямой геокодинг и поиск точки по адресу;
- автодополнение адресов;
- выбор провайдера в UI;
- сохранение адреса в отдельной таблице;
- заполнение `place_name` из провайдера.
