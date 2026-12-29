# API v2 — контракт HTTP

## Метаданные

- **Статус:** Active
- **Дата:** 2026-12-15
- **Дата ревизии:** 2026-12-29
- **Базовый путь:** `/api/v2`; служебные `/health`, `/ready`, `/docs`, `/redoc`, `/openapi.json`
- **Формат:** JSON (`application/json`), UTF-8
- **Связанные документы:** RFC-003 (FastAPI), RFC-005 + `error-catalog.md`
  (ошибки), RFC-010 (идемпотентность), RFC-013 (безопасность/rate limit),
  `specs/architecture/ADR-001-architecture-and-boundaries.md`,
  `specs/architecture/ADR-002-data-model.md`,
  [FEAT-001](../features/001-events-and-map.md),
  [FEAT-002](../features/002-public-profile.md),
  [FEAT-003](../features/003-notifications.md),
  [FEAT-004](../features/004-communities-federations.md),
  [FEAT-005](../features/005-workouts.md),
  [FEAT-006](../features/006-ratings.md),
  [FEAT-009](../features/009-event-creation.md),
  [FEAT-010](../features/010-reverse-geocoding.md),
  [FEAT-014](../features/014-workouts-import-analysis.md),
  [FEAT-015](../features/015-ratings-leaderboard.md)
- **Нормативность:** этот документ описывает внешний контракт. Автогенерируемая
  OpenAPI-схема (`/openapi.json`, когда документация включена) должна соответствовать
  ему; при расхождении приоритет у этого документа до исправления кода/схемы.

## 1. Общие соглашения

- Идентификаторы — UUID в строковом виде; даты/время — ISO 8601 в UTC с суффиксом `Z`
  (например, `2026-12-15T12:00:00Z`).
- Тела запросов и ответов — JSON-объекты. Body- и response-схемы строгие:
  `strict=True`, `extra="forbid"`. Query-модели используют `strict=False`
  (FastAPI передаёт значения из строки запроса) и `extra="forbid"`.
  Неизвестные поля запроса → `422 VALIDATION_ERROR`.
- Строковые поля запросов, у которых в схеме включён `str_strip_whitespace`, лишаются
  ведущих/замыкающих пробелов. Это распространяется и на поле `password` (см. раздел 12).
- Все успешные ответы возвращают ресурс в корне тела (без обёртки `success/data`).
  Ошибки — по RFC-005 (`error_code`, `message`, `details`, `trace_id`), см.
  [error-catalog.md](error-catalog.md).
- Успешные ответы не используют `204`: тело есть у всех эндпоинтов.
- Все временные метки в БД и ответах — timezone-aware UTC (INV-G17).

### Пагинация

- Все list-эндпоинты возвращают страницу:
  `{"items": [...], "next_cursor": string | null, "has_more": bool}`.
- `limit` по умолчанию `20`, допустимый диапазон `1…100`.
- `cursor` непрозрачен. Клиент передаёт значение `next_cursor`.
- Неверный курсор → `400 INVALID_CURSOR`.
- Сортировка событий по умолчанию: `starts_at ASC, id ASC`;
  доступны `sort=starts_at|created_at` и `order=asc|desc`.
- Сортировка видов спорта: `sort_order ASC, id ASC`.
- Сортировка участников: `created_at ASC, id ASC`.
- Сортировка уведомлений: `created_at DESC, id DESC`.
- Сортировка сообществ: `name ASC, id ASC`.
- Сортировка участников сообщества: `created_at ASC, id ASC`.
- Сортировка тренировок: `started_at DESC, id DESC`.
- Сортировка рейтинга: `score DESC, user_id ASC`.
- Общее число записей не возвращается.
- Существующие эндпоинты профиля, API-ключей и токенов формат не меняют.

### Префиксы

| Префикс | Назначение |
|---|---|
| `/api/v2/auth/*` | регистрация, логин, logout |
| `/api/v2/token/*` | refresh, verify |
| `/api/v2/user/*` | текущий пользователь, профиль, API-ключи |
| `/api/v2/events/*` | события, поиск, отклики и участники |
| `/api/v2/geocoding/*` | обратное геокодирование адреса события |
| `/api/v2/sport-types` | справочник видов спорта |
| `/api/v2/users/*` | публичные профили пользователей |
| `/api/v2/notifications/*` | in-app уведомления |
| `/api/v2/communities/*` | группы, сообщества и федерации |
| `/api/v2/workouts/*` | тренировки пользователя |
| `/api/v2/ratings/*` | рейтинги и leaderboard |
| `/health`, `/ready` | liveness/readiness пробы |

## 2. Аутентификация и авторизация

### 2.1 Схемы

Поддерживаются две схемы в заголовке `Authorization`:

```http
Authorization: Bearer <access_jwt>
Authorization: Token <api_key>
```

- Схема (`Bearer`/`Token`) сравнивается регистронезависимо (RFC 7235).
- Отсутствие заголовка, неизвестная схема или пустые credentials → `401 NOT_AUTHENTICATED`.
- `Bearer`: принимается только access-токен; refresh-токен → `401 TOKEN_TYPE_INVALID`.
  Истёкший токен → `401 TOKEN_EXPIRED`; невалидная подпись/формат → `401 TOKEN_INVALID`.
- `Token`: ключ ищется в `api_tokens`; неизвестный/отозванный ключ → `401 INVALID_API_KEY`.
- После успешного извлечения идентификатора пользователь проверяется в БД:
  отсутствует → `404 USER_NOT_FOUND`; `is_active=false` → `403 USER_INACTIVE`.
- Обе схемы дают одинаковый субъект (`CurrentPrincipal`): `user_id`, `username`,
  `auth_method` (`jwt` или `api_key`). Разделения прав/скоупов у API-ключей сейчас нет.
- OpenAPI/Swagger UI публикуют две альтернативные security-схемы: `BearerAuth`
  (HTTP Bearer, JWT) и `TokenAuth` (apiKey в заголовке `Authorization`). В Swagger UI
  авторизуйте одну схему: для `BearerAuth` вставьте JWT без префикса `Bearer `,
  для `TokenAuth` введите полное значение `Token <api_key>`.
- Защищённые эндпоинты: `POST /auth/logout`, `GET /user/me`,
  `PATCH /user/profile`, `GET|POST|DELETE /user/api-key`, `POST /events`,
  `PATCH /events/{event_id}`, `DELETE /events/{event_id}`,
  `POST /events/{event_id}/participants`,
  `DELETE /events/{event_id}/participants/me`,
  `GET /events/{event_id}/participants`,
  `GET /geocoding/reverse`,
  `POST /communities`, `PATCH|DELETE /communities/{community_id}`,
  `POST /communities/{community_id}/members`,
  `DELETE /communities/{community_id}/members/me`,
  `PATCH|DELETE /communities/{community_id}/members/{user_id}`,
  `POST /communities/{community_id}/ownership`,
  `GET /notifications`, `GET /notifications/unread-count`,
  `PATCH /notifications/{notification_id}/read`,
  `POST /notifications/read-all`,
  `POST /workouts`, `POST /workouts/import`, `GET /workouts`,
  `GET /workouts/summary`,
  `GET|PATCH|DELETE /workouts/{workout_id}`,
  `GET /ratings/me`.
- Публичные эндпоинты: `POST /auth/register`, `POST /auth/login`,
  `POST /token/refresh`, `POST /token/verify`, `GET /sport-types`,
  `GET /events`, `GET /events/{event_id}`, `GET /users/{username}`,
  `GET /communities`, `GET /communities/{community_id}`,
  `GET /communities/{community_id}/members`,
  `GET /ratings/leaderboard`,
  `/health`, `/ready`.
  Заголовок `Authorization` на публичных эндпоинтах не требуется и не проверяется
  (исключение: он может использоваться idempotency-middleware для определения scope).

### 2.2 JWT

- Алгоритм: `RS256`.
- Пара RSA-ключей задаётся `JWT_PRIVATE_KEY_PATH`/`JWT_PUBLIC_KEY_PATH`.
  В production ключи обязаны существовать заранее (fail-fast), автогенерация запрещена.
- `iss` = `waytorest-api`; проверяется при декодировании.
- Обязательные claims: `exp`, `iat`, `sub`, `jti`, `token_type`, `username`.

| Claim | Тип | Значение |
|---|---|---|
| `iss` | string | `waytorest-api` |
| `sub` | UUID string | идентификатор пользователя |
| `username` | string | имя пользователя на момент выдачи |
| `jti` | UUID string | уникальный идентификатор JWT |
| `token_type` | string | `access` или `refresh` |
| `iat`, `exp` | numeric date | время выдачи/истечения, UTC |

- TTL access: `JWT_ACCESS_TOKEN_MINUTES` (по умолчанию 15, допустимо 1…1440).
- TTL refresh: `JWT_REFRESH_TOKEN_HOURS` (по умолчанию 24, допустимо 1…24).
- Refresh-токены учитываются в `outstanding_tokens` по `jti`; access-токены не хранятся.
- `kid` не используется: замена ключей инвалидирует все ранее выданные токены
  (см. раздел 12).
- `POST /auth/logout` отзывает refresh-токены, но не уже выданные access-токены:
  они действуют до `exp` (stateless JWT, контролируется коротким TTL).

### 2.3 Жизненный цикл refresh-токена

1. `POST /auth/login` выдаёт пару токенов и записывает `jti` refresh-токена в
   `outstanding_tokens`.
2. `POST /token/refresh` проверяет подпись, `token_type=refresh`, `iss`, `exp`,
   наличие активной outstanding-записи, её принадлежность пользователю и `is_active`
   пользователя.
3. При успехе старый `jti` добавляется в `blacklisted_tokens`, затем выдаётся новая
   пара и новый outstanding.
4. Повторное использование старого refresh-токена → `401 TOKEN_INVALID`.
   При конкурентной ротации выигрывает один запрос, остальные получают
   `401 TOKEN_INVALID`.
5. `POST /auth/logout` добавляет все активные outstanding-токены пользователя в
   blacklist; повторный logout возвращает `revoked_tokens` (0 или больше).

## 3. API-ключи

- Генерируются приложением через `secrets.token_urlsafe(40)` (URL-safe base64, обычно
  54 символа). В `api_tokens.key_hash` хранится только SHA-256 секрета; сырой ключ
  не сохраняется и не может быть получен повторно через API.
- При регистрации ключ не создаётся. Ключ выпускается только явным
  `POST /api/v2/user/api-key`, в ответе которого сырой секрет возвращается **один раз**.
- Формат заголовка: `Authorization: Token <key>`.
- У пользователя по логике приложения один актуальный ключ: `POST /user/api-key`
  в одной транзакции UoW удаляет все прежние и выдаёт новый (`201`),
  `DELETE /user/api-key` удаляет все ключи пользователя. `GET /user/api-key`
  возвращает только метаданные (`created_at`) последнего созданного ключа.
- Уникальность по `user_id` на уровне БД не закреплена (см. ADR-002).
- API-ключ не имеет ограниченных прав/scopes и действует от имени всего пользователя.
- `POST`/`DELETE` ключа не отзывают JWT-токены и наоборот.
- Если `POST /api-key` выполнен с `Idempotency-Key`, сохранённый ответ (с сырым
  ключом) может быть возвращён повторно в пределах TTL идемпотентности; это тот же
  результат операции, а не повторная выдача секрета.

## 4. Идемпотентность (`Idempotency-Key`)

Область применения: `POST`, `PUT`, `PATCH` — для любого маршрута, если передан
заголовок `Idempotency-Key`.

- Формат значения: `^[\x21-\x7e]{1,255}$` (печатный ASCII без пробелов, 1…255 символов).
  Невалидное значение → `400 INVALID_IDEMPOTENCY_KEY`.
- `Idempotency-Key` необязателен по умолчанию. Список операций, где он обязателен,
  задаётся `IDEMPOTENCY_REQUIRED_PATHS` в формате `"METHOD /path"`; при отсутствии
  заголовка на такой операции → `400 IDEMPOTENCY_KEY_REQUIRED`.
- Ключ привязан к scope:
  - `user:<uuid>` — для валидных `Bearer`/`Token` credentials;
  - `anon:<client_ip>` — для анонимных запросов или невалидных credentials.
- Fingerprint запроса: SHA-256 от метода, пути, query-строки и тела. Тело читается
  полностью (в пределах `MAX_BODY_SIZE_BYTES`).
- Поведение:

| Ситуация | Ответ |
|---|---|
| Ключ и fingerprint совпадают, операция завершена | Сохранённый статус/тело/заголовки; добавляется `Idempotent-Replayed: true` |
| Ключ и fingerprint совпадают, но ответ ещё не сохранён | `409 IDEMPOTENCY_KEY_IN_PROGRESS`, `Retry-After: 1` |
| Ключ тот же, fingerprint отличается | `409 IDEMPOTENCY_KEY_REUSED` |
| Ключ уже истёк (TTL) | Запись удаляется, запрос выполняется заново |

- TTL по умолчанию 24 часа (`IDEMPOTENCY_TTL_HOURS`); истёкшие записи удаляются при
  чтении и фоновой задачей очистки.
- Сохраняются ответы со статусом `< 500` и телом ≤1 МиБ. Ответы ≥500 и слишком
  большие не сохраняются; резервация удаляется, повтор может выполнить операцию заново.
- Idempotency-middleware находится внутри rate limit (повторы расходуют лимит) и
  снаружи обработчиков аутентификации. Повтор проверяет только валидность credential
  для scope, но не заново проверяет `is_active` и права (см. раздел 12).
- Idempotency-заголовки работают и для публичных эндпоинтов, включая
  `/auth/register` и `/auth/login`.

## 5. Rate limiting

- Лимитер — in-memory sliding window 60 секунд, **на процесс** (см. раздел 12).
- Ключ лимита — client IP из ASGI `scope["client"]` (при работе за доверенным
  прокси учитывается конфигурация forwarded headers uvicorn/ingress).
- Scope `auth`: все пути, начинающиеся с `/api/v2/auth/`, включая logout.
  Лимит — `AUTH_RATE_LIMIT_PER_MINUTE` (по умолчанию 10/мин).
- Scope `default`: все остальные пути, включая `/api/v2/token/*`, `/api/v2/user/*` и
  неизвестные `/api/v2/*`. Лимит — `RATE_LIMIT_PER_MINUTE` (по умолчанию 120/мин).
- Не ограничиваются (exempt): `/health`, `/ready`, `/docs`, `/redoc`, `/openapi.json`.
- Превышение → `429 RATE_LIMIT_EXCEEDED`, `Retry-After` (целое число секунд),
  `details.retry_after_seconds` (дробное значение).
- Rate limit выполняется до аутентификации и idempotency: `429` может прийти раньше
  ответа о невалидном токене/теле.

## 6. Общие заголовки

### Запрос

| Заголовок | Где обязателен | Описание |
|---|---|---|
| `Authorization` | защищённые эндпоинты | `Bearer <jwt>` или `Token <api_key>` |
| `Content-Type: application/json` | запросы с телом | JSON-тело |
| `Idempotency-Key` | опционально, см. раздел 4 | ключ идемпотентности |
| `X-Request-ID` | опционально | `^[A-Za-z0-9._-]{1,128}$`; иначе генерируется новый |

### Ответ

| Заголовок | Условие | Описание |
|---|---|---|
| `Content-Type: application/json` | успешные/ошибочные JSON-ответы | — |
| `X-Request-ID` | обычные ответы через `RequestContextMiddleware` | принятый или сгенерированный ID запроса |
| `Cache-Control: no-store` | пути `/api/*` | запрет кеширования API-ответов |
| `X-Content-Type-Options: nosniff` | обычные ответы | security header |
| `X-Frame-Options: DENY` | обычные ответы | security header |
| `Referrer-Policy: no-referrer` | обычные ответы | security header |
| `Strict-Transport-Security` | `ENVIRONMENT=production` | `max-age=31536000; includeSubDomains` |
| `Idempotent-Replayed: true` | replay из idempotency | только у повторного ответа |
| `Retry-After` | `429`, `409 IDEMPOTENCY_KEY_IN_PROGRESS` | целые секунды |
| `Access-Control-Allow-*` | CORS-запросы | согласно настройке `CORS_ORIGINS` |

CORS: `allow_credentials=true`, методы `GET, POST, PATCH, PUT, DELETE`, заголовки
`Authorization, Content-Type, Idempotency-Key, X-Request-ID`. `allow_origins=["*"]`
запрещён в production (INV-G11).
Preflight обрабатывается CORS-middleware до rate limit/idempotency.

- `X-Request-ID` не равен `trace_id`: первый — идентификатор HTTP-запроса, второй —
  идентификатор трассы OpenTelemetry (появляется в теле ошибки и логах).
- Лимит размера тела — `MAX_BODY_SIZE_BYTES` (по умолчанию 1 МиБ). При превышении
  возвращается `413 PAYLOAD_TOO_LARGE` в формате RFC-005 (`details.limit_bytes`) с
  обычными заголовками `X-Request-ID`/CORS/Cache-Control; тело буферизуется в памяти
  в пределах лимита.

## 7. Общие ошибки

Полный каталог кодов и статусов — в [error-catalog.md](error-catalog.md). Кратко:

- `422 VALIDATION_ERROR` — ошибки схемы запроса; `details.errors` с `loc`/`msg`.
- `401 NOT_AUTHENTICATED | INVALID_CREDENTIALS | TOKEN_EXPIRED | TOKEN_INVALID |
  TOKEN_TYPE_INVALID | INVALID_API_KEY`.
- `403 USER_INACTIVE`; `404 NOT_FOUND | USER_NOT_FOUND | PROFILE_NOT_FOUND |
  API_KEY_NOT_FOUND | EVENT_NOT_FOUND | SPORT_TYPE_NOT_FOUND |
  PARTICIPATION_NOT_FOUND`; `405 METHOD_NOT_ALLOWED`.
- `409 USERNAME_TAKEN | EMAIL_TAKEN | RESOURCE_CONFLICT | IDEMPOTENCY_KEY_REUSED |
  IDEMPOTENCY_KEY_IN_PROGRESS | EVENT_FULL | EVENT_ENDED |
  EVENT_CAPACITY_CONFLICT`.
- `400 BAD_REQUEST | INVALID_IDEMPOTENCY_KEY | IDEMPOTENCY_KEY_REQUIRED |
  INVALID_CURSOR`.
- `413 PAYLOAD_TOO_LARGE` (тело запроса больше `MAX_BODY_SIZE_BYTES`).
- `429 RATE_LIMIT_EXCEEDED`.
- `500 INTERNAL_ERROR` (без stack trace/SQL).
- Ошибки middleware (rate limit, idempotency) приходят в том же RFC-005-формате.

## 8. Схемы данных

### 8.1 Запросы

#### `RegisterRequest`

| Поле | Тип | Обязательно | Ограничения |
|---|---|---:|---|
| `username` | string | да | `^[a-zA-Z0-9_.-]{3,150}$`, 3…150 символов |
| `email` | string (email) | да | длина ≤254; нормализуется к lower-case при сохранении |
| `password` | string | да | 8…72 символа и ≤72 байта UTF-8 |
| `country` | string \| null | нет | ≤100 символов |
| `region` | string \| null | нет | ≤100 символов |
| `republic` | string \| null | нет | ≤100 символов |
| `city` | string \| null | нет | ≤100 символов |
| `time_zone` | string \| null | нет | ≤64 символов; при регистрации не валидируется (см. раздел 12) |

#### `LoginRequest`

| Поле | Тип | Обязательно | Ограничения |
|---|---|---:|---|
| `login` | string | да | 3…254 символа; username или email |
| `password` | string | да | 1…72 символа и ≤72 байта UTF-8 |

#### `RefreshRequest`

| Поле | Тип | Обязательно | Ограничения |
|---|---|---:|---|
| `refresh_token` | string | да | min 10 символов; max не задан |

#### `TokenVerifyRequest`

| Поле | Тип | Обязательно | Ограничения |
|---|---|---:|---|
| `token` | string | да | min 10 символов; max не задан |

#### `UpdateProfileRequest`

| Поле | Тип | Обязательно | Ограничения |
|---|---|---:|---|
| `country` | string \| null | нет | ≤100 символов |
| `region` | string \| null | нет | ≤100 символов |
| `republic` | string \| null | нет | ≤100 символов |
| `city` | string \| null | нет | ≤100 символов |
| `time_zone` | string \| null | нет | ≤64 символов; проверяется как IANA-зона |
| `clear_fields` | string[] | нет | имена полей для очистки: `country`, `region`, `republic`, `city`, `time_zone` |

Семантика `PATCH`: переданные не-`null` поля обновляются; `null`/отсутствующее поле
означает «не менять». Поля, перечисленные в `clear_fields`, очищаются; одно и то же
поле нельзя одновременно изменить и очистить.

#### `CreateEventRequest`

| Поле | Тип | Обязательно | Ограничения |
|---|---|---:|---|
| `name` | string | да | 1…150 символов |
| `description` | string | да | 1…2000 символов |
| `sport_type_id` | UUID | да | активный вид спорта |
| `access_type` | string | да | `OPEN`, `REGISTRATION`, `COMPETITION`, `PARTNER_SEARCH` |
| `starts_at` | datetime | да | с часовым поясом; меньше `ends_at` |
| `ends_at` | datetime | да | с часовым поясом; больше `starts_at` |
| `time_zone` | string \| null | нет | IANA-зона, ≤64 символов |
| `place_name` | string \| null | нет | ≤200 символов |
| `address` | string | да | 1…500 символов |
| `latitude` | number | да | −90…90, WGS84 |
| `longitude` | number | да | −180…180, WGS84 |
| `equipment` | string \| null | нет | ≤1000 символов |
| `restrictions` | string \| null | нет | ≤1000 символов |
| `max_participants` | integer \| null | нет | 1…10000; `null` — без ограничения |
| `community_id` | UUID \| null | нет | Автор ДОЛЖЕН быть участником сообщества |

- Клиент не передаёт `author_id`, `participants_count`, `distance_km`,
  `created_at`, `updated_at`.
- Даты события могут содержать смещение; сервер хранит и возвращает UTC.

#### `UpdateEventRequest`

- Все поля `CreateEventRequest` необязательны.
- Отсутствующее поле не меняется.
- `null` очищает `time_zone`, `place_name`, `equipment`, `restrictions`.
- `null` для `max_participants` означает «без ограничения».
- `null` для обязательного поля → `422 VALIDATION_ERROR`.
- Автор не принимается в теле запроса.

### 8.2 Ответы

#### `UserResponse`

| Поле | Тип | Описание |
|---|---|---|
| `id` | UUID | идентификатор |
| `username` | string | логин |
| `email` | string | email (lower-case) |
| `is_active` | bool | активность |
| `created_at`, `updated_at` | datetime (UTC, `Z`) | временные метки |

#### `UserProfileResponse`

| Поле | Тип |
|---|---|
| `user_id` | UUID |
| `country`, `region`, `republic`, `city`, `time_zone` | string \| null |
| `updated_at` | datetime (UTC, `Z`) |

#### `CurrentUserResponse`

```json
{"user": <UserResponse>, "profile": <UserProfileResponse>}
```

#### `TokenPairResponse`

| Поле | Тип | Описание |
|---|---|---|
| `access_token` | string | JWT access |
| `refresh_token` | string | JWT refresh |
| `token_type` | string | всегда `"Bearer"` |
| `access_expires_at`, `refresh_expires_at` | datetime (UTC, `Z`) | сроки действия |

#### `TokenVerifyResponse`

| Поле | Тип | Описание |
|---|---|---|
| `valid` | bool | всегда `true` при успешном ответе |
| `user_id` | UUID \| null | `sub` токена |
| `username` | string \| null | claim `username` |
| `token_type` | string \| null | `access`/`refresh` |
| `expires_at` | datetime \| null | `exp` токена |

#### `ApiKeyResponse`

| Поле | Тип | Описание |
|---|---|---|
| `key` | string | сырой секрет; возвращается только в ответе `POST /api-key` |
| `created_at` | datetime (UTC, `Z`) | время создания |

#### `ApiKeyMetadataResponse`

| Поле | Тип | Описание |
|---|---|---|
| `created_at` | datetime (UTC, `Z`) | время создания текущего ключа |

#### `MessageResponse`

| Поле | Тип | Описание |
|---|---|---|
| `message` | string | человекочитаемое сообщение |
| `revoked_tokens` | int \| null | только для logout; у остальных операций `null` |

#### `ErrorResponse`

| Поле | Тип |
|---|---|
| `error_code` | string |
| `message` | string |
| `details` | object \| null |
| `trace_id` | string \| null |

#### `SportTypeResponse`

| Поле | Тип |
|---|---|
| `id` | UUID |
| `code` | string |
| `name` | string |
| `sort_order` | integer |

#### `EventResponse`

| Поле | Тип | Описание |
|---|---|---|
| `id` | UUID | идентификатор события |
| `author_id`, `author_username` | UUID, string | автор |
| `name`, `description` | string | название и описание |
| `sport_type_id`, `sport_type_code`, `sport_type_name` | UUID, string, string | вид спорта |
| `access_type` | string | тип доступности |
| `starts_at`, `ends_at` | datetime | интервал события в UTC |
| `time_zone`, `place_name` | string \| null | зона и название места |
| `address` | string | адрес |
| `latitude`, `longitude` | number | координаты WGS84 |
| `equipment`, `restrictions` | string \| null | инвентарь и ограничения |
| `max_participants` | integer \| null | максимум участников |
| `participants_count` | integer | число активных участников |
| `community_id`, `community_name` | UUID \| null, string \| null | сообщество события |
| `distance_km` | number \| null | расстояние до центра геофильтра |
| `created_at`, `updated_at` | datetime | технические поля в UTC |

#### Страницы

- `SportTypePageResponse`: `items: SportTypeResponse[]`, `next_cursor`, `has_more`.
- `EventPageResponse`: `items: EventResponse[]`, `next_cursor`, `has_more`.
- `EventParticipantPageResponse`: `items: EventParticipantResponse[]`,
  `next_cursor`, `has_more`.
- `NotificationPageResponse`: `items: NotificationResponse[]`, `next_cursor`, `has_more`.
- `CommunityPageResponse`: `items: CommunityResponse[]`, `next_cursor`, `has_more`.
- `CommunityMemberPageResponse`: `items: CommunityMemberResponse[]`, `next_cursor`, `has_more`.
- `WorkoutPageResponse`: `items: WorkoutResponse[]`, `next_cursor`, `has_more`.
- `LeaderboardPageResponse`: `items: LeaderboardItemResponse[]`, `next_cursor`, `has_more`.

#### `ParticipationResponse`

| Поле | Тип |
|---|---|
| `event_id` | UUID |
| `user_id` | UUID |
| `status` | `GOING` \| `CANCELLED` |
| `participants_count` | integer |
| `created_at`, `updated_at` | datetime |

#### `EventParticipantResponse`

| Поле | Тип |
|---|---|
| `user_id` | UUID |
| `username` | string |
| `status` | `GOING` |
| `created_at` | datetime |

#### `PublicUserProfileResponse`

| Поле | Тип |
|---|---|
| `id` | UUID |
| `username` | string |
| `country` | string \| null |
| `region` | string \| null |
| `republic` | string \| null |
| `city` | string \| null |

## 9. Эндпоинты

### 9.1 Сводка

| Метод | Путь | Auth | Успех | Основные ошибки |
|---|---|---:|---:|---|
| POST | `/api/v2/auth/register` | нет | 201 `UserResponse` | 409, 422, 429 |
| POST | `/api/v2/auth/login` | нет | 200 `TokenPairResponse` | 401, 403, 422, 429 |
| POST | `/api/v2/auth/logout` | да | 200 `MessageResponse` | 401, 403, 404, 429 |
| POST | `/api/v2/token/refresh` | нет | 200 `TokenPairResponse` | 401, 403, 422, 429 |
| POST | `/api/v2/token/verify` | нет | 200 `TokenVerifyResponse` | 401, 422, 429 |
| GET | `/api/v2/user/me` | да | 200 `CurrentUserResponse` | 401, 403, 404, 429 |
| PATCH | `/api/v2/user/profile` | да | 200 `UserProfileResponse` | 401, 404, 422, 429 |
| GET | `/api/v2/user/api-key` | да | 200 `ApiKeyMetadataResponse` | 401, 403, 404, 429 |
| POST | `/api/v2/user/api-key` | да | 201 `ApiKeyResponse` | 401, 403, 404, 429 |
| DELETE | `/api/v2/user/api-key` | да | 200 `MessageResponse` | 401, 403, 404, 429 |
| GET | `/api/v2/sport-types` | нет | 200, страница `SportTypeResponse` | 400, 422, 429 |
| POST | `/api/v2/events` | да | 201 `EventResponse` | 401, 403, 404, 422, 429 |
| GET | `/api/v2/events` | нет | 200, страница `EventResponse` | 400, 422, 429 |
| GET | `/api/v2/events/{event_id}` | нет | 200 `EventResponse` | 404, 422, 429 |
| PATCH | `/api/v2/events/{event_id}` | да, автор | 200 `EventResponse` | 401, 403, 404, 409, 422, 429 |
| DELETE | `/api/v2/events/{event_id}` | да, автор | 200 `MessageResponse` | 401, 403, 404, 429 |
| POST | `/api/v2/events/{event_id}/participants` | да | 201/200 `ParticipationResponse` | 401, 404, 409, 429 |
| DELETE | `/api/v2/events/{event_id}/participants/me` | да | 200 `ParticipationResponse` | 401, 404, 409, 429 |
| GET | `/api/v2/events/{event_id}/participants` | да | 200, страница `EventParticipantResponse` | 400, 401, 404, 422, 429 |
| GET | `/api/v2/geocoding/reverse` | да | 200 `ReverseGeocodeResponse` | 401, 403, 404, 422, 429, 500 |
| GET | `/api/v2/users/{username}` | нет | 200 `PublicUserProfileResponse` | 404, 422, 429 |
| GET | `/api/v2/notifications` | да | 200 `NotificationPageResponse` | 400, 401, 403, 422, 429 |
| GET | `/api/v2/notifications/unread-count` | да | 200 `UnreadCountResponse` | 401, 403, 429 |
| PATCH | `/api/v2/notifications/{notification_id}/read` | да | 200 `NotificationResponse` | 401, 403, 404, 429 |
| POST | `/api/v2/notifications/read-all` | да | 200 `MarkAllNotificationsResponse` | 401, 403, 429 |
| POST | `/api/v2/communities` | да | 201 `CommunityResponse` | 400, 401, 403, 422, 429 |
| GET | `/api/v2/communities` | нет | 200 `CommunityPageResponse` | 400, 422, 429 |
| GET | `/api/v2/communities/{community_id}` | нет | 200 `CommunityResponse` | 404, 429 |
| PATCH | `/api/v2/communities/{community_id}` | да, owner/admin | 200 `CommunityResponse` | 401, 403, 404, 422, 429 |
| DELETE | `/api/v2/communities/{community_id}` | да, owner | 200 `MessageResponse` | 401, 403, 404, 429 |
| GET | `/api/v2/communities/{community_id}/members` | нет | 200 `CommunityMemberPageResponse` | 400, 404, 422, 429 |
| POST | `/api/v2/communities/{community_id}/members` | да | 201/200 `CommunityMemberResponse` | 401, 404, 429 |
| DELETE | `/api/v2/communities/{community_id}/members/me` | да | 200 `MessageResponse` | 401, 404, 409, 429 |
| PATCH | `/api/v2/communities/{community_id}/members/{user_id}` | да, owner | 200 `CommunityMemberResponse` | 401, 403, 404, 409, 422, 429 |
| DELETE | `/api/v2/communities/{community_id}/members/{user_id}` | да, owner/admin | 200 `MessageResponse` | 401, 403, 404, 409, 429 |
| POST | `/api/v2/communities/{community_id}/ownership` | да, owner | 200 `CommunityResponse` | 401, 403, 404, 409, 422, 429 |
| POST | `/api/v2/workouts` | да | 201 `WorkoutResponse` | 400, 401, 403, 422, 429 |
| POST | `/api/v2/workouts/import` | да | 201/200 `WorkoutImportResponse` | 401, 403, 413, 422, 429 |
| GET | `/api/v2/workouts` | да | 200 `WorkoutPageResponse` | 400, 401, 403, 422, 429 |
| GET | `/api/v2/workouts/summary` | да | 200 `WorkoutSummaryResponse` | 401, 403, 429 |
| GET | `/api/v2/workouts/{workout_id}` | да | 200 `WorkoutDetailResponse` | 401, 403, 404, 429 |
| PATCH | `/api/v2/workouts/{workout_id}` | да | 200 `WorkoutResponse` | 401, 403, 404, 422, 429 |
| DELETE | `/api/v2/workouts/{workout_id}` | да | 200 `MessageResponse` | 401, 403, 404, 429 |
| GET | `/api/v2/ratings/me` | да | 200 `MyRatingResponse` | 401, 403, 429 |
| GET | `/api/v2/ratings/leaderboard` | нет | 200 `LeaderboardPageResponse` | 400, 404, 422, 429 |
| GET | `/health` | нет | 200 `{status: ok}` | 429 не применяется |
| GET | `/ready` | нет | 200/503 | 429 не применяется |

Для всех POST/PUT/PATCH при наличии `Idempotency-Key` дополнительно возможны
`400 INVALID_IDEMPOTENCY_KEY | IDEMPOTENCY_KEY_REQUIRED`,
`409 IDEMPOTENCY_KEY_REUSED | IDEMPOTENCY_KEY_IN_PROGRESS`.

По умолчанию `Idempotency-Key` обязателен для `POST /api/v2/communities` и
`POST /api/v2/workouts`; для `POST /api/v2/workouts/import` он не требуется —
идемпотентность обеспечивается SHA-256 содержимого файла.

### 9.2 `POST /api/v2/auth/register`

- Публичный. Создаёт пользователя и профиль; API-ключ не создаётся.
- `username`: проверка уникальности по санитизированному значению (регистр значим).
- `email`: проверка уникальности по нижнему регистру; при гонке — `409 RESOURCE_CONFLICT`.
- `password`: хешируется bcrypt (12 раундов); plaintext не хранится.
- `time_zone`: сохраняется без проверки (см. раздел 12).
- Ответ: `201 UserResponse` (без API-ключа и без токенов; ключ создаётся отдельно
  через `POST /api/v2/user/api-key`).
- Ошибки: `422 VALIDATION_ERROR`, `409 USERNAME_TAKEN | EMAIL_TAKEN |
  RESOURCE_CONFLICT`, `429`, idempotency-ошибки.

Пример запроса:

```json
{
  "username": "user_123",
  "email": "user@example.com",
  "password": "Str0ngPass!",
  "city": "Москва",
  "time_zone": "Europe/Moscow"
}
```

Пример ответа `201`:

```json
{
  "id": "e8b7d733-1374-40ac-9e9a-ea77fca62887",
  "username": "user_123",
  "email": "user@example.com",
  "is_active": true,
  "created_at": "2026-12-15T12:00:00Z",
  "updated_at": "2026-12-15T12:00:00Z"
}
```

### 9.3 `POST /api/v2/auth/login`

- Публичный. `login` ищется как `username`, затем как `email` (lower-case).
- Неверный логин или пароль → единый `401 INVALID_CREDENTIALS` (без раскрытия
  существования пользователя).
- Верный пароль, но `is_active=false` → `403 USER_INACTIVE`.
- Ответ: `200 TokenPairResponse`; refresh-токен записывается в outstanding.
- Ошибки: `422`, `401 INVALID_CREDENTIALS`, `403 USER_INACTIVE`, `429`.

Пример ответа:

```json
{
  "access_token": "eyJhbGciOiJSUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJSUzI1NiIs...",
  "token_type": "Bearer",
  "access_expires_at": "2026-12-15T12:15:00Z",
  "refresh_expires_at": "2026-12-16T12:00:00Z"
}
```

### 9.4 `POST /api/v2/auth/logout`

- Требует `Authorization` (Bearer или Token).
- Гасит все активные (не истёкшие и не погашенные) refresh-токены пользователя.
- Возвращает `200 MessageResponse`; `revoked_tokens` — количество фактически
  добавленных в blacklist записей (может быть 0).
- Access-токены и API-ключ не отзываются.
- Ошибки: `401` (нет/невалидные credentials), `403 USER_INACTIVE`,
  `404 USER_NOT_FOUND`, `429`.

### 9.5 `POST /api/v2/token/refresh`

- Публичный; refresh-токен передаётся в теле, не в `Authorization`.
- Проверки: подпись/`iss`/`exp`, `token_type=refresh`, активная outstanding-запись,
  принадлежность пользователю, `is_active`.
- Ротация: старый `jti` → blacklist, новый refresh → outstanding; выдаётся новая пара.
- Повтор revoked/уже использованного refresh → `401 TOKEN_INVALID`.
- Ошибки: `422`, `401 TOKEN_EXPIRED | TOKEN_INVALID | TOKEN_TYPE_INVALID`,
  `403 USER_INACTIVE`, `429`.

### 9.6 `POST /api/v2/token/verify`

- Публичный; проверяет криптографическую валидность JWT (подпись, `iss`, `exp`,
  обязательные claims) и возвращает сведения о токене.
- Принимает как access, так и refresh-токены; `token_type` возвращается в ответе.
- **Не проверяет** blacklist, outstanding и активность пользователя: отозванный
  refresh-токен до истечения срока всё ещё может вернуть `valid: true` (см. раздел 12).
- Ошибки: `422`, `401 TOKEN_EXPIRED | TOKEN_INVALID`, `429`.

### 9.7 `GET /api/v2/user/me`

- Требует `Authorization`.
- Возвращает `200 CurrentUserResponse` (`user` + `profile`).
- Ошибки: `401`, `403 USER_INACTIVE`, `404 USER_NOT_FOUND | PROFILE_NOT_FOUND`, `429`.

### 9.8 `PATCH /api/v2/user/profile`

- Требует `Authorization`; тело — `UpdateProfileRequest`.
- Обновляются только переданные не-`null` поля; значения санитизируются (control
  chars удаляются, края обрезаются).
- Поля из `clear_fields` очищаются; одновременное изменение и очистка одного поля
  дают `422 VALIDATION_ERROR`.
- `time_zone` проверяется через `ZoneInfo`; невалидная зона →
  `422 INVALID_TIME_ZONE` с `details: {"field":"time_zone"}`.
- Ответ: `200 UserProfileResponse`.
- Ошибки: `422 VALIDATION_ERROR | INVALID_TIME_ZONE`, `401`,
  `404 USER_NOT_FOUND`, `429`.

### 9.9 `GET /api/v2/user/api-key`

- Требует `Authorization`.
- Возвращает `200 ApiKeyMetadataResponse` (`created_at`) без секрета.
- Если ключа нет → `404 API_KEY_NOT_FOUND` (в том числе у нового пользователя до
  первого `POST /api-key`).

### 9.10 `POST /api/v2/user/api-key`

- Требует `Authorization`; тело не требуется.
- В одной транзакции UoW удаляет все действующие ключи пользователя и создаёт новый;
  `201 ApiKeyResponse`. Сырой секрет возвращается **только здесь**; в БД хранится его
  SHA-256.
- По умолчанию `Idempotency-Key` не обязателен; при наличии заголовка повтор вернёт
  сохранённый ответ с тем же ключом (не будет повторной ротации).
- Ошибки: `401`, `403 USER_INACTIVE`, `404 USER_NOT_FOUND`, `429`, idempotency-ошибки.

### 9.11 `DELETE /api/v2/user/api-key`

- Требует `Authorization`; тело не требуется.
- Удаляет все ключи пользователя; `200 MessageResponse` (`message`: «API-ключ отозван»,
  `revoked_tokens: null`).
- Если ключа нет → `404 API_KEY_NOT_FOUND`.
- Ошибки: `401`, `403`, `404`, `429`.

### 9.12 `GET /health`

- Публичный, не ограничивается rate limit.
- `200 {"status":"ok"}` — liveness, без проверки БД.

### 9.13 `GET /ready`

- Публичный, не ограничивается rate limit.
- Проверяет БД (`SELECT 1`) с таймаутом `READINESS_CHECK_TIMEOUT_SECONDS`.
- `200 {"status":"ok","database":"up"}` или
  `503 {"status":"unavailable","database":"error"}`.
- 503-ответ — probe-контракт, а не RFC-005 (см. error-catalog, раздел 8).

### 9.14 Документация

- `/docs`, `/redoc`, `/openapi.json` доступны в `development`/`staging` по умолчанию;
  в `production` отключены, если явно не задано `DOCS_ENABLED=true`.
- Эти пути не ограничиваются rate limit.

### 9.15 `GET /api/v2/sport-types`

- Публичный эндпоинт.
- Возвращает только активные виды спорта.
- Параметры: `limit` (1…100, по умолчанию 20), `cursor`.
- Сортировка: `sort_order ASC, id ASC`.
- Ответ: `200 SportTypePageResponse`.
- Ошибки: `400 INVALID_CURSOR`, `422 VALIDATION_ERROR`, `429`.

### 9.16 `POST /api/v2/events`

- Требует `Authorization`.
- Тело: `CreateEventRequest`.
- Автор (`author_id`) берётся из токена. Клиент не может его передать.
- Сервер задаёт `id`, `created_at`, `updated_at`.
- Если передан `community_id`, автор должен быть участником этого сообщества;
  несуществующее сообщество даёт `404 COMMUNITY_NOT_FOUND`, отсутствие членства —
  `403 FORBIDDEN`.
- Ответ: `201 EventResponse`; `participants_count = 0`, `distance_km = null`.
- Ошибки: `401`, `403 USER_INACTIVE`, `403 FORBIDDEN` (нет членства в сообществе),
  `404 SPORT_TYPE_NOT_FOUND`, `404 COMMUNITY_NOT_FOUND`,
  `422 VALIDATION_ERROR`, `422 INVALID_TIME_ZONE`, `429`, ошибки идемпотентности.

### 9.17 `GET /api/v2/events`

- Публичный эндпоинт поиска и фильтрации.
- Все фильтры объединяются по `AND`.
- Параметры:

| Параметр | Тип | Правило |
|---|---|---|
| `q` | string | 1…100 символов; поиск по `name` без учёта регистра |
| `sport_type_id` | UUID | вид спорта |
| `access_type` | string | тип доступности |
| `author_id` | UUID | автор |
| `community_id` | UUID | события сообщества |
| `time_from` | datetime | с часовым поясом |
| `time_to` | datetime | с часовым поясом |
| `latitude` | number | центр геофильтра |
| `longitude` | number | центр геофильтра |
| `radius_km` | number | 0.1…500 км |
| `min_latitude` | number | нижняя граница bbox |
| `min_longitude` | number | левая граница bbox |
| `max_latitude` | number | верхняя граница bbox |
| `max_longitude` | number | правая граница bbox |
| `sort` | string | `starts_at` (по умолчанию) или `created_at` |
| `order` | string | `asc` (по умолчанию) или `desc` |
| `limit` | integer | 1…100; по умолчанию 20 |
| `cursor` | string | курсор следующей страницы |

- Время:
  - Без `time_from` и `time_to` возвращаются события с `ends_at > now`.
  - `time_from` требует `ends_at > time_from`.
  - `time_to` требует `starts_at < time_to`.
  - Если заданы оба, применяются оба условия.
  - `time_from` должен быть меньше `time_to`.
- Геолокация:
  - `latitude`, `longitude`, `radius_km` задаются вместе.
  - Возвращаются события внутри круга; используется Haversine.
  - `min_latitude`, `min_longitude`, `max_latitude`, `max_longitude` задаются вместе.
  - Для bbox используется PostGIS: `ST_Intersects` и `ST_MakeEnvelope`.
  - Круг и bbox нельзя задавать одновременно.
  - `distance_km` заполняется только при поиске по кругу.
- Поиск `q` идёт только по `name`; `%` и `_` экранируются.
- Отдельного поля `event_type` нет: `sport_type_id` хранит вид спорта или тип события.
  - Сортировка: по умолчанию `starts_at ASC, id ASC`; `sort` и `order` меняют поле и направление.
- Ответ: `200 EventPageResponse`.
- Ошибки: `400 INVALID_CURSOR`, `422 VALIDATION_ERROR`, `429`.

### 9.18 `GET /api/v2/events/{event_id}`

- Публичный эндпоинт.
- Возвращает `EventResponse`.
- Завершённые события доступны по идентификатору.
- `distance_km = null`.
- Ошибки: `404 EVENT_NOT_FOUND`, `422 VALIDATION_ERROR`, `429`.

### 9.19 `PATCH /api/v2/events/{event_id}`

- Требует `Authorization`; изменять событие может только автор.
- Тело: `UpdateEventRequest`.
- Отсутствующее поле не меняется; `null` очищает nullable-поле.
- `null` для обязательного поля → `422 VALIDATION_ERROR`.
- Если новый `max_participants` меньше числа активных участников →
  `409 EVENT_CAPACITY_CONFLICT`.
- Ответ: `200 EventResponse`.
- Ошибки: `401`, `403 FORBIDDEN`, `404 EVENT_NOT_FOUND`,
  `404 SPORT_TYPE_NOT_FOUND`, `409 EVENT_CAPACITY_CONFLICT`,
  `422 VALIDATION_ERROR`, `422 INVALID_TIME_ZONE`, `429`.

### 9.20 `DELETE /api/v2/events/{event_id}`

- Требует `Authorization`; удалять событие может только автор.
- Удаление необратимо; отклики удаляются каскадно.
- Ответ: `200 MessageResponse`.
- Ошибки: `401`, `403 FORBIDDEN`, `404 EVENT_NOT_FOUND`, `429`.

### 9.21 `POST /api/v2/events/{event_id}/participants`

- Требует `Authorization`; тело не требуется.
- Первый отклик: `201 ParticipationResponse`.
- Повторный активный отклик: `200 ParticipationResponse`; счётчик не меняется.
- Повторный отклик после отмены: `200 ParticipationResponse`; статус `GOING`.
- Автор не становится участником автоматически.
- Ошибки: `401`, `404 EVENT_NOT_FOUND`, `409 EVENT_FULL`, `409 EVENT_ENDED`, `429`.

### 9.22 `DELETE /api/v2/events/{event_id}/participants/me`

- Требует `Authorization`.
- Меняет статус активного отклика на `CANCELLED`.
- Ответ: `200 ParticipationResponse`.
- Ошибки: `401`, `404 EVENT_NOT_FOUND`, `404 PARTICIPATION_NOT_FOUND`,
  `409 EVENT_ENDED`, `429`.

### 9.23 `GET /api/v2/events/{event_id}/participants`

- Требует `Authorization`.
- Возвращает только активных участников (`GOING`).
- Параметры: `limit`, `cursor`.
- Сортировка: `created_at ASC, id ASC`.
- Элементы: `user_id`, `username`, `status`, `created_at`.
- Ответ: `200 EventParticipantPageResponse`.
- Ошибки: `400 INVALID_CURSOR`, `401`, `404 EVENT_NOT_FOUND`,
  `422 VALIDATION_ERROR`, `429`.

### 9.24 `GET /api/v2/users/{username}`

- Публичный эндпоинт. Возвращает только публичную часть профиля.
- `username` — логин пользователя длиной 3–150 символов.
- Поиск выполняется только по `username`; email не используется.
- Ответ: `200 PublicUserProfileResponse`.
- Поля ответа: `id`, `username`, `country`, `region`, `republic`, `city`.
- `email`, `is_active`, `time_zone`, `created_at`, `updated_at` и API-ключи
  не возвращаются.
- Неактивный пользователь возвращает `404 USER_NOT_FOUND`.
- Ошибки: `404 USER_NOT_FOUND`, `404 PROFILE_NOT_FOUND`,
  `422 VALIDATION_ERROR`, `429`.

### 9.25 Уведомления

- `NotificationResponse`: `id`, `kind`, `event_id`, `payload`, `read_at`, `created_at`.
- Типы: `PARTICIPANT_JOINED`, `EVENT_UPDATED`, `EVENT_REMINDER`.
- Формат `payload` зависит от `kind`:
  - `PARTICIPANT_JOINED`: `{"participant_user_id": "<uuid string>"}` —
    идентификатор откликнувшегося пользователя;
  - `EVENT_UPDATED`: `{"changed_fields": ["<field>", ...]}` — список изменённых
    полей события (`list[str]`);
  - `EVENT_REMINDER`: `{"starts_at": "<ISO 8601 datetime>"}` — время начала события
    в UTC (строка ISO-формата, как в остальных ответах).
  Поля `payload` не являются строго типизированными скалярами в схеме ответа
  (`dict[str, object]`), но перечисленный состав фиксирован контрактом.
- `GET /notifications`: auth; параметры `unread_only`, `limit`, `cursor`;
  сортировка `created_at DESC, id DESC`; cursor привязан к `unread_only`.
- `GET /notifications/unread-count`: auth; ответ `{unread_count}`.
- `PATCH /notifications/{notification_id}/read`: auth; только своё уведомление;
  ответ `NotificationResponse`.
- `POST /notifications/read-all`: auth; ответ `{updated}`.
- Чужое или отсутствующее уведомление → `404 NOTIFICATION_NOT_FOUND`.

### 9.26 Сообщества и федерации

- `CommunityResponse`: `id`, `name`, `description`, `kind`, `owner_id`,
  `owner_username`, `country`, `region`, `republic`, `city`, `members_count`,
  `created_at`, `updated_at`.
- `CommunityMemberResponse`: `user_id`, `username`, `role`, `created_at`.
- `kind`: `GROUP`, `COMMUNITY`, `FEDERATION`; `role`: `OWNER`, `ADMIN`, `MEMBER`.
- `POST /communities`: auth, `Idempotency-Key`; ответ `201 CommunityResponse`.
- `GET /communities`: публичный; фильтры `q`, `kind`, `city`, `region`;
  сортировка `name ASC, id ASC`.
- `GET /communities/{community_id}`: публичный.
- `PATCH /communities/{community_id}`: owner/admin; меняет имя, описание и
  географию.
- `DELETE /communities/{community_id}`: owner.
- `GET /communities/{community_id}/members`: публичный; сортировка
  `created_at ASC, id ASC`.
- `POST /communities/{community_id}/members`: auth; первый вход `201`, повторный `200`.
- `DELETE /communities/{community_id}/members/me`: выход; владелец получает
  `409 COMMUNITY_OWNER_CONFLICT`.
- `PATCH /communities/{community_id}/members/{user_id}`: owner; роли `ADMIN` или
  `MEMBER`; назначить `OWNER` нельзя.
- `DELETE /communities/{community_id}/members/{user_id}`: owner/admin; удаляется
  только `MEMBER`.
- `POST /communities/{community_id}/ownership`: owner; тело `{new_owner_id}`;
  новый владелец — активный участник; передача владения самому себе даёт `422`,
  неактивному аккаунту — `404`.
- `POST /events` принимает необязательный `community_id`; автор должен быть
  участником. `EventResponse` возвращает `community_id` и `community_name`.
- `GET /events?community_id=...` фильтрует события сообщества.
- Ошибки: `COMMUNITY_NOT_FOUND`, `COMMUNITY_MEMBERSHIP_NOT_FOUND`,
  `COMMUNITY_OWNER_CONFLICT`, `FORBIDDEN`.

### 9.27 Тренировки

- `WorkoutResponse`: `id`, `user_id`, `kind`, `title`, `source`, `imported_at`,
  `started_at`, `duration_minutes`, `moving_time_seconds`, `calories`,
  `distance_km`, `total_volume_kg`, `elevation_gain_m`, `average_heart_rate`,
  `max_heart_rate`, `average_speed_kmh`, `max_speed_kmh`, `details`, `notes`,
  `created_at`, `updated_at`.
- `WorkoutDetailResponse`: `WorkoutResponse` + `track: WorkoutTrackResponse | null`.
- `WorkoutTrackResponse`: `route` (`[[lat, lon], ...]`), `samples` (массивы
  `time_s`, `distance_m`, `elevation_m`, `heart_rate`, `speed_mps`, `cadence`,
  `power_w`; присутствуют только каналы с данными), `splits` (`index`,
  `distance_km`, `duration_seconds`, `pace_seconds_per_km`,
  `average_heart_rate`), `has_gps`, `point_count`, `file_name`.
- `WorkoutImportResponse`: `workout: WorkoutDetailResponse`,
  `already_imported: bool`, `warnings: string[]` (`NO_GPS`,
  `TRACK_DOWNSAMPLED`).
- `kind`: `RUNNING`, `GYM`, `CYCLING`, `SWIMMING`, `WALKING`, `HIKING`,
  `OTHER`. Ручной `POST /workouts` принимает только `RUNNING`/`GYM`; `PATCH`
  поддерживает все виды, но не меняет `kind`/`source`. `details` кардио-вида —
  `heart_rate_avg`, `elevation_gain_m`, `rpe`; зала — `rpe`, `exercises`.
- `source`: `MANUAL`, `GPX`, `TCX`, `FIT`.
- `POST /workouts`: auth, `Idempotency-Key`; `RUNNING` требует `distance_km`,
  `GYM` требует `details.exercises`.
- `POST /workouts/import`: auth, `multipart/form-data`; поля `file`
  (`.gpx`/`.tcx`/`.fit`, до `WORKOUT_IMPORT_MAX_BYTES` = 20 МБ), `title`
  (необязательно, до 150), `kind` (необязательно, без `GYM`). `201` при
  создании, `200` при повторе того же файла (`already_imported=true`).
  Ошибки: `422 WORKOUT_IMPORT_UNSUPPORTED_FORMAT |
  WORKOUT_IMPORT_INVALID_FILE`, `413 PAYLOAD_TOO_LARGE`.
  Для этого пути действует лимит импорта, для остальных —
  `MAX_BODY_SIZE_BYTES`.
- `GET /workouts`: auth; только свои; параметры `kind`, `source`,
  `started_from`, `started_to`, `limit`, `cursor`; сортировка
  `started_at DESC, id DESC`. Трек в список не входит.
  Если заданы оба времени, `started_from` не может быть позже `started_to`.
- `GET /workouts/summary`: auth; только свои; без фильтров. Ответ
  `WorkoutSummaryResponse`: `totals` и `kinds` за всё время, `monthly` — ровно
  6 последних календарных месяцев UTC (включая текущий), пустые месяцы с
  нулями. Элементы: `{workouts_count, duration_minutes, distance_km, calories}`;
  у `monthly` дополнительно `month: "YYYY-MM"`, у `kinds` — `kind`. `kinds`
  отсортированы по числу тренировок, затем по длительности. `distance_km`
  округляется до 2 знаков.
- `GET|PATCH|DELETE /workouts/{workout_id}`: auth; только владелец.
- `PATCH` требует `kind` и не позволяет его изменить; `details` заменяет объект
  целиком.
- `total_volume_kg` считает сервер.
- Импортированные тренировки учитываются в рейтинге (сумма
  `duration_minutes`).
- Ошибки: `WORKOUT_NOT_FOUND`, `VALIDATION_ERROR`,
  `WORKOUT_IMPORT_UNSUPPORTED_FORMAT`, `WORKOUT_IMPORT_INVALID_FILE`,
  `PAYLOAD_TOO_LARGE`.

### 9.28 Рейтинги

- `LeaderboardItemResponse`: `user_id`, `username`, `score`, `position`.
- `MyRatingResponse`: `score`, `global_position`, `city_position`,
  `region_position`, `republic_position`.
- `GET /ratings/me`: auth.
- `GET /ratings/me` вычисляет позиции по географии профиля; для `city_position`
  используются `region`/`republic`, если они есть у пользователя. Чтобы
  получить тот же городской ранг в `/ratings/leaderboard`, клиент должен
  передать те же необязательные компоненты.
- `GET /ratings/leaderboard`: публичный; параметры `scope`, `country`, `region`,
  `republic`, `city`, `community_id`, `limit`, `cursor`.
- `scope`: `global`, `city`, `region`, `republic`, `community`.
- `city` требует `country` и `city`; `region` требует `country` и `region`;
  `republic` требует `country` и `republic`; `community` требует `community_id`.
- `global` не принимает location-параметры; лишние параметры дают
  `422 VALIDATION_ERROR`.
- Сортировка `score DESC, user_id ASC`; `position` возвращает сервер.
- `score = SUM(workouts.duration_minutes)`; в публичный leaderboard попадают
  только активные пользователи со score > 0.
- Ошибки: `INVALID_CURSOR`, `COMMUNITY_NOT_FOUND`, `VALIDATION_ERROR`.

### 9.29 `GET /api/v2/geocoding/reverse`

- Требует `Authorization`.
- Возвращает адрес по координатам для формы создания события.
- Параметры:

| Параметр | Тип | Правило |
|---|---|---|
| `latitude` | number | от −90 до 90, обязательно |
| `longitude` | number | от −180 до 180, обязательно |

- Лишние query-параметры дают `422 VALIDATION_ERROR`.
- Ответ: `200 ReverseGeocodeResponse`.

```json
{
  "address": "улица Богдана Хмельницкого, Саранск, Мордовия, Россия"
}
```

- `address` — непустая строка до 500 символов.
- Внешний запрос выполняет backend через Nominatim; браузер не обращается к
  провайдеру напрямую.
- Провайдер и его технические ошибки не раскрываются.
- Координаты и адреса не логируются.
- Ошибки: `401`, `403`, `404 ADDRESS_NOT_FOUND`,
  `422 VALIDATION_ERROR`, `429`, `500 INFRA_ERROR`.

### 9.30 Рейтинги, таблица лидеров и администрирование (FEAT-015)

- Полный контракт с формулами, фильтрами, cursor-пагинацией, категориями,
  титулами, достижениями и админскими CRUD — в
  [rating-system.md](rating-system.md).
- Публичные маршруты (без аутентификации):
  `GET /api/v2/rankings/leaderboard`, `GET /api/v2/rankings/meta`,
  `GET /api/v2/rankings/users/{username}`.
- Административные маршруты (только `ADMIN_USERNAMES`):
  `/api/v2/admin/overview`, `/api/v2/admin/sport-fields`,
  `/api/v2/admin/categories`, `/api/v2/admin/rating-titles`.
- `GET /api/v2/user/me` дополнительно возвращает `is_admin`.
- Профиль (`/user/me`, `PATCH /user/profile`, `/users/{username}`) дополнен
  `first_name`, `last_name`, `middle_name`, `full_name` и `category`.
- Старый рейтинг `/api/v2/ratings/*` (FEAT-006) остаётся без изменений.

## 10. Версионирование и совместимость

- Текущая мажорная версия — `v2` (`/api/v2`).
- **Статус стабильности:** v2 пока не объявлена стабильным production-контрактом
  (версия проекта 0.1.0). До объявления стабильности ломающие изменения допускаются
  в пределах v2 с фиксацией в этом документе; в таком окне приняты hash-at-rest для
  API-ключей, возврат секрета только при `POST /api-key`, метаданные в `GET /api-key`
  и отмена автосоздания ключа при регистрации. После публикации стабильного v2
  ломающие изменения — только в `/api/v3`.
- В пределах `v2` допускаются только обратно совместимые изменения:
  новые эндпоинты, новые необязательные поля запросов, новые поля ответов (клиенты
  обязаны игнорировать неизвестные поля), новые `error_code` без изменения смысла
  существующих, ужесточение валидации только по согласованной политике.
- Ломающие изменения — только в `/api/v3`: удаление/переименование полей и
  эндпоинтов, изменение типов/статусов, новые обязательные поля запроса, изменение
  семантики аутентификации/идемпотентности, удаление/переименование `error_code`.
- Политика deprecation: объявление в документации/OpenAPI и, в будущем, заголовки
  `Deprecation`/`Sunset`. Срок поддержки и механизм объявления требуют утверждения
  (см. раздел 12).
- `/api/v1` не поддерживается.

## 11. Безопасность и ограничения

- CORS origins — только из конфигурации; `"*"` в production запрещён.
- В production JWT-ключи должны существовать до старта; генерация на старте
  запрещена (fail-fast).
- Rate limit — базовая защита одного процесса; при нескольких инстансах требуется
  общий лимитер на Gateway/Ingress или shared-store (RFC-013).
- API-ключи хранятся только как SHA-256 (hash-at-rest); сырой секрет возвращается
  один раз при `POST /api-key` и не выдаётся через `GET /api-key`. Сохранённый ответ
  idempotency на `POST /api-key` может содержать сырой секрет в пределах TTL 24 часа.
- Логи не содержат email/username/паролей/токенов и сырого IP (только хеш IP).

## 12. Известные расхождения и открытые вопросы

1. **Пробелы в пароле.** `str_strip_whitespace=True` применяется и к `password`:
   ведущие/замыкающие пробелы удаляются. Нужно решить, сохранять ли это поведение
   или исключить `password` из strip (может быть ломающим для уже зарегистрированных
   паролей с пробелами). Решение отложено: [DEF-002](../tasks/001-deferred-hardening.md).
2. **`time_zone` при регистрации.** В `RegisterRequest` зона не валидируется; в
   `PATCH /profile` — валидируется. Нужно унифицировать (вероятно, валидировать в
   обоих местах). Решение отложено: [DEF-003](../tasks/001-deferred-hardening.md).
3. **API-ключи (остаточное).** Один ключ на пользователя гарантируется только
   приложением, не БД; у ключей нет scopes/срока жизни/истории ротаций. Сырой секрет
   при `POST` с `Idempotency-Key` хранится в теле сохранённого ответа 24 часа (см.
   ADR-002). См. [DEF-007](../tasks/001-deferred-hardening.md) и
   [DEF-008](../tasks/001-deferred-hardening.md).
4. **Проверка токенов.** `/token/verify` не проверяет blacklist/outstanding/активность;
   logout не отзывает access-токены. Это осознанное ограничение stateless-JWT, но
   клиенты должны учитывать. См. [DEF-010](../tasks/001-deferred-hardening.md).
5. **Idempotency и авторизация.** Replay проверяет валидность credential для scope,
   но не перепроверяет `is_active`/права; деактивированный пользователь с действующим
   API-ключом/access-токеном может получить сохранённый ответ до истечения TTL.
   Нужно решить: проверять активность при replay или перестраивать порядок middleware.
   См. [DEF-001](../tasks/001-deferred-hardening.md).
6. **Ротация JWT-ключей.** Нет `kid`; замена ключей инвалидирует все старые токены.
   Нужна политика ротации (перекрытие ключей/`kid`/временное принятие старых ключей).
   См. [DEF-006](../tasks/001-deferred-hardening.md).
7. **Длина токенов.** У `refresh_token`/`token` задан только `min_length=10`, без
   `max_length`; ограничение сверху — только лимит тела запроса. См.
   [DEF-011](../tasks/001-deferred-hardening.md).
8. **Rate limiting.** Per-process in-memory; для нескольких воркеров/инстансов нужен
    общий лимитер (Gateway/Redis). Требуется решить до горизонтального масштабирования.
    См. [DEF-005](../tasks/001-deferred-hardening.md).
9. **Deprecation.** Заголовки `Deprecation`/`Sunset` и сроки поддержки пока не
    реализованы; политика требует утверждения. См.
    [DEF-012](../tasks/001-deferred-hardening.md).
