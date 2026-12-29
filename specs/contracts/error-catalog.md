# Контракт ошибок API v2 (error catalog)

## Метаданные

- **Статус:** Active
- **Дата:** 2026-12-15
- **Дата ревизии:** 2026-12-29
- **Область:** `/api/v2/*`, `/health`, `/ready`
- **Связанные документы:** RFC-005 (формат ошибок), RFC-003 (FastAPI/валидация),
  RFC-010 (идемпотентность), RFC-013 (rate limiting),
  `specs/contracts/api-v2.md`, [FEAT-001](../features/001-events-and-map.md)
- **Нормативность:** этот документ является источником истины по кодам ошибок;
  `message` и тексты исключений фреймворка — нет.

## 1. Общие правила

1. Любой ответ с ошибкой (кроме probe-ответа `/ready`, см. раздел 8) имеет единый
   JSON-формат:

   ```json
   {
     "error_code": "STRING_CODE",
     "message": "Человекочитаемое сообщение",
     "details": null,
     "trace_id": "0af7651916cd43dd8448eb211c80319c"
   }
   ```

2. Поля:
   - `error_code` — стабильный машинный код в `UPPER_SNAKE_CASE`. Клиенты обязаны
     принимать решения по нему, а не по `message`.
   - `message` — человекочитаемое сообщение (в основном на русском). Может меняться
     без изменения версии API; не предназначено для машинного разбора.
   - `details` — `null` или объект с дополнительными данными. Состав полей зависит от
     кода ошибки. Клиенты должны игнорировать неизвестные поля `details`.
   - `trace_id` — идентификатор трассы OpenTelemetry (32 hex-символа) либо `null`,
     если валидный спан отсутствует. Используется для корреляции с логами; не путать
     с `X-Request-ID`.
3. Ответ никогда не содержит stack trace, SQL, SQLSTATE, имена внутренних функций и
   значения введённых паролей/токенов (INV-G19, RFC-005).
4. `details` ошибок валидации содержит только `loc` и `msg`; `input` и `ctx` не
   возвращаются и не логируются (INV-05-04).
5. `error_code` стабилен в пределах мажорной версии API (`v2`). Добавление нового
   кода — обратно совместимое изменение; переименование/удаление — только в `v3`.
6. Все ошибки логируются с `trace_id` (INV-G20). Уровень логирования: 4xx —
   `warning`, 5xx и неперехваченные исключения — `error` (с `exc_info=True` для
   внутренних ошибок).

## 2. Коды HTTP-ошибок

| `error_code` | HTTP | Когда возникает | `details` | Retryable |
|---|---:|---|---|---|
| `BAD_REQUEST` | 400 | Общий маппинг `HTTPException` 400; бизнес-кодом сейчас не выбрасывается | `null` | нет |
| `IDEMPOTENCY_KEY_REQUIRED` | 400 | Маршрут включён в `IDEMPOTENCY_REQUIRED_PATHS`, но заголовок `Idempotency-Key` отсутствует | `null` | нет |
| `INVALID_IDEMPOTENCY_KEY` | 400 | `Idempotency-Key` не соответствует `^[\x21-\x7e]{1,255}$` | `null` | нет |
| `INVALID_CURSOR` | 400 | Курсор пагинации списка неверный или не соответствует фильтрам/сортировке | `null` | нет |
| `NOT_AUTHENTICATED` | 401 | Нет корректного `Authorization` или схема не `Bearer`/`Token` | `null` | нет |
| `INVALID_CREDENTIALS` | 401 | Неизвестный логин или неверный пароль при `/login` (единый ответ) | `null` | нет |
| `TOKEN_EXPIRED` | 401 | JWT access/refresh истёк (аутентификация, `/token/refresh`, `/token/verify`) | `null` | нет |
| `TOKEN_INVALID` | 401 | Невалидная подпись/формат JWT, отозванный refresh, отсутствие outstanding-записи, гонка ротации | `null` | нет |
| `TOKEN_TYPE_INVALID` | 401 | Refresh-токен передан как Bearer-access; access-токен передан в `/token/refresh` | `null` | нет |
| `INVALID_API_KEY` | 401 | API-ключ из схемы `Token` не найден | `null` | нет |
| `FORBIDDEN` | 403 | Общий маппинг `HTTPException` 403; также доступ к изменению чужого события | `null` | нет |
| `USER_INACTIVE` | 403 | Учётная запись деактивирована (`is_active=false`) | `null` | нет |
| `ADMIN_REQUIRED` | 403 | Доступ к `/api/v2/admin/*` для пользователя, не входящего в `ADMIN_USERNAMES` | `null` | нет |
| `NOT_FOUND` | 404 | Неизвестный маршрут или общий `HTTPException` 404 | `null` | нет |
| `USER_NOT_FOUND` | 404 | Валидный токен/ключ указывает на отсутствующего пользователя (аутентификация, `/user/me`, `PATCH /profile`) или публичный профиль по username не найден | `null` | нет |
| `PROFILE_NOT_FOUND` | 404 | У пользователя нет профиля (`GET /user/me`, публичный профиль) | `null` | нет |
| `API_KEY_NOT_FOUND` | 404 | У пользователя нет API-ключа (`GET`/`DELETE /user/api-key`) | `null` | нет |
| `EVENT_NOT_FOUND` | 404 | Событие не найдено | `null` | нет |
| `SPORT_TYPE_NOT_FOUND` | 404 | Вид спорта не найден или неактивен | `{"field":"sport_type_id"}` | нет |
| `ADDRESS_NOT_FOUND` | 404 | Обратное геокодирование не нашло адрес для координат | `null` | нет |
| `PARTICIPATION_NOT_FOUND` | 404 | Активный отклик пользователя на событие не найден | `null` | нет |
| `NOTIFICATION_NOT_FOUND` | 404 | Уведомление не найдено или принадлежит другому пользователю | `null` | нет |
| `COMMUNITY_NOT_FOUND` | 404 | Сообщество не найдено | `null` | нет |
| `COMMUNITY_MEMBERSHIP_NOT_FOUND` | 404 | Участие пользователя в сообществе не найдено | `null` | нет |
| `WORKOUT_NOT_FOUND` | 404 | Тренировка не найдена или принадлежит другому пользователю | `null` | нет |
| `RATING_FIELD_NOT_FOUND` | 404 | Поле коэффициента вида не найдено (`/api/v2/admin/sport-fields/{id}`) | `null` | нет |
| `PARTICIPANT_CATEGORY_NOT_FOUND` | 404 | Категория участника не найдена (`/api/v2/admin/categories/{id}`) | `null` | нет |
| `RATING_TITLE_NOT_FOUND` | 404 | Титул рейтинга не найден (`/api/v2/admin/rating-titles/{id}`) | `null` | нет |
| `WORKOUT_IMPORT_UNSUPPORTED_FORMAT` | 422 | Импорт тренировки: расширение файла не `gpx`/`tcx`/`fit` | `{"field":"file"}` | нет |
| `WORKOUT_IMPORT_INVALID_FILE` | 422 | Импорт тренировки: файл пуст, повреждён или не содержит обязательных данных (время, дистанция, GPS для GPX, корректный пульс); `reason` — внутренний код для логов/трейсинга | `{"field":"file","reason":"<код>"}` | нет |
| `METHOD_NOT_ALLOWED` | 405 | HTTP-метод не поддерживается маршрутом | `null` | нет |
| `USERNAME_TAKEN` | 409 | Регистрация: `username` уже занят | `{"field":"username"}` | нет |
| `EMAIL_TAKEN` | 409 | Регистрация: `email` уже занят (после нормализации к lower-case) | `{"field":"email"}` | нет |
| `RESOURCE_CONFLICT` | 409 | Гонка при вставке пользователя: `IntegrityError` по уникальному индексу | `null` | нет |
| `CONFLICT` | 409 | Общий маппинг `HTTPException` 409; бизнес-кодом сейчас не выбрасывается | `null` | нет |
| `IDEMPOTENCY_KEY_REUSED` | 409 | Тот же `Idempotency-Key` и scope использован с другим методом/путём/query/телом | `null` | нет (нужен новый ключ) |
| `IDEMPOTENCY_KEY_IN_PROGRESS` | 409 | Ключ зарезервирован другим запросом, ответ ещё не сохранён | `null` | да, через `Retry-After: 1` |
| `EVENT_FULL` | 409 | Достигнут `max_participants` события | `{"max_participants": <int>}` | нет |
| `EVENT_ENDED` | 409 | Событие уже завершено | `null` | нет |
| `EVENT_CAPACITY_CONFLICT` | 409 | Новый `max_participants` меньше числа активных участников | `{"participants_count": <int>}` | нет |
| `COMMUNITY_OWNER_CONFLICT` | 409 | Попытка удалить, понизить или заставить покинуть владельца сообщества | `null` | нет |
| `RATING_FIELD_EXISTS` | 409 | Поле `(sport, metric)` уже существует | `null` | нет |
| `PARTICIPANT_CATEGORY_EXISTS` | 409 | Категория с таким кодом или названием уже существует | `null` | нет |
| `PARTICIPANT_CATEGORY_IN_USE` | 409 | Категорию нельзя удалить: она назначена хотя бы одному профилю | `null` | нет |
| `RATING_TITLE_EXISTS` | 409 | Титул с такими `(sport, min_points)` или `(sport, title)` уже существует | `null` | нет |
| `PAYLOAD_TOO_LARGE` | 413 | Тело запроса превышает `MAX_BODY_SIZE_BYTES` (`BodyLimitMiddleware`); для `POST /api/v2/workouts/import` действует `WORKOUT_IMPORT_MAX_BYTES` (20 МБ) | `{"limit_bytes": <int>}` | нет (уменьшить тело) |
| `VALIDATION_ERROR` | 422 | Ошибка схемы запроса (типы, длины, форматы, лишние поля, невалидный JSON) | `{"errors":[{"loc":[...],"msg":"..."}]}` | нет |
| `INVALID_TIME_ZONE` | 422 | `PATCH /user/profile`, создание или изменение события: значение `time_zone` не является валидным IANA-именем | `{"field":"time_zone"}` | нет |
| `PASSWORD_TOO_LONG` | 422 | Защитный код адаптера пароля (>72 байт UTF-8); через HTTP обычно перехватывается раньше как `VALIDATION_ERROR` | `{"field":"password"}` | нет |
| `RATE_LIMIT_EXCEEDED` | 429 | Превышен лимит запросов в окне 60 секунд | `{"retry_after_seconds": <number>}` | да, через `Retry-After` |
| `INTERNAL_ERROR` | 500 | Неперехваченное исключение (fallback-обработчик) | `null` | да, с backoff (и лучше с идемпотентным ключом) |
| `INFRA_ERROR` | 500 | Базовый код `InfraError`; используется для инфраструктурных сбоев/ошибок старта | зависит | да |

### 2.1 Общий маппинг `StarletteHTTPException`

Для `HTTPException`, не обработанных бизнес-кодом:

| HTTP | `error_code` |
|---:|---|
| 400 | `BAD_REQUEST` |
| 401 | `NOT_AUTHENTICATED` |
| 403 | `FORBIDDEN` |
| 404 | `NOT_FOUND` |
| 405 | `METHOD_NOT_ALLOWED` |
| 409 | `CONFLICT` |
| 413 | `PAYLOAD_TOO_LARGE` |
| 429 | `RATE_LIMIT_EXCEEDED` |
| прочие | `HTTP_ERROR` |

## 3. Формат ошибок валидации (`VALIDATION_ERROR`)

```json
{
  "error_code": "VALIDATION_ERROR",
  "message": "Ошибка валидации данных",
  "details": {
    "errors": [
      {
        "loc": ["body", "password"],
        "msg": "String should have at least 8 characters"
      }
    ]
  },
  "trace_id": "1da68d69af3e8da0036dcbe587abaaed"
}
```

Правила:

- `loc` — путь до поля: `["body", "field"]`, `["path", "param"]` и т.п.
- `msg` — сообщение Pydantic (может быть на английском).
- `input`, `ctx`, значения паролей и токенов не возвращаются (INV-05-04).
- `details.errors` не пустой только для ошибок валидации.

## 4. Формат прочих ошибок

### 429 `RATE_LIMIT_EXCEEDED`

```json
{
  "error_code": "RATE_LIMIT_EXCEEDED",
  "message": "Превышен лимит запросов; повторите позже",
  "details": {"retry_after_seconds": 52.7},
  "trace_id": "9bdd350d3681cd5eae8f9c7b26a0bf6d"
}
```

Заголовок `Retry-After` — целое число секунд (RFC 9110), округление вверх;
`details.retry_after_seconds` — уточняющее дробное значение для UI.

### 409 `IDEMPOTENCY_KEY_IN_PROGRESS`

Заголовок `Retry-After: 1`. Ответ не содержит сохранённого тела, так как операция
ещё выполняется.

### 401/403/404 — безопасность

Сообщения типа `INVALID_CREDENTIALS` не раскрывают, существует ли пользователь.
Разные коды `USER_NOT_FOUND`/`USER_INACTIVE` возможны только после успешной
криптографической проверки токена или API-ключа.

## 5. Логирование ошибок

| Событие | Уровень | Примечание |
|---|---|---|
| `validation.failed` | warning | `path`, `details` (только `loc`/`msg`) |
| `http.error` | warning | `path`, `status_code` |
| `app_error` | warning (4xx) / error (5xx) | `error_code`, `status_code`, `path`; для 5xx — `exc_info=True` |
| `unhandled_error` | error | `path`; `exc_info=True` |
| `request.failed` | error | `status_code=500`, `duration_ms`; `exc_info=True` (необработанное исключение в `RequestContextMiddleware`) |
| `rate_limit.exceeded` | warning | `client_ip_hash`, `path`, `scope`, `retry_after` |
| `request.too_large` | warning | `path`, `limit_bytes` |
| `idempotency.error` | warning | `error_code`, `status_code`, `path` (ошибки middleware: `IDEMPOTENCY_KEY_REQUIRED`, `INVALID_IDEMPOTENCY_KEY`, `IDEMPOTENCY_KEY_REUSED`, `IDEMPOTENCY_KEY_IN_PROGRESS`) |
| `idempotency.key_reused` | warning | `path` |
| `idempotency.in_progress` | info | `path` |
| `idempotency.replayed` | info | `path`, `status_code` |
| `idempotency.store_failed` | error | `exc_info=True` |
| `idempotency.delete_failed` | warning | `exc_info=True` |
| `idempotency.purged` | info | `removed` |
| `idempotency.purge_failed` | warning | `exc_info=True` |
| `ready.db_check_failed` | error | `exc_info=True` (проверка готовности БД в `CheckReadinessUseCase`) |

Все записи получают `trace_id`/`span_id` через processor логирования (RFC-001,
INV-G07). `request_id`, `method`, `path` из `RequestContextMiddleware` также
попадают в логи через contextvars.

`Idempotency-Key`, тело запроса и `Authorization` не логируются. `idempotency.error`
пишется для каждого ошибочного ответа middleware идемпотентности (включая
`_send_error`); успешные replay/ожидания логируются отдельными событиями выше.

## 6. Ошибки вне HTTP-контура

| Код | Где | Поведение |
|---|---|---|
| `JWT_KEYS_MISSING` | `ensure_key_pair` при старте в production | `InfraError`; приложение не стартует (fail-fast) |
| `JWT_KEY_PAIR_INCOMPLETE` | `ensure_key_pair` при наличии только одного файла ключа | `InfraError`; приложение не стартует |
| `INFRA_ERROR` | базовый класс `InfraError` | может быть перехвачен обработчиком `AppError` и отдан как 500 |
| ошибка валидации настроек Pydantic | `Settings`/`create_app` | приложение не стартует; клиенту не отдаётся |

## 7. Политика изменения кодов

- Новый код добавляется в этот каталог и в код одновременно; он не должен менять
  смысл существующего кода.
- Удаление/переименование `error_code`, изменение HTTP-статуса существующей ошибки —
  ломающее изменение, только в `/api/v3`.
- Тексты `message` могут уточняться; для framework-ошибок (`NOT_FOUND`,
  `METHOD_NOT_ALLOWED`) они сейчас английские и не считаются стабильными.
- Клиентам рекомендуется обрабатывать неизвестный `error_code` как общий 4xx/5xx и
  показывать `message` как fallback.

## 8. Известные расхождения и TODO

1. **`/ready` 503.** Probe-ответ `{"status":"unavailable","database":"error"}` не
   соответствует RFC-005; это отдельный контракт readiness-проб.
2. **`message` для одного кода может различаться.** Например, `TOKEN_INVALID` имеет
   разные сообщения в аутентификации, refresh и verify. Это допустимо, так как
   `message` не является машиночитаемым контрактом; при желании можно унифицировать.
3. **`PASSWORD_TOO_LONG`.** В HTTP-контуре защита обычно срабатывает как
   `VALIDATION_ERROR` (проверка байтовой длины в схеме); код остаётся защитой адаптера
   для прямых вызовов.
4. **`BAD_REQUEST`, `CONFLICT`.** Присутствуют как общий маппинг `HTTPException`, но
   бизнес-сценарии их не выбрасывают. `FORBIDDEN` используется и бизнес-сценариями
   (чужое событие, отсутствие членства в сообществе, недостаточно прав роли).
5. **`HTTP_ERROR`.** Fallback для непокрытых статусов; при появлении новых статусов
   нужно добавлять явный код в этот каталог.
