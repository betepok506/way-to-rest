# Этап 1. Модель данных и миграция

## Что должен содержать этап

1. Расширить `WorkoutKind`: `RUNNING`, `GYM`, `CYCLING`, `SWIMMING`, `WALKING`,
   `HIKING`, `OTHER`.
2. Добавить `WorkoutSource`: `MANUAL`, `GPX`, `TCX`, `FIT`.
3. Расширить сущность `Workout` полями `title`, `source`, `external_id`,
   `imported_at`, `moving_time_seconds`, `average_heart_rate`, `max_heart_rate`,
   `elevation_gain_m`, `average_speed_kmh`, `max_speed_kmh`.
4. Добавить сущности `WorkoutSplit` и `WorkoutTrack` (маршрут, сэмплы, сплиты,
   `has_gps`, `point_count`, `file_name`).
5. Добавить порты и DTO: `WorkoutDetailDTO`, `WorkoutTrackDTO`,
   `WorkoutImportCommand`, `WorkoutImportResultDTO`; расширить `WorkoutDTO` и
   `WorkoutFilters` (`source`). Репозиторий: `add` с треком, `get_track`,
   `get_by_external_id`.
6. ORM: колонки/CHECK/индексы `workouts`, таблица `workout_tracks`.
7. Alembic-миграция: upgrade/downgrade, бэкфилл `source='MANUAL'` для
   существующих строк, замена CHECK-ограничений.
8. Тесты: существующие интеграционные тесты тренировок проходят; новые
   проверки БД для расширенных ограничений и каскада.

Миграция (ревизия `b1c2d3e4f5a6`, зависимость от `a8b9c0d1e2f3`):

- `workouts`: добавить колонки, заменить `ck_workouts_kind`,
  `ck_workouts_running_distance`, `ck_workouts_gym_volume`,
  `ck_workouts_running_no_volume`, `ck_workouts_gym_no_distance` на
  `ck_workouts_kind`, `ck_workouts_gym_fields`, `ck_workouts_cardio_fields`;
  добавить CHECK источника/внешнего ID/импорта/метрик; частичный UNIQUE-индекс.
- `workout_tracks`: создание таблицы с PK/FK CASCADE и CHECK; удаление при
  downgrade в обратном порядке.

## Критерии приёмки этапа

- **1.1.** `alembic upgrade head` на чистой БД создаёт колонки/таблицу/индексы;
  `alembic check` не находит расхождений с ORM; `downgrade -1` и повторный
  `upgrade head` проходят.
- **1.2.** Старые строки `workouts` получают `source='MANUAL'`, `external_id`
  и `imported_at` остаются `NULL`.
- **1.3.** Через SQL невозможно вставить: неизвестный вид, не-`GYM` без
  дистанции или с объёмом, `GYM` с дистанцией или без объёма, импорт без
  `external_id`/`imported_at`, дубль `(user_id, source, external_id)`,
  тренировку с пустым `title`, пульс вне 30–250, отрицательные метрики.
- **1.4.** Трек без существующей тренировки отклоняется FK; удаление
  тренировки удаляет трек.
- **1.5.** Ручные `RUNNING`/`GYM` API-тесты FEAT-005 проходят без изменения
  смысла (добавленные поля имеют значения по умолчанию/`null`).
- **1.6.** `ruff`/`mypy` проходят.

## Что на выходе

- `app/domain/entities.py` — новые enum/сущности.
- `app/application/dtos.py`, `app/application/ports.py`,
  `app/application/pagination.py` — DTO/порты/фильтр источника.
- `app/infrastructure/persistence/models.py`,
  `app/infrastructure/persistence/repositories/workout_repository.py`.
- `migrations/versions/b1c2d3e4f5a6_workouts_import_and_tracks.py`.
- Обновлённые существующие use cases/схемы для новых полей.
- Лог этапа в [CHANGELOG.md](CHANGELOG.md).
