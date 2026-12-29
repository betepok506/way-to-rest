# FEAT-002: Публичный профиль пользователя

## Метаданные

- **Код:** FEAT-002
- **Статус:** Implemented
- **Дата:** 2026-12-15
- **Область:** backend, REST API v2
- **Связанные документы:** [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [ADR-002](../architecture/ADR-002-data-model.md),
  [FEAT-011](011-auth-profile-api-keys.md),
  [003-public-profile-and-bbox.md](../tasks/003-public-profile-and-bbox.md),
  [RFC-003](../rfc/003-fastapi.md), [RFC-005](../rfc/005-errors.md),
  [RFC-006](../rfc/006-database.md), [RFC-008](../rfc/008-datetime.md),
  [RFC-014](../rfc/014-pagination.md).
- **Реализация:** `app/presentation/routers/users.py`,
  `app/application/use_cases/get_public_profile.py`,
  `app/presentation/schemas/user.py`,
  `app/infrastructure/persistence/repositories/user_repository.py`; тесты
  `tests/integration/test_public_profile.py`, `tests/test_architecture.py`.
- **План:** [003-public-profile-and-bbox.md](../tasks/003-public-profile-and-bbox.md).

## 1. Цель

1. Пользователь ДОЛЖЕН получать публичную часть профиля по `username`.
2. Сервер НЕ ДОЛЖЕН раскрывать email, признак активности, часовой пояс и технические поля.
3. Неактивный или отсутствующий пользователь ДОЛЖЕН давать `404 USER_NOT_FOUND`.

## 2. API

- Метод и путь: `GET /api/v2/users/{username}`.
- Авторизация: не требуется.
- Путь принимает `username` длиной 3–150 символов.
- Поиск выполняется только по `username`. Email для поиска не используется.
- Ответ `200 PublicUserProfileResponse`:

| Поле | Тип |
|---|---|
| `id` | UUID |
| `username` | string |
| `country` | string \| null |
| `region` | string \| null |
| `republic` | string \| null |
| `city` | string \| null |

- `email`, `is_active`, `time_zone`, `created_at`, `updated_at` и API-ключи
  НЕ возвращаются.
- Ошибки: `404 USER_NOT_FOUND`, `404 PROFILE_NOT_FOUND`, `422 VALIDATION_ERROR`, `429`.
- Полный API аутентификации, сессий, редактирования профиля и API-ключей —
  [FEAT-011](011-auth-profile-api-keys.md); эта спека покрывает только публичную
  часть профиля.

## 3. Инварианты

- **INV-F-01. Поиск по username.** Публичный профиль ищется только по
  `users.username` точным сравнением; email в поиске не участвует. В БД
  `users.username` уникален (UNIQUE/индекс `ix_users_username`). Ссылки:
  ADR-002, RFC-006.
- **INV-F-02. Неактивный неотличим от отсутствующего.** Неизвестный и
  неактивный (`is_active = false`) пользователь оба дают
  `404 USER_NOT_FOUND`; признак активности в ответе не раскрывается. Ссылки:
  RFC-005, RFC-013.
- **INV-F-03. Профиль обязателен.** Публичная часть берётся из
  `user_profiles` по `users.id`; при отсутствии строки профиля сервер возвращает
  `404 PROFILE_NOT_FOUND`. В БД `user_profiles.user_id` — PK и FK →
  `users.id` с `ON DELETE CASCADE`. Ссылки: ADR-002, RFC-005, RFC-006.
- **INV-F-04. Публичный состав ответа.** `PublicUserProfileResponse` содержит
  ровно `id`, `username`, `country`, `region`, `republic`, `city`, использует
  `strict=True` и `extra="forbid"`; email, `is_active`, `time_zone`,
  `created_at`, `updated_at` и API-ключи не возвращаются, ORM-объекты не
  выходят наружу. Ссылки: RFC-003, INV-G03, §2.
- **INV-F-05. Границы username.** `username` в пути — от 3 до 150 символов;
  меньше 3 или больше 150 даёт `422 VALIDATION_ERROR`. Ссылки: RFC-003,
  RFC-005.
- **INV-F-06. Наблюдаемость и PII.** Сценарий создаёт спан
  `use_case.get_public_profile` и логирует `get_public_profile.entering`, затем
  `get_public_profile.completed` с `user_id`; `username` и email в логи не
  записываются. Ссылки: RFC-001, RFC-002, INV-G07.
- **INV-F-07. Архитектурные границы.** Use case находится в application,
  роутер тонкий и не содержит SQL, репозиторий — единственное место SQL,
  naive datetime запрещён; внешние слои не импортируются из ядра. Ссылки:
  INV-G01, INV-G02, INV-G03, INV-G17, RFC-003, RFC-006.

## 4. Архитектура и логи

- Use case: `GetPublicProfileUseCase`.
- Порт: `UserRepository.get_by_username`, `UserRepository.get_profile`.
- Роутер: `app/presentation/routers/users.py`.
- Схема ответа: `app/presentation/schemas/user.py` (`PublicUserProfileResponse`).
- Сценарий создаёт спан `use_case.get_public_profile`.
- Сценарий логирует `get_public_profile.entering` и `get_public_profile.completed`
  с `user_id`.
- `username` и email в логи НЕ записываются.
- HTTP-вход и результат запроса логирует `RequestContextMiddleware`.

## 5. Тесты

- Возвращаются только публичные поля.
- Email, `is_active`, `time_zone` и технические поля отсутствуют.
- Неизвестный и неактивный пользователь дают 404.
- Активный пользователь без профиля даёт `404 PROFILE_NOT_FOUND`.
- Границы `username` 3–150 и `422 VALIDATION_ERROR` вне диапазона.
- Создаётся спан `use_case.get_public_profile`.
- Логи содержат последовательность сценария и не содержат username/email.

## 6. Критерии приёмки

- **AC-01.** Анонимный `GET /api/v2/users/{username}` для активного
  пользователя с профилем возвращает `200` и ровно поля `id`, `username`,
  `country`, `region`, `republic`, `city`.
- **AC-02.** Ответ не содержит `email`, `is_active`, `time_zone`,
  `created_at`, `updated_at` и API-ключи.
- **AC-03.** Неизвестный и неактивный пользователь возвращают
  `404 USER_NOT_FOUND`; поиск выполняется только по `username`.
- **AC-04.** Активный пользователь без записи профиля возвращает
  `404 PROFILE_NOT_FOUND`.
- **AC-05.** `username` длиной 3–150 проходит валидацию пути; `username`
  короче 3 или длиннее 150 символов даёт `422 VALIDATION_ERROR`.
- **AC-06.** Сценарий создаёт спан `use_case.get_public_profile` и логирует
  последовательность `get_public_profile.entering` →
  `user_repository.get_by_username.entering` → `get_public_profile.completed`;
  поля `username` и `email` в логах отсутствуют.
- **AC-07.** Код сценария соблюдает архитектурные инварианты: SQL только в
  репозитории, роутер не содержит SQL, naive datetime и импорты наружу
  отсутствуют.

## 7. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-01, INV-F-04 | `tests/integration/test_public_profile.py::test_public_profile_contains_only_public_fields` | тест | подтверждено |
| AC-02 | INV-F-04 | `tests/integration/test_public_profile.py::test_public_profile_contains_only_public_fields`; `app/presentation/schemas/user.py` (`PublicUserProfileResponse`) | тест | подтверждено |
| AC-03 | INV-F-01, INV-F-02 | `tests/integration/test_public_profile.py::test_public_profile_hides_unknown_and_inactive_users`; `app/infrastructure/persistence/repositories/user_repository.py::get_by_username` | тест | подтверждено |
| AC-04 | INV-F-03 | `tests/integration/test_public_profile.py::test_public_profile_missing_profile_returns_profile_not_found` | тест | подтверждено |
| AC-05 | INV-F-05 | `tests/integration/test_public_profile.py::test_public_profile_validates_username_length`; `app/presentation/routers/users.py` | тест | подтверждено |
| AC-06 | INV-F-06 | `tests/integration/test_public_profile.py::test_public_profile_creates_use_case_span`; `test_public_profile_logs_sequence_without_username` | тест | подтверждено |
| AC-07 | INV-F-07 | `tests/test_architecture.py::test_core_layers_do_not_import_outer_layers`; `test_routers_do_not_contain_sql`; `test_core_layers_do_not_contain_sql`; `test_app_does_not_use_naive_datetime` | тест | подтверждено |

## 8. Проверки

- `.venv/bin/python -m pytest tests/integration/test_public_profile.py tests/test_architecture.py --no-cov`
- `.venv/bin/python scripts/check_specs.py`
