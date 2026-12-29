# 04: Тренировки пользователя

## Метаданные

- **Статус:** Implemented
- **Эпик:** 4
- **Зависит от:** базовые пользователи и auth
- **Связанные документы:** [api-v2.md](../../contracts/api-v2.md),
  [error-catalog.md](../../contracts/error-catalog.md),
  [RFC-010](../../rfc/010-idempotency.md)

## 1. Исходное состояние на дату планирования

> Историческое описание до реализации; на 2026-12-28 этап выполнен, статус
> Implemented.

- Тренировок в системе нет.
- Профиль пользователя содержит `country`, `region`, `republic`, `city`.
- Справочник `sport_types` используется событиями.
- Публичной аналитики тренировок нет.

## 2. MVP-решение

- Поддерживаются два вида: `RUNNING` и `GYM`.
- Общие поля хранятся в колонках таблицы `workouts`.
- Специфические поля хранятся в JSONB `details`.
- Общие числовые поля доступны для агрегации.
- `calories` необязательны.
- `started_at` не может быть в будущем; плановые тренировки в MVP не ведутся.
- Единицы: километр, минута, килограмм, килокалория.
- В MVP используется собственный `kind`; объединение со справочником `sport_types` — следующая итерация.
- В MVP нет GPS-маршрута, импорта с устройств и планов тренировок.
- Данные тренировки видит только владелец.
- Создание тренировки требует `Idempotency-Key`.

## 3. Поля

### Общие поля

| Поле | Тип | Правило |
|---|---|---|
| `id` | UUID | PK. |
| `user_id` | UUID | FK → `users.id`, `ON DELETE CASCADE`, владелец. |
| `kind` | VARCHAR(16) | CHECK: `RUNNING` или `GYM`. |
| `started_at` | TIMESTAMPTZ | Начало тренировки, UTC; не позже текущего момента. |
| `duration_minutes` | INTEGER | Больше 0. |
| `calories` | INTEGER | NULL или ≥0, ккал. |
| `notes` | TEXT | NULL или до 2000 символов. |
| `details` | JSONB | Специфические поля вида. |
| `created_at`, `updated_at` | TIMESTAMPTZ | UTC. |

### Поля бега

| Поле | Где хранить | Правило |
|---|---|---|
| `distance_km` | Колонка `workouts` | Обязательно для `RUNNING`, больше 0. |
| `heart_rate_avg` | `details` | NULL или 30–250. |
| `elevation_gain_m` | `details` | NULL или ≥0. |
| `rpe` | `details` | NULL или 1–10. |

- Средний темп не хранится; вычисляется из дистанции и времени.
- Темп и скорость в MVP не являются отдельными фильтрами.

### Поля тренажёрного зала

| Поле | Где хранить | Правило |
|---|---|---|
| `exercises` | `details` | Непустой список упражнений. |
| `name` упражнения | `details` | 1–150 символов. |
| `sets` | `details` | Непустой список подходов. |
| `reps` | `details` | Больше 0. |
| `weight_kg` | `details` | ≥0. |
| `total_volume_kg` | Колонка `workouts` | Сумма `reps × weight_kg`; считает сервер. |
| `rpe` | `details` | NULL или 1–10. |

Пример `details` для зала:

```json
{
  "rpe": 7,
  "exercises": [
    {
      "name": "Жим лёжа",
      "sets": [
        {"reps": 10, "weight_kg": 60},
        {"reps": 8, "weight_kg": 65}
      ]
    }
  ]
}
```

## 4. Хранение

- Одна таблица `workouts` хранит общие поля и JSONB `details`.
- Общие метрики (`duration_minutes`, `distance_km`, `total_volume_kg`) лежат в колонках.
- Схема `details` проверяется Pydantic на входе и выходе.
- Новая дисциплина добавляет новый `kind` и схему `details`.
- Нормализация упражнений зала в отдельные таблицы — следующая итерация.
- Отдельные таблицы под каждый вид спорта в MVP не вводятся.
- Индексы: `(user_id, started_at)`, `(user_id, kind)`.
- CHECK: `kind IN ('RUNNING', 'GYM')`, `duration_minutes > 0`,
  `calories IS NULL OR calories >= 0`.
- CHECK: `kind = 'RUNNING'` требует `distance_km IS NOT NULL AND distance_km > 0`
  и `total_volume_kg IS NULL`.
- CHECK: `kind = 'GYM'` требует `total_volume_kg IS NOT NULL AND total_volume_kg >= 0`
  и `distance_km IS NULL`.
- Несовпадение вида и полей отклоняется `422 VALIDATION_ERROR`.
- `PATCH` заменяет объект `details` целиком, если поле передано.
- Частичный merge вложенных подходов не поддерживается.
- `started_at` проверяется в use case, а не CHECK-ограничением.

## 5. Use cases

| ID | Use case | Актор | Основной поток | Результат |
|---|---|---|---|---|
| WRK-01 | Записать беговую тренировку | Пользователь | Отправляет `POST /workouts` с `kind=RUNNING`. | `201 WorkoutResponse`. |
| WRK-02 | Записать тренировку в зале | Пользователь | Отправляет `POST /workouts` с `kind=GYM`. | `201 WorkoutResponse`. |
| WRK-03 | Смотреть свои тренировки | Пользователь | Запрашивает `GET /workouts` с фильтрами `kind`, `started_from`, `started_to` и пагинацией. | Страница своих тренировок. |
| WRK-04 | Открыть тренировку | Пользователь | Запрашивает `GET /workouts/{id}`. | `200 WorkoutResponse`. |
| WRK-05 | Изменить тренировку | Пользователь | Отправляет `PATCH /workouts/{id}`. | `200 WorkoutResponse`. |
| WRK-06 | Удалить тренировку | Пользователь | Отправляет `DELETE /workouts/{id}`. | `200 MessageResponse`. |

- Пользователь видит и изменяет только свои тренировки.
- Чужая тренировка даёт `404`, чтобы не раскрывать её существование.
- `kind` при изменении не меняется; для смены вида создаётся новая тренировка.
- `PATCH` не принимает поля другого вида.
- `PATCH` с `details` заменяет `details` целиком.
- `PATCH` с `distance_km` не меняет `kind`; `total_volume_kg` вычисляет сервер.
- `calories` не входит в рейтинг MVP.
- Сервер пересчитывает `total_volume_kg` при создании и изменении.
- `started_at` не может быть позже текущего времени.

## 6. Роутеры

| Метод | Путь | Авторизация | Назначение |
|---|---|---|---|
| POST | `/api/v2/workouts` | да | Создать тренировку. |
| GET | `/api/v2/workouts` | да | Свои тренировки; фильтры `kind`, `started_from`, `started_to`; пагинация. |
| GET | `/api/v2/workouts/{workout_id}` | да | Открыть свою тренировку. |
| PATCH | `/api/v2/workouts/{workout_id}` | да | Изменить свою тренировку. |
| DELETE | `/api/v2/workouts/{workout_id}` | да | Удалить свою тренировку. |

- `POST /workouts` принимает discriminated union по `kind`.
- `POST /workouts` требует `Idempotency-Key`; включить путь в `IDEMPOTENCY_REQUIRED_PATHS`.
- `GET /workouts` сортирует по `started_at DESC, id DESC`.
- В MVP нет публичного списка тренировок.
- Лимиты списка: 1…100, по умолчанию 20.
- Ошибки `POST /workouts`: `400 IDEMPOTENCY_KEY_REQUIRED`,
  `400 INVALID_IDEMPOTENCY_KEY`, `401 NOT_AUTHENTICATED`, `403 USER_INACTIVE`,
  `422 VALIDATION_ERROR`, `429 RATE_LIMIT_EXCEEDED`.
- Ошибки `GET /workouts`: `400 INVALID_CURSOR`, `401 NOT_AUTHENTICATED`,
  `403 USER_INACTIVE`, `422 VALIDATION_ERROR`, `429 RATE_LIMIT_EXCEEDED`.
- Ошибки `GET|PATCH|DELETE /workouts/{workout_id}`: `401 NOT_AUTHENTICATED`,
  `403 USER_INACTIVE`, `404 WORKOUT_NOT_FOUND`, `422 VALIDATION_ERROR` (PATCH),
  `429 RATE_LIMIT_EXCEEDED`.
- Код `WORKOUT_NOT_FOUND` добавить в error-catalog.

## 7. Логи и приватность

- Use cases тренировок создают span и пишут `entering/completed`.
- В логах допустимы `user_id`, `workout_id`, `kind`, `started_at`, счётчики.
- Запрещено логировать `notes`, `details`, пульс, RPE, вес, повторы и калории.
- Тренировки не публичны; доступ проверяет владелец.

## 8. Шаги

1. Создать feature-спеку тренировок; обновить ADR-002, api-v2 и error-catalog.
2. Добавить таблицу `workouts` и миграцию.
3. Добавить domain, DTO, порты и репозиторий.
4. Добавить Pydantic-схемы `RUNNING` и `GYM`.
5. Реализовать создание, чтение, изменение и удаление.
6. Добавить идемпотентность создания, пагинацию и фильтры списка.
7. Добавить логи, span, тесты и контракт.

## 9. Критерии приёмки

- Беговая тренировка требует дистанцию; поля зала запрещены.
- Тренировка зала требует упражнения и подходы; дистанция запрещена.
- Сервер считает объём зала.
- Чужие тренировки недоступны.
- `PATCH` заменяет `details` целиком.
- Тренировка с `started_at` в будущем отклоняется.
- Список фильтруется по виду и датам.
- Валидация отклоняет отрицательные и пустые значения.
- Повтор `POST /workouts` с тем же ключом не создаёт дубль.
- Тесты покрывают оба вида, CRUD и права.

## 10. Не входит в MVP

- Другие виды спорта.
- Место проведения тренировки и геолокация.
- GPS-маршрут, карта и темповые графики.
- Импорт с часов и экспорт.
- Планы тренировок и календарь.
- Индивидуальная аналитика и отчёты.
- Результаты соревнований.
- Справочник упражнений.
- Фото и медиа.
- Публичные тренировки и подписки.
