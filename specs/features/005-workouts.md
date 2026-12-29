# FEAT-005: Тренировки пользователя

## Метаданные

- **Код:** FEAT-005
- **Статус:** Implemented
- **Дата:** 2026-12-16
- **Дата ревизии:** 2026-12-28
- **Область:** backend, REST API v2
- **Связанные документы:** [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [ADR-002](../architecture/ADR-002-data-model.md),
  [FEAT-014](014-workouts-import-analysis.md),
  [RFC-010](../rfc/010-idempotency.md), [RFC-014](../rfc/014-pagination.md),
  [аудит](../audit/2026-12-28-spec-compliance.md)
- **План:** [004-product-mvp/04](../tasks/004-product-mvp/04-workouts.md)
- **Реализация:** `app/application/use_cases/workouts.py`,
  `app/infrastructure/persistence/repositories/workout_repository.py`,
  `app/presentation/routers/workouts.py`,
  миграция `f7a8b9c0d1e2`.
- **Тесты:** `tests/integration/test_workouts_api.py`.

## 1. Цель

1. Пользователь ДОЛЖЕН записывать беговые тренировки и тренировки в зале.
2. Пользователь ДОЛЖЕН видеть только свои тренировки.
3. Сервер ДОЛЖЕН считать объём силовой тренировки.
4. Тренировки ДОЛЖНЫ участвовать в рейтинге по сумме минут.

## 2. Область

| Входит | Не входит |
|---|---|
| `RUNNING`, `GYM` | Другие виды спорта |
| Общие поля и JSONB `details` | GPS-маршрут и карта |
| Создание, чтение, изменение, удаление | Импорт с часов |
| Фильтры по виду и датам | Планы тренировок |
| Владелец-only доступ | Публичные тренировки и подписки |

> **Расширение FEAT-014 (2026-12-28).** Импорт GPX/TCX/FIT, новые виды
> (`CYCLING`, `SWIMMING`, `WALKING`, `HIKING`, `OTHER`), заголовок, источник
> и маршрут добавляются отдельной фичей. Ручное создание через
> `POST /api/v2/workouts` по-прежнему принимает только `RUNNING`/`GYM`;
> их правила и AC этого документа не меняются. Изменённые CHECK-ограничения
> описаны в [FEAT-014 §3.1](014-workouts-import-analysis.md).

## 3. Данные и инварианты

### 3.1 `workouts`

| Колонка | Тип | NULL | Правило |
|---|---|---|---|
| `id` | UUID | нет | PK. |
| `user_id` | UUID | нет | FK → `users.id`, `ON DELETE CASCADE`. |
| `kind` | VARCHAR(16) | нет | `RUNNING`, `GYM`. |
| `started_at` | TIMESTAMPTZ | нет | UTC; не позже текущего момента. |
| `duration_minutes` | INTEGER | нет | Больше 0. |
| `calories` | INTEGER | да | ≥0. |
| `distance_km` | DOUBLE | да | Для `RUNNING`; больше 0. |
| `total_volume_kg` | DOUBLE | да | Для `GYM`; ≥0; считает сервер. |
| `details` | JSONB | нет | Специфические поля вида. |
| `notes` | TEXT | да | До 2000 символов. |
| `created_at`, `updated_at` | TIMESTAMPTZ | нет | UTC. |

### 3.2 CHECK

- `kind IN ('RUNNING', 'GYM')` — `ck_workouts_kind`.
- `duration_minutes > 0` — `ck_workouts_duration_positive`.
- `calories IS NULL OR calories >= 0` — `ck_workouts_calories_nonnegative`.
- `RUNNING`: `distance_km > 0` — `ck_workouts_running_distance`.
- `RUNNING`: `total_volume_kg IS NULL` — `ck_workouts_running_no_volume`.
- `GYM`: `total_volume_kg >= 0` — `ck_workouts_gym_volume`.
- `GYM`: `distance_km IS NULL` — `ck_workouts_gym_no_distance`.

### 3.3 `details`

#### Бег

| Поле | Тип | Правило |
|---|---|---|
| `heart_rate_avg` | integer \| null | 30–250. |
| `elevation_gain_m` | number \| null | ≥0. |
| `rpe` | integer \| null | 1–10. |

#### Зал

| Поле | Тип | Правило |
|---|---|---|
| `rpe` | integer \| null | 1–10. |
| `exercises` | list | Непустой список. |
| `exercises[].name` | string | 1–150 символов. |
| `sets` | list | Непустой список. |
| `sets[].reps` | integer | >0. |
| `sets[].weight_kg` | number | ≥0. |

- `total_volume_kg` — сумма `reps × weight_kg` по всем подходам.
- Схема `details` проверяется Pydantic.
- Отдельные таблицы под каждый вид в MVP не вводятся.
- Индексы: `(user_id, started_at)`, `(user_id, kind)`.

### 3.4 Инварианты

- **INV-F-01.** Тренировка видна и изменяема только владельцу; чужая
  тренировка даёт `404 WORKOUT_NOT_FOUND` (BR-01, BR-02).
- **INV-F-02.** `started_at` не может быть в будущем ни при создании, ни при
  `PATCH` (BR-03).
- **INV-F-03.** `kind` после создания не меняется; `PATCH` с другим `kind`
  отклоняется (BR-04).
- **INV-F-04.** `PATCH` не принимает поля другого вида; `details` заменяет
  объект целиком, если передан (BR-05, BR-06).
- **INV-F-05.** `total_volume_kg` считает сервер при создании и изменении;
  клиентское значение не принимается (BR-07).
- **INV-F-06.** `calories` не входит в формулу рейтинга (BR-08, FEAT-006).
- **INV-F-07.** Создание требует `Idempotency-Key`; повтор с тем же ключом и
  телом не создаёт дубль (`RFC-010`, BR-09).
- **INV-F-08.** Валидация отклоняет пустые, нулевые и отрицательные значения,
  а также значения вне диапазонов §3.3.
- **INV-F-09.** Ограничения БД из §3.2 сохраняются для любых записей, включая
  обход API.
- **INV-F-10.** Список возвращает только свои тренировки, поддерживает
  `kind`, `started_from`, `started_to`, сортировку
  `started_at DESC, id DESC`, `limit` 1…100 и курсор, привязанный к фильтрам
  (`INVALID_CURSOR`, `RFC-014`, `INV-G16`).
- **INV-F-11.** Если заданы оба времени, `started_from <= started_to`; иначе
  `422 VALIDATION_ERROR`.
- **INV-F-12.** `POST /workouts` не возвращает `404`; `404 WORKOUT_NOT_FOUND`
  предусмотрен для `GET`/`PATCH`/`DELETE` по чуждой или отсутствующей
  тренировке.
- **INV-F-13.** FK `user_id` → `users.id` `ON DELETE CASCADE`; индексы
  `(user_id, started_at)`, `(user_id, kind)`.
- **INV-F-14.** Логи не содержат `notes`, `details`, пульс, RPE, вес, повторы
  и калории.
- **Сквозные:** `INV-G15` (миграции), `INV-G16` (пагинация), `INV-G17` (UTC),
  `INV-G18`–`INV-G20` (ошибки и логи), `RFC-010`, `RFC-014`.

## 4. Бизнес-правила

- **BR-01.** Тренировка видна только владельцу.
- **BR-02.** Чужая тренировка даёт `404 WORKOUT_NOT_FOUND`.
- **BR-03.** `started_at` не может быть в будущем.
- **BR-04.** `kind` после создания не меняется.
- **BR-05.** `PATCH` не принимает поля другого вида.
- **BR-06.** `PATCH` заменяет `details` целиком, если поле передано.
- **BR-07.** `total_volume_kg` считает сервер.
- **BR-08.** `calories` не входит в рейтинг.
- **BR-09.** Создание требует `Idempotency-Key`.

## 5. API

| Метод | Путь | Auth | Успех | Ошибки |
|---|---|---:|---:|---:|
| POST | `/api/v2/workouts` | да | 201 `WorkoutResponse` | 400, 401, 403, 422, 429 |
| GET | `/api/v2/workouts` | да | 200 `WorkoutPageResponse` | 400, 401, 403, 422, 429 |
| GET | `/api/v2/workouts/{id}` | да | 200 `WorkoutResponse` | 401, 403, 404, 429 |
| PATCH | `/api/v2/workouts/{id}` | да | 200 `WorkoutResponse` | 401, 403, 404, 422, 429 |
| DELETE | `/api/v2/workouts/{id}` | да | 200 `MessageResponse` | 401, 403, 404, 429 |

### 5.1 Создание

- Тело — discriminated union по `kind`.
- `RUNNING` требует `distance_km`; `GYM` требует `details.exercises`.
- `details` для бега может быть пустым объектом.
- `started_at` обязателен и не может быть в будущем.
- `POST /workouts` требует `Idempotency-Key`; ошибки:
  `400 IDEMPOTENCY_KEY_REQUIRED`, `400 INVALID_IDEMPOTENCY_KEY`,
  `401 NOT_AUTHENTICATED`, `403 USER_INACTIVE`, `422 VALIDATION_ERROR`,
  `429 RATE_LIMIT_EXCEEDED`. `404` для `POST` не предусмотрен.

### 5.2 Изменение

- `kind` обязателен в теле и должен совпадать с сохранённым.
- `details` при передаче заменяет объект целиком.
- `calories` и `notes` можно очистить через `null`.
- `distance_km` для бега нельзя очистить.
- `started_at` в будущем отклоняется.
- `PATCH /workouts/{id}` не принимает поля другого вида; ошибки:
  `401 NOT_AUTHENTICATED`, `403 USER_INACTIVE`, `404 WORKOUT_NOT_FOUND`,
  `422 VALIDATION_ERROR`, `429 RATE_LIMIT_EXCEEDED`.

### 5.3 Список

- Только свои тренировки.
- Параметры: `kind`, `started_from`, `started_to`, `limit`, `cursor`.
- Если заданы оба времени, `started_from` не может быть позже `started_to`;
  иначе `422 VALIDATION_ERROR`.
- Сортировка: `started_at DESC, id DESC`.
- `limit`: 1…100, по умолчанию 20.
- Ошибки: `400 INVALID_CURSOR`, `401 NOT_AUTHENTICATED`,
  `403 USER_INACTIVE`, `422 VALIDATION_ERROR`, `429 RATE_LIMIT_EXCEEDED`.

### 5.4 Ответ

`WorkoutResponse`: `id`, `user_id`, `kind`, `started_at`, `duration_minutes`,
`calories`, `distance_km`, `total_volume_kg`, `details`, `notes`, `created_at`,
`updated_at`.

## 6. Логи и приватность

- Use cases пишут `entering/completed` и создают span.
- Допустимые поля: `user_id`, `workout_id`, `kind`, `started_at`, а также
  неперсональные метаданные сценария: счётчики и флаги (`limit`,
  `result_count`, `has_more`, `changed_count`, `found`, `deleted`).
- Запрещено логировать `notes`, `details`, пульс, RPE, вес, повторы и калории.
  Для изменения тренировки пишется только `changed_count`, имена изменённых
  полей в лог не попадают.

## 7. Критерии приёмки

AC-01…AC-10 перенесены из
[task 04 §9](../tasks/004-product-mvp/04-workouts.md) без изменения смысла.
AC-11…AC-21 уточняют фильтры, права, границы и побочные эффекты, найденные
при аудите.

- **AC-01.** Беговая тренировка требует дистанцию; поля зала запрещены.
- **AC-02.** Тренировка зала требует упражнения и подходы; дистанция запрещена.
- **AC-03.** Сервер считает объём зала.
- **AC-04.** Чужие тренировки недоступны.
- **AC-05.** `PATCH` заменяет `details` целиком.
- **AC-06.** Тренировка с `started_at` в будущем отклоняется.
- **AC-07.** Список фильтруется по виду и датам.
- **AC-08.** Валидация отклоняет отрицательные и пустые значения.
- **AC-09.** Повтор `POST /workouts` с тем же ключом не создаёт дубль.
- **AC-10.** Тесты покрывают оба вида, CRUD и права.
- **AC-11.** Список поддерживает `started_from`/`started_to`, комбинацию с
  `kind`; `started_from > started_to` даёт `422`, а смена фильтров при
  использовании курсора — `400 INVALID_CURSOR`.
- **AC-12.** Чужие `PATCH` и `DELETE` возвращают `404 WORKOUT_NOT_FOUND` и не
  меняют тренировку.
- **AC-13.** `PATCH` с другим `kind` доходит до use case и отклоняется; `kind`
  сохранённой тренировки не меняется.
- **AC-14.** `PATCH` с полями другого вида отклоняется.
- **AC-15.** Допустимые граничные значения принимаются.
- **AC-16.** CHECK-ограничения БД отклоняют невалидные строки.
- **AC-17.** `PATCH` с `started_at` в будущем отклоняется.
- **AC-18.** `POST /workouts` без `Idempotency-Key` даёт
  `400 IDEMPOTENCY_KEY_REQUIRED`.
- **AC-19.** `PATCH` позволяет очистить `calories` и `notes` через `null`, но
  не позволяет очистить `distance_km` беговой тренировки.
- **AC-20.** `calories` не учитывается в рейтинге.
- **AC-21.** Логи use cases не содержат `notes`, `details`, пульса, RPE, веса,
  повторов и калорий.

## 8. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-08 | `tests/integration/test_workouts_api.py::test_workout_kind_specific_payload_rules`, `::test_workout_validation_and_ownership` | тест | подтверждено |
| AC-02 | INV-F-08 | `tests/integration/test_workouts_api.py::test_workout_kind_specific_payload_rules` | тест | подтверждено |
| AC-03 | INV-F-05 | `tests/integration/test_workouts_api.py::test_workout_create_list_get_update_delete` (1120 и 500), `::test_workout_accepts_boundary_values` | тест | подтверждено |
| AC-04 | INV-F-01 | `tests/integration/test_workouts_api.py::test_workout_validation_and_ownership`, `::test_workout_foreign_patch_and_delete_are_not_found` | тест | подтверждено |
| AC-05 | INV-F-04 | `tests/integration/test_workouts_api.py::test_workout_create_list_get_update_delete` | тест | подтверждено |
| AC-06 | INV-F-02 | `tests/integration/test_workouts_api.py::test_workout_validation_and_ownership` (POST), `::test_workout_patch_rejects_future_started_at` (PATCH) | тест | подтверждено |
| AC-07 | INV-F-10 | `tests/integration/test_workouts_api.py::test_workout_list_date_filters_and_kind_combination`, `::test_workout_create_list_get_update_delete` | тест | подтверждено |
| AC-08 | INV-F-08 | `tests/integration/test_workouts_api.py::test_workout_rejects_zero_and_negative_values`, `::test_workout_kind_specific_payload_rules` | тест | подтверждено |
| AC-09 | INV-F-07 | `tests/integration/test_workouts_api.py::test_workout_create_retry_with_same_idempotency_key` | тест | подтверждено |
| AC-10 | INV-F-01…INV-F-14 | `tests/integration/test_workouts_api.py` (`test_workout_create_list_get_update_delete`, `::test_workout_validation_and_ownership`, `::test_workout_foreign_patch_and_delete_are_not_found`, `::test_workout_patch_reaches_use_case_for_kind_change`) | тест | подтверждено |
| AC-11 | INV-F-10, INV-F-11 | `tests/integration/test_workouts_api.py::test_workout_list_date_filters_and_kind_combination`, `::test_workout_create_list_get_update_delete` (cursor + смена фильтра) | тест | подтверждено |
| AC-12 | INV-F-01, INV-F-12 | `tests/integration/test_workouts_api.py::test_workout_foreign_patch_and_delete_are_not_found` | тест | подтверждено |
| AC-13 | INV-F-03 | `tests/integration/test_workouts_api.py::test_workout_patch_reaches_use_case_for_kind_change` | тест | подтверждено |
| AC-14 | INV-F-04 | `tests/integration/test_workouts_api.py::test_workout_patch_reaches_use_case_for_kind_change` | тест | подтверждено |
| AC-15 | INV-F-08 | `tests/integration/test_workouts_api.py::test_workout_accepts_boundary_values` | тест | подтверждено |
| AC-16 | INV-F-09, INV-F-13 | `tests/integration/test_workouts_api.py::test_workout_db_constraints_reject_invalid_rows`; `migrations/versions/f7a8b9c0d1e2_add_product_mvp.py` | тест | подтверждено |
| AC-17 | INV-F-02 | `tests/integration/test_workouts_api.py::test_workout_patch_rejects_future_started_at` | тест | подтверждено |
| AC-18 | INV-F-07 | `tests/integration/test_workouts_api.py::test_workout_create_requires_idempotency_key`; `app/infrastructure/config.py` (`idempotency_required_paths`) | тест | подтверждено |
| AC-19 | INV-F-04 | `tests/integration/test_workouts_api.py::test_workout_patch_clears_nullable_fields_but_not_running_distance` | тест | подтверждено |
| AC-20 | INV-F-06 | `tests/integration/test_ratings_api.py::test_calories_do_not_affect_rating_score` | тест | подтверждено |
| AC-21 | INV-F-14 | `tests/integration/test_workouts_api.py::test_workout_use_case_logs_without_sensitive_fields` | тест | подтверждено |

## 9. Пробелы и открытые вопросы

Пробелы, из-за которых статус был `Review`, закрыты автоматическими тестами:

- **AC-17 / INV-F-02:** `PATCH` с будущим `started_at` — тест
  `test_workout_patch_rejects_future_started_at`.
- **AC-18 / INV-F-07:** отсутствие `Idempotency-Key` для `POST /api/v2/workouts`
  — тест `test_workout_create_requires_idempotency_key` на приложении с
  обязательными путями по умолчанию.
- **AC-19 / INV-F-04:** очистка `calories` и `notes` через `null` и запрет
  очистки `distance_km` — тест
  `test_workout_patch_clears_nullable_fields_but_not_running_distance`.
- **AC-20 / INV-F-06:** отсутствие `calories` в рейтинге — тест
  `test_calories_do_not_affect_rating_score` с заданными калориями.
- **AC-21 / INV-F-14:** логирование без `notes`, `details`, пульса, RPE, веса,
  повторов и калорий — тест
  `test_workout_use_case_logs_without_sensitive_fields`.
- Спецификация исправлена по аудиту: `404` удалён из ошибок
  `POST /api/v2/workouts`; он остаётся только у `GET`/`PATCH`/`DELETE`
  (`404 WORKOUT_NOT_FOUND`).

Открытых вопросов нет; статус переведён в `Implemented`.
