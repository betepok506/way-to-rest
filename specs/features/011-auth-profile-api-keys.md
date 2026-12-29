# FEAT-011: Аккаунт, сессии и API-ключи (backend)

## Метаданные

- **Код:** FEAT-011
- **Статус:** Implemented
- **Дата:** 2026-12-28
- **Область:** backend, REST API v2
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
  - роутеры: [auth.py](../../app/presentation/routers/auth.py),
    [token.py](../../app/presentation/routers/token.py),
    [user.py](../../app/presentation/routers/user.py);
  - схемы: [auth.py](../../app/presentation/schemas/auth.py),
    [user.py](../../app/presentation/schemas/user.py);
  - use cases: [register_user.py](../../app/application/use_cases/register_user.py),
    [authenticate_user.py](../../app/application/use_cases/authenticate_user.py),
    [refresh_token.py](../../app/application/use_cases/refresh_token.py),
    [verify_token.py](../../app/application/use_cases/verify_token.py),
    [logout_user.py](../../app/application/use_cases/logout_user.py),
    [get_current_user.py](../../app/application/use_cases/get_current_user.py),
    [update_profile.py](../../app/application/use_cases/update_profile.py),
    [api_keys.py](../../app/application/use_cases/api_keys.py);
  - безопасность и хранение:
    [jwt.py](../../app/infrastructure/security/jwt.py),
    [password.py](../../app/infrastructure/security/password.py),
    [api_keys.py](../../app/infrastructure/security/api_keys.py),
    [models.py](../../app/infrastructure/persistence/models.py),
    [user_repository.py](../../app/infrastructure/persistence/repositories/user_repository.py),
    [token_repository.py](../../app/infrastructure/persistence/repositories/token_repository.py),
    [api_key_repository.py](../../app/infrastructure/persistence/repositories/api_key_repository.py);
  - миграции: [initial_schema](../../migrations/versions/249da2a4dfd5_initial_schema.py),
    [hash_api_keys](../../migrations/versions/c4d5e6f7a8b9_hash_api_keys.py);
  - тесты: `tests/integration/test_auth_api.py`,
    `tests/integration/test_auth_hardening.py`,
    `tests/integration/test_token_api.py`, `tests/integration/test_user_api.py`,
    `tests/integration/test_idempotency.py`, `tests/e2e/test_user_flow.py`.
- **План:** отдельного task-плана нет; базовый API реализован вне
  FEAT-001…010. Отсроченные улучшения и ограничения —
  [001-deferred-hardening.md](../tasks/001-deferred-hardening.md)
  (DEF-002, DEF-003, DEF-006, DEF-007, DEF-008, DEF-009).

## 1. Цель

1. Пользователь ДОЛЖЕН зарегистрироваться по `username`, `email` и паролю,
   войти по `username` или `email`, получить пару JWT и выйти из сессии.
2. Refresh-токен ДОЛЖЕН ротироваться и отзываться; logout ДОЛЖЕН отзывать все
   активные refresh-токены пользователя.
3. Аутентифицированный пользователь ДОЛЖЕН читать `/user/me`, редактировать
   профиль (включая очистку полей через `clear_fields`) и управлять своим
   API-ключом.
4. Сервер НЕ ДОЛЖЕН раскрывать пароль, хеш пароля, raw-токены, API-ключ
   (кроме единственного ответа на создание), а также существование аккаунта
   через разные сообщения об ошибке входа.
5. Секреты НЕ ДОЛЖНЫ попадать в логи; сырой API-ключ в БД НЕ хранится.

## 2. Область

| Входит | Не входит |
|---|---|
| `POST /api/v2/auth/register` — регистрация и создание профиля | Публичный профиль `GET /api/v2/users/{username}` — [FEAT-002](002-public-profile.md) |
| `POST /api/v2/auth/login` — вход по username/email | Восстановление пароля, подтверждение email, OAuth, MFA |
| `POST /api/v2/auth/logout` — отзыв refresh-токенов | Отзыв уже выданных access-токенов (stateless JWT) |
| `POST /api/v2/token/refresh`, `POST /api/v2/token/verify` | Ротация JWT-ключей через `kid` (DEF-006) |
| `GET /api/v2/user/me`, `PATCH /api/v2/user/profile` | Frontend-формы и маршруты — [FEAT-013](013-web-auth-profile.md) |
| `GET/POST/DELETE /api/v2/user/api-key` | Scopes, срок жизни и история ротации API-ключей |
| Схемы `Authorization: Bearer` и `Authorization: Token` | Уникальный индекс `api_tokens(user_id)` — DEF-007 |
| Ограничения пароля, JWT, refresh-ротации, единый контракт ошибок | Хранение сырого API-ключа в ответе идемпотентности — DEF-008 |
| Rate limit и идемпотентность для auth/user endpoints | Фоновая очистка `outstanding_tokens`/`blacklisted_tokens` — DEF-009 |

## 3. Данные и ограничения

- `users`: `id`, `username` (UNIQUE), `email` (UNIQUE), `hashed_password`,
  `is_active`, `created_at`, `updated_at` — см.
  [ADR-002](../architecture/ADR-002-data-model.md).
- `user_profiles`: `user_id` (PK, FK → `users.id` ON DELETE CASCADE),
  `country`, `region`, `republic`, `city`, `time_zone`, `updated_at`.
- `outstanding_tokens`: `user_id` (FK → `users.id` ON DELETE CASCADE), `jti`
  (UNIQUE), `expires_at`, `created_at`.
- `blacklisted_tokens`: `jti` (UNIQUE), `expires_at`, `blacklisted_at`.
- `api_tokens`: `user_id` (FK → `users.id` ON DELETE CASCADE, индексируется),
  `key_hash` (UNIQUE), `created_at`. Уникального ограничения по `user_id` нет
  (DEF-007).
- Все колонки с датой/временем — `TIMESTAMP WITH TIME ZONE`; в коде
  используется UTC (`now_utc()`), naive datetime запрещён.
- `username` сравнивается с учётом регистра; `email` санитизируется и
  приводится к нижнему регистру до проверки уникальности.
- Длины: `username` 3–150 (латиница, цифры, `.`, `-`, `_`), `email` до 254,
  поля профиля — до 100, `time_zone` — до 64, пароль — 8…72 байта UTF-8.

## 4. Инварианты

- **INV-F-01.** `username` и `email` уникальны; в БД это закреплено
  UNIQUE-индексами `ix_users_username` и `ix_users_email`. Гонка вставки
  ДОЛЖНА давать `409 RESOURCE_CONFLICT`, а не 500.
- **INV-F-02.** Пароль хранится только как bcrypt-хеш (12 раундов);
  plaintext не возвращается и не логируется. Пароль длиннее 72 байт UTF-8
  ДОЛЖЕН отклоняться `422 VALIDATION_ERROR` (без молчаливого обрезания).
- **INV-F-03.** JWT подписывается RS256 с `iss=waytorest-api` и обязательными
  claims `exp`, `iat`, `sub`, `jti`, `token_type`, `username`. Access-токен по
  умолчанию живёт 15 минут и настраивается в пределах 1…1440 минут (не более
  24 часов, RFC-013-05); refresh — по умолчанию 24 часа и не более 24 часов.
  Access и refresh не взаимозаменяемы. Claims не содержат пароль/хеш пароля и
  иные секреты (api-v2 §2.2).
- **INV-F-04.** Refresh-токен учитывается в `outstanding_tokens` по `jti`.
  При обмене старый `jti` попадает в `blacklisted_tokens`, а повторное
  использование/отсутствие записи даёт `401 TOKEN_INVALID`. Конкурентная
  ротация имеет одного победителя. Logout добавляет в blacklist все активные
  refresh-токены пользователя. Access-токены остаются stateless до `exp`.
- **INV-F-05.** Защищённые endpoints требуют `Bearer <access>` или
  `Token <api_key>`. Схема сравнивается регистронезависимо. Отсутствие
  credentials → `401 NOT_AUTHENTICATED`; refresh в `Bearer` →
  `401 TOKEN_TYPE_INVALID`; неизвестный API-ключ → `401 INVALID_API_KEY`;
  отсутствующий пользователь → `404 USER_NOT_FOUND`; неактивный →
  `403 USER_INACTIVE`.
- **INV-F-06.** Сырой API-ключ генерируется `secrets.token_urlsafe(40)`,
  возвращается только в `POST /user/api-key` (`201`) и в БД хранится как
  SHA-256 в `api_tokens.key_hash`. `GET` отдаёт только `created_at`; ключ не
  создаётся неявно при регистрации; `DELETE` удаляет все ключи пользователя.
  Приложение поддерживает один актуальный ключ при последовательных вызовах
  (удаление прежних и вставка в одной транзакции), но БД не гарантирует
  уникальность по `user_id`: при конкурентном `POST` возможно более одного
  активного ключа (DEF-007). Ключ действует от имени всего пользователя, без
  scopes.
- **INV-F-07.** `PATCH /user/profile` обновляет только переданные поля;
  `null`/отсутствие означает «не менять». `clear_fields` очищает указанные
  поля; одновременное изменение и очистка одного поля, а также неизвестное
  поле в `clear_fields` дают `422 VALIDATION_ERROR`. `time_zone` проверяется
  через `ZoneInfo` и при ошибке даёт `422 INVALID_TIME_ZONE`.
- **INV-F-08.** Ошибки API оформляются единым контрактом
  `error_code/message/details/trace_id`. Ответы не содержат stack trace, SQL,
  введённых значений и `input` в `details.errors`. Неизвестный логин и неверный
  пароль дают одинаковый `401 INVALID_CREDENTIALS` (без user enumeration).
- **INV-F-09.** Пароли, raw-токены, `Authorization`, API-ключи, `login`,
  `email` и `username` не пишутся в логи. Ошибки сценариев логируются с
  `exc_info=True`; события содержат безопасные идентификаторы (`user_id`,
  `jti`).
- **INV-F-10.** Пути `/api/v2/auth/*` используют отдельный auth-лимит;
  превышение даёт `429 RATE_LIMIT_EXCEEDED` с `Retry-After` и `trace_id`.
  `/health`, `/ready`, `/docs`, `/redoc`, `/openapi.json` исключены из rate
  limit (см. [FEAT-012](012-health-checks.md)).
- **INV-F-11.** Для POST/PATCH auth/user endpoints поддерживается
  `Idempotency-Key`: повтор с тем же fingerprint возвращает сохранённый ответ
  (`Idempotent-Replayed: true`), другой fingerprint → `409
  IDEMPOTENCY_KEY_REUSED`, невалидный ключ → `400 INVALID_IDEMPOTENCY_KEY`.
  Повтор `POST /user/api-key` не ротирует ключ. Известное ограничение: сырой
  API-ключ может оказаться в сохранённом ответе (DEF-008).
- **INV-F-12.** Миграции обратимы (`upgrade` / `check` / `downgrade`), а
  ограничения БД (UNIQUE, FK CASCADE, типы времени с таймзоной) применяются
  именно миграциями, а не `create_all()` (INV-G15).

## 5. Бизнес-правила

- **BR-01.** При регистрации сначала санитизируются и проверяются уникальность
  `username` (регистр значим) и `email` (lower-case), затем хешируется пароль;
  API-ключ не создаётся; ответ — `201 UserResponse` без секретов.
- **BR-02.** Логин ищется как `username`, затем как `email` в нижнем регистре.
  Неверный пароль и неизвестный пользователь неразличимы по ответу.
- **BR-03.** Logout отзывает только refresh-токены; access-токен действует до
  `exp`. Это осознанный компромисс stateless JWT.
- **BR-04.** `POST /token/verify` проверяет только криптографическую
  валидность JWT (подпись, `iss`, `exp`, claims) и возвращает `token_type`;
  blacklist, outstanding и активность пользователя не проверяются (см.
  api-v2 §12).
- **BR-05.** Сроки жизни JWT соответствуют api-v2 §2.2 и RFC-013-05: access по
  умолчанию 15 минут (`JWT_ACCESS_TOKEN_MINUTES`, допустимо 1…1440 минут, не
  более 24 часов), refresh по умолчанию 24 часа (`JWT_REFRESH_TOKEN_HOURS`,
  допустимо 1…24 часа). Оба срока не превышают 24 часов.
- **BR-06.** Пароль при регистрации/логине проходит `str_strip_whitespace` —
  принятое ограничение DEF-002. `time_zone` при регистрации сохраняется без
  валидации — открытый вопрос DEF-003 (в `PATCH /user/profile` зона
  проверяется).
- **BR-07.** Очистка профиля реализована через `clear_fields` (api-v2 §9.8,
  тест `test_update_profile_clears_fields`).
- **BR-08.** Один активный API-ключ при последовательных вызовах — гарантия
  приложения, а не БД: при конкурентных `POST /api-key` возможны несколько
  ключей до появления уникального индекса (DEF-007). Сырой ключ в сохранённом
  ответе идемпотентности — известное ограничение DEF-008.

## 6. API и поведение

Точные пути, схемы, коды и примеры — в [api-v2.md](../contracts/api-v2.md)
§9.2–§9.11 и [error-catalog.md](../contracts/error-catalog.md).

| Метод | Путь | Auth | Успех | Основные ошибки |
|---|---|---|---|---|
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

- Коды ошибок: `INVALID_CREDENTIALS`, `USER_INACTIVE`, `USERNAME_TAKEN`,
  `EMAIL_TAKEN`, `RESOURCE_CONFLICT`, `TOKEN_EXPIRED`, `TOKEN_INVALID`,
  `TOKEN_TYPE_INVALID`, `INVALID_API_KEY`, `NOT_AUTHENTICATED`,
  `PROFILE_NOT_FOUND`, `USER_NOT_FOUND`, `API_KEY_NOT_FOUND`,
  `INVALID_TIME_ZONE`, `VALIDATION_ERROR`, `RATE_LIMIT_EXCEEDED`.
- OpenAPI публикует `BearerAuth` и `TokenAuth`; защищённые endpoints имеют
  оба варианта security, публичные — без `security`.
- Ответы `TokenPairResponse` содержат `access_token`, `refresh_token`,
  `token_type=Bearer`, `access_expires_at`, `refresh_expires_at`.
- Идемпотентность и rate limit описаны в §4–§5
  [api-v2.md](../contracts/api-v2.md); поведение проверяется тестами
  `tests/integration/test_idempotency.py` и
  `tests/integration/test_rate_limit.py`.
- Логи сценариев (префиксы): `register.*`, `authenticate.*`,
  `refresh_token.*`, `verify_token.*`, `logout.*`, `get_current_user.*`,
  `update_profile.*`, `create_api_key.*`, `get_api_key.*`,
  `revoke_api_key.*`; секреты и PII не пишутся.

## 7. Критерии приёмки

- **AC-01.** Валидная регистрация создаёт пользователя и профиль и возвращает
  `201 UserResponse` без пароля, хеша, токенов и API-ключа; ключ не создаётся
  при регистрации.
- **AC-02.** Повторный `username`/`email` даёт `409 USERNAME_TAKEN`/
  `EMAIL_TAKEN`; email сравнивается без учёта регистра; гонка вставки даёт
  `409 RESOURCE_CONFLICT`.
- **AC-03.** Невалидная регистрация (короткий/длинный пароль >72 байт,
  лишнее поле) даёт `422 VALIDATION_ERROR` без эха пароля и введённых
  значений.
- **AC-04.** Вход по username или email выдаёт пару JWT; неверный
  логин/пароль даёт `401 INVALID_CREDENTIALS` без user enumeration;
  неактивный пользователь — `403 USER_INACTIVE`.
- **AC-05.** Logout требует авторизацию, отзывает все активные refresh-токены;
  отозванный refresh больше не проходит refresh.
- **AC-06.** Refresh ротирует пару; старый refresh отзывается; access-токен в
  refresh даёт `TOKEN_TYPE_INVALID`; мусорный токен — `TOKEN_INVALID`;
  конкурентная ротация даёт одного победителя.
- **AC-07.** Verify принимает access и refresh и возвращает `user_id`,
  `username`, `token_type`; невалидный токен даёт `TOKEN_INVALID`, истёкший —
  `TOKEN_EXPIRED`.
- **AC-08.** Защищённые endpoints: без credentials — `401
  NOT_AUTHENTICATED`; работают `Bearer` и `Token`; refresh в `Bearer` —
  `401 TOKEN_TYPE_INVALID`; неактивный пользователь — `403 USER_INACTIVE`;
  удалённый — `404 USER_NOT_FOUND`.
- **AC-09.** `GET /user/me` возвращает `user` и `profile` (включая
  `time_zone`); отсутствие профиля даёт `404 PROFILE_NOT_FOUND`.
- **AC-10.** `PATCH /user/profile` обновляет только переданные поля,
  поддерживает `clear_fields`, запрещает одновременное изменение и очистку,
  проверяет `time_zone` и максимальные длины.
- **AC-11.** API-ключ: `POST` возвращает сырой секрет один раз (`201`), `GET`
  отдаёт только метаданные, у нового пользователя ключа нет, `DELETE`
  отзывает ключ, отозванный/неизвестный ключ даёт `401 INVALID_API_KEY`, в БД
  хранится SHA-256; схема `Token` работает.
- **AC-12.** Повторный (последовательный) `POST /user/api-key` отзывает прежний
  ключ: старый ключ перестаёт работать; конкурентный `POST` завершается
  согласованно (ключ действует тогда и только тогда, когда его хеш сохранён),
  но БД не гарантирует единственность ключа при гонке (DEF-007).
- **AC-13.** Ошибки 404/405/422/413 используют единый формат
  `error_code/message/details/trace_id`, не раскрывают stack trace, SQL и
  введённые значения.
- **AC-14.** OpenAPI объявляет `BearerAuth` и `TokenAuth`; защищённые
  endpoints имеют security, публичные — нет.
- **AC-15.** Превышение auth-лимита даёт `429 RATE_LIMIT_EXCEEDED` с
  `Retry-After` и `trace_id`.
- **AC-16.** Idempotency для auth/user: replay регистрации и API-ключа,
  конфликт fingerprint, невалидный ключ, обязательный ключ; ошибка
  логируется без секретов.
- **AC-17.** JWT: RS256, `iss`, обязательные claims; access по умолчанию 15
  минут и настраивается в пределах 1…1440 минут (не более 24 часов,
  RFC-013-05), refresh по умолчанию 24 часа и не более 24 часов; access и
  refresh не взаимозаменяемы; claims не содержат пароль, хеш пароля и сырой
  API-ключ.
- **AC-18.** Логи auth/user сценариев не содержат пароль, login/email/
  username, raw-токены и API-ключи; ошибки логируются с `exc_info=True`.
- **AC-19.** Миграции обратимы, а UNIQUE/FK/временные колонки создаются
  миграциями; повторяющиеся `username`/`email`/`key_hash` не допускаются.
- **AC-20.** В production отсутствие JWT-ключей приводит к fail-fast
  (`JWT_KEYS_MISSING`), а не к автогенерации ключей.

## 8. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-01, INV-F-02, INV-F-06 | `tests/integration/test_auth_api.py::test_register_creates_user`; `tests/e2e/test_user_flow.py::test_full_user_flow`; `tests/integration/test_user_api.py::test_new_user_has_no_api_key_until_created` | тест | подтверждено |
| AC-02 | INV-F-01 | `tests/integration/test_auth_api.py::test_register_duplicate_username_conflict`; `::test_register_duplicate_email_conflict`; `::test_register_duplicate_email_case_insensitive`; `tests/integration/test_auth_hardening.py::test_register_insert_race_returns_resource_conflict`; `::test_repository_unique_violation_raises_resource_conflict`; `app/infrastructure/persistence/repositories/user_repository.py` (`RESOURCE_CONFLICT`) | тест + код | подтверждено |
| AC-03 | INV-F-02, INV-F-08 | `tests/integration/test_auth_api.py::test_register_validation_error`; `::test_register_password_too_long_in_bytes`; `tests/integration/test_error_contract.py::test_unknown_field_forbidden_by_schema` | тест | подтверждено |
| AC-04 | INV-F-03, INV-F-05, INV-F-08 | `tests/integration/test_auth_api.py::test_login_by_username`; `::test_login_by_email`; `::test_login_wrong_password`; `::test_login_unknown_user`; `::test_login_inactive_user` | тест | подтверждено |
| AC-05 | INV-F-04 | `tests/integration/test_auth_api.py::test_logout_requires_auth`; `::test_logout_revokes_refresh_tokens`; `tests/e2e/test_user_flow.py::test_full_user_flow` | тест | подтверждено |
| AC-06 | INV-F-04 | `tests/integration/test_token_api.py::test_refresh_rotates_tokens`; `::test_refresh_rejects_reused_token`; `::test_refresh_with_access_token_rejected`; `::test_refresh_garbage_token_rejected`; `::test_concurrent_refresh_rotation_has_single_winner` | тест | подтверждено |
| AC-07 | INV-F-03 | `tests/integration/test_token_api.py::test_verify_access_token`; `::test_verify_accepts_refresh_token`; `::test_verify_invalid_token_rejected`; `tests/integration/test_auth_hardening.py::test_expired_access_token_rejected_by_verify`; `::test_expired_refresh_token_rejected_by_refresh`; `::test_expired_access_token_rejected_by_protected_endpoint` | тест | подтверждено |
| AC-08 | INV-F-05 | `tests/integration/test_user_api.py::test_me_requires_auth`; `::test_me_via_api_key_scheme`; `::test_update_profile_requires_auth`; `::test_protected_endpoint_rejects_deactivated_user`; `::test_protected_endpoint_rejects_deleted_user`; `::test_protected_endpoint_rejects_refresh_token_as_bearer` | тест | подтверждено |
| AC-09 | INV-F-05 | `tests/integration/test_user_api.py::test_me_returns_user_and_profile`; `tests/integration/test_public_profile.py::test_public_profile_missing_profile_returns_profile_not_found`; `tests/integration/test_auth_hardening.py::test_me_missing_profile_returns_profile_not_found` | тест | подтверждено |
| AC-10 | INV-F-07, INV-F-08 | `tests/integration/test_user_api.py::test_update_profile`; `::test_update_profile_clears_fields`; `::test_update_profile_rejects_invalid_time_zone`; `::test_update_profile_enforces_max_length`; `tests/e2e/test_user_flow.py::test_full_user_flow` | тест | подтверждено |
| AC-11 | INV-F-06 | `tests/integration/test_user_api.py::test_api_key_create_returns_new_key`; `::test_new_user_has_no_api_key_until_created`; `::test_api_key_revoke_twice_returns_404`; `::test_revoked_api_key_is_rejected`; `::test_api_key_stored_as_hash`; `::test_me_via_api_key_scheme` | тест | подтверждено |
| AC-12 | INV-F-06 | `tests/integration/test_user_api.py::test_api_key_create_returns_new_key`; `tests/integration/test_auth_hardening.py::test_api_key_rotation_invalidates_previous_key`; `::test_concurrent_api_key_creation_returns_consistent_results`; `app/application/use_cases/api_keys.py` | тест + код | подтверждено (последовательная ротация; конкурентный сценарий — согласованный результат, уникальность в БД не гарантируется — DEF-007) |
| AC-13 | INV-F-08 | `tests/integration/test_error_contract.py::test_not_found_route_has_unified_format`; `::test_method_not_allowed_has_unified_format`; `::test_unknown_field_forbidden_by_schema`; `::test_query_model_coerces_string_and_rejects_unknown_field`; `::test_payload_too_large_unified`; `::test_body_limit_rejects_chunked_body`; `tests/integration/test_auth_api.py::test_register_validation_error` | тест | подтверждено |
| AC-14 | INV-F-05 | `tests/integration/test_openapi_security.py::test_openapi_declares_bearer_and_token_auth` | тест | подтверждено |
| AC-15 | INV-F-10 | `tests/integration/test_rate_limit.py::test_auth_rate_limit_exceeded` | тест | подтверждено |
| AC-16 | INV-F-11, INV-F-09 | `tests/integration/test_idempotency.py::test_register_replays_stored_response`; `::test_authenticated_request_replays_response`; `::test_same_key_with_different_body_conflicts`; `::test_invalid_idempotency_key_rejected`; `::test_idempotency_error_is_logged_without_secrets`; `::test_idempotency_with_api_key_auth`; `::test_in_progress_key_conflicts`; `::test_repository_purges_expired_keys`; `::test_required_idempotency_key` | тест | подтверждено |
| AC-17 | INV-F-03 | `tests/integration/test_auth_hardening.py::test_access_and_refresh_token_claims_and_ttl`; `::test_jwt_ttl_settings_enforce_rfc_and_api_v2_limits`; `app/infrastructure/security/jwt.py`; `app/infrastructure/config.py`; `specs/contracts/api-v2.md` §2.2 | тест + код | подтверждено |
| AC-18 | INV-F-09 | `tests/integration/test_idempotency.py::test_idempotency_error_is_logged_without_secrets`; `tests/integration/test_auth_hardening.py::test_auth_user_logs_do_not_contain_pii_or_secrets`; `app/application/use_cases/register_user.py`; `app/application/use_cases/authenticate_user.py`; `app/application/use_cases/refresh_token.py`; `app/application/use_cases/update_profile.py` | тест + код | подтверждено |
| AC-19 | INV-F-01, INV-F-12 | `tests/integration/test_migrations.py::test_migrations_upgrade_check_downgrade_upgrade`; `migrations/versions/249da2a4dfd5_initial_schema.py`; `migrations/versions/c4d5e6f7a8b9_hash_api_keys.py`; `tests/integration/test_auth_api.py::test_register_duplicate_username_conflict`; `tests/integration/test_user_api.py::test_api_key_stored_as_hash` | миграция + тест | подтверждено |
| AC-20 | INV-F-03 | `tests/integration/test_startup.py::test_production_requires_jwt_keys`; `app/infrastructure/security/jwt.py` | тест | подтверждено |

## 9. Пробелы и расхождения доказательств

Незакрытых пунктов нет: все AC подтверждены автоматическими тестами и
проверками, статус — `Implemented`.

Закрытые в этой проверке пункты:

- **AC-02:** добавлены тесты гонки вставки (`409 RESOURCE_CONFLICT`).
- **AC-07:** добавлены тесты истёкшего JWT для verify, refresh и защищённого
  endpoint (`401 TOKEN_EXPIRED`).
- **AC-09:** добавлен тест отсутствующего профиля для `GET /user/me`
  (`404 PROFILE_NOT_FOUND`).
- **AC-12:** добавлены тесты ротации и конкурентного `POST /api-key`.
- **AC-17:** контракт TTL синхронизирован с api-v2 §2.2 и RFC-013-05
  (access 1…1440 минут, по умолчанию 15; refresh ≤ 24 часов); добавлены тесты
  claims/TTL.
- **AC-18:** добавлен тест логов auth/user без PII и секретов.

## 10. Проверки

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/python -m pytest \
  tests/integration/test_auth_api.py \
  tests/integration/test_auth_hardening.py \
  tests/integration/test_token_api.py \
  tests/integration/test_user_api.py \
  tests/integration/test_idempotency.py \
  tests/integration/test_error_contract.py \
  tests/integration/test_openapi_security.py \
  tests/integration/test_rate_limit.py \
  tests/integration/test_startup.py \
  tests/integration/test_migrations.py \
  tests/e2e/test_user_flow.py
```

Ожидается: линтеры и mypy без ошибок, все перечисленные тесты проходят на
PostgreSQL (testcontainers).

## 11. Не входит

- Публичный профиль и его контракт — [FEAT-002](002-public-profile.md).
- Frontend-формы, маршруты и хранение токенов — [FEAT-013](013-web-auth-profile.md).
- Сброс пароля, подтверждение email, OAuth/OpenID Connect, MFA.
- Scopes, срок действия, история ротации и ограничение числа API-ключей на
  уровне БД.
- Отзыв access-токенов при logout, хранение access-токенов в БД.
- Ротация JWT-ключей с `kid` (DEF-006), фоновое удаление истёкших
  outstanding/blacklisted записей (DEF-009).
- Распределённый rate limiter (DEF-005).
- Хранение сырого API-ключа в теле ответа идемпотентности (DEF-008).
- Валидация `time_zone` при регистрации (DEF-003) и сохранение пробелов в
  пароле (DEF-002).

## 12. Открытые вопросы

- **DEF-002.** `str_strip_whitespace=True` удаляет пробелы по краям пароля.
  Это принятое ограничение; менять поведение без миграции существующих
  учётных записей нельзя.
- **DEF-003.** `time_zone` при регистрации не валидируется, а в
  `PATCH /user/profile` — валидируется. Нужно унифицировать (вероятно,
  проверять в обоих местах).
- **DEF-007.** Нужен ли частичный уникальный индекс `api_tokens(user_id)` и
  обработка `IntegrityError` как доменной ошибки/повтора; сейчас конкурентный
  `POST /api-key` может оставить несколько активных ключей.
- **DEF-008.** Сырой API-ключ может храниться в `idempotency_keys` до 24
  часов. Нужно решение: не сохранять такие ответы либо хранить в
  зашифрованном/усечённом виде.
- **DEF-009.** Очистка `outstanding_tokens` и `blacklisted_tokens` по
  retention-политике пока отсутствует.
