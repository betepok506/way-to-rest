# FEAT-014: Тренировки — импорт файлов, маршрут и детальная статистика

## Метаданные

- **Код:** FEAT-014
- **Статус:** Implemented
- **Дата:** 2026-12-28
- **Дата проверки доказательств:** 2026-12-29
- **Область:** backend, frontend
- **Связанные документы:** [FEAT-005](005-workouts.md),
  [FEAT-007](007-web-field-handlers.md),
  [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [ADR-002](../architecture/ADR-002-data-model.md),
  [RFC-006](../rfc/006-database.md), [RFC-007](../rfc/007-http-client.md),
  [RFC-011](../rfc/011-testing.md), [RFC-012](../rfc/012-typing.md),
  [RFC-014](../rfc/014-pagination.md).
- **Реализация:** `app/application/use_cases/workout_import.py`,
  `app/infrastructure/importers/`,
  `app/infrastructure/persistence/repositories/workout_repository.py`,
  `app/application/use_cases/workouts.py`,
  `app/presentation/routers/workouts.py`,
  миграция `migrations/versions/b1c2d3e4f5a6_workouts_import_and_tracks.py`,
  `frontend/src/features/workouts/`, `frontend/src/app/theme-workouts.css`.
- **План:** [005-workouts-import/00-overview.md](../tasks/005-workouts-import/00-overview.md).
- **Референс функционала:** OpenAthlete
  (https://github.com/openathleteorg/openathlete): импорт активностей из
  FIT/GPX/TCX, маршрут, сплиты, сводные метрики.
- **Тесты:** `tests/integration/test_workout_import_api.py`,
  `tests/integration/test_workouts_api.py`,
  `frontend/src/features/workouts/*.test.*`.

## 1. Цель

1. Пользователь ДОЛЖЕН загружать тренировку файлом GPX, TCX или FIT (экспорт
   из Garmin, Strava, COROS, Suunto, Polar и других источников).
2. Пользователь ДОЛЖЕН видеть список своих тренировок с фильтрами и
   пагинацией, а по клику — подробную статистику: маршрут, время, дистанцию,
   темп/скорость, пульс, набор высоты, калории, сплиты и графики.
3. Повторная загрузка того же файла НЕ ДОЛЖНА создавать дубль.
4. Существующие ручные тренировки `RUNNING`/`GYM` и их API ДОЛЖНЫ продолжать
   работать без изменений смысла.

## 2. Область

| Входит | Не входит |
|---|---|
| Виды: `RUNNING`, `GYM`, `CYCLING`, `SWIMMING`, `WALKING`, `HIKING`, `OTHER` | Прямые OAuth-коннекторы Strava/Garmin/COROS/Suunto/Polar |
| Импорт файлов GPX/TCX/FIT до 20 МБ | ZIP-архивы, облачные ссылки, импорт планов тренировок |
| Дублирование по SHA-256 и уникальному индексу | Фоновая обработка/очереди импорта |
| Маршрут, сэмплы, сплиты, сводные метрики | Погода, тренировочная нагрузка (CTL/ATL/TSB), записи (рекорды) |
| Список, детальная страница, форма импорта | AI-разбор, комментарии тренера, планы и календарь |
| Ручные `RUNNING`/`GYM` без регрессий | Публичные тренировки, подписки, сравнение тренировок |

Прямые OAuth-коннекторы требуют клиентских ключей провайдеров, вебхуков и
хранения токенов; это отдельный этап. Импорт файлов покрывает все перечисленные
сервисы через их штатный экспорт и даёт рабочий функционал без внешних
зависимостей.

## 3. Данные и инварианты

### 3.1 `workouts` (расширение)

Новые колонки:

| Колонка | Тип | NULL | Правило |
|---|---|---|---|
| `title` | `VARCHAR(150)` | да | Название, 1–150 символов после санитизации. |
| `source` | `VARCHAR(16)` | нет | `MANUAL`, `GPX`, `TCX`, `FIT`; default `MANUAL`. |
| `external_id` | `VARCHAR(64)` | да | SHA-256 файла для импортов; `NULL` у ручных. |
| `imported_at` | `TIMESTAMPTZ` | да | UTC-время импорта. |
| `moving_time_seconds` | `INTEGER` | да | Время в движении, ≥0. |
| `average_heart_rate` | `INTEGER` | да | 30–250. |
| `max_heart_rate` | `INTEGER` | да | 30–250. |
| `elevation_gain_m` | `DOUBLE` | да | Набор высоты, ≥0. |
| `average_speed_kmh` | `DOUBLE` | да | ≥0. |
| `max_speed_kmh` | `DOUBLE` | да | ≥0. |

Изменения CHECK:

- `kind IN ('RUNNING', 'GYM', 'CYCLING', 'SWIMMING', 'WALKING', 'HIKING', 'OTHER')`.
- `GYM`: `total_volume_kg IS NOT NULL AND total_volume_kg >= 0`, `distance_km IS NULL`.
- Любой не-`GYM`: `distance_km IS NOT NULL AND distance_km > 0`, `total_volume_kg IS NULL`.
- `calories IS NULL OR calories >= 0`, `duration_minutes > 0`.
- `source IN ('MANUAL', 'GPX', 'TCX', 'FIT')`.
- `source <> 'MANUAL' OR external_id IS NULL`; `source = 'MANUAL' OR external_id IS NOT NULL`.
- `source = 'MANUAL' OR imported_at IS NOT NULL`.
- `title IS NULL OR length(btrim(title)) > 0`.
- Диапазоны пульса 30–250, остальные метрики ≥0.

Индексы:

- существующие `(user_id, started_at)`, `(user_id, kind)`;
- частичный уникальный `uq_workouts_user_source_external` по
  `(user_id, source, external_id) WHERE external_id IS NOT NULL`.

### 3.2 `workout_tracks`

| Колонка | Тип | NULL | Правило |
|---|---|---|---|
| `workout_id` | `UUID` | нет | PK, FK → `workouts.id` `ON DELETE CASCADE`. |
| `route` | `JSONB` | нет | Список `[[lat, lon], ...]`, может быть пустым. |
| `samples` | `JSONB` | нет | Объект массивов: `time_s`, `distance_m`, `elevation_m`, `heart_rate`, `speed_mps`, `cadence`, `power_w`; каналы опциональны. |
| `splits` | `JSONB` | нет | Список сплитов по км. |
| `has_gps` | `BOOLEAN` | нет | Есть ли координаты. |
| `point_count` | `INTEGER` | нет | Число исходных точек, >0. |
| `file_name` | `VARCHAR(255)` | да | Имя загруженного файла. |
| `created_at` | `TIMESTAMPTZ` | нет | UTC. |

CHECK: `point_count > 0`; `jsonb_typeof(route) = 'array'`;
`jsonb_typeof(samples) = 'object'`; `jsonb_typeof(splits) = 'array'`.

### 3.3 Сплит

`{index, distance_km, duration_seconds, pace_seconds_per_km, average_heart_rate}`.
`index` с 1; `average_heart_rate` может быть `null`.

### 3.4 Инварианты

- **INV-F-01.** Тренировка и её трек видны/изменяемы только владельцу; чужая
  или отсутствующая — `404 WORKOUT_NOT_FOUND`.
- **INV-F-02.** Импорт атомарен: при ошибке разбора/валидации не создаются ни
  `workouts`, ни `workout_tracks`.
- **INV-F-03.** Уникальность `(user_id, source, external_id)` гарантируется БД;
  повторная загрузка того же файла возвращает существующую тренировку с
  `already_imported=true` и не создаёт запись.
- **INV-F-04.** Принимаются только расширения `gpx`, `tcx`, `fit` (регистр не
  важен), размер файла 1…`WORKOUT_IMPORT_MAX_BYTES` (по умолчанию 20 МБ), число
  исходных точек не более 200 000.
- **INV-F-05.** Импорт не выдумывает данные: отсутствующие калории/пульс/метрики
  остаются `null`; `details` импортированной тренировки — `{}`.
- **INV-F-06.** Сводка считается по исходным точкам: дистанция, время в
  движении, набор высоты (гистерезис 2 м), средний/максимальный пульс, средняя и
  максимальная скорость, сплиты. Хранимые маршрут/сэмплы равномерно
  прореживаются до 5 000 точек; суммарные метрики и сплиты от этого не меняются.
- **INV-F-07.** `started_at` импортированной тренировки не может быть в будущем.
- **INV-F-08.** Импорт пишет `entering/completed`, span и неперсональные
  счётчики; имя файла, заголовок, координаты, сэмплы, пульс и калории в логи не
  попадают.
- **INV-F-09.** Ручные `RUNNING`/`GYM` сохраняют прежние правила FEAT-005;
  новые виды нельзя создать через `POST /api/v2/workouts`, но можно изменить
  `PATCH` (название, время, длительность, дистанцию, заметки, калории,
  кардио-детали) с теми же ограничениями.
- **INV-F-10.** Список возвращает страницу (`items`, `next_cursor`, `has_more`),
  только свои тренировки, фильтры `kind`, `source`, `started_from`, `started_to`
  и курсор, привязанный к фильтрам; тяжёлый трек в список не входит.
- **INV-F-11.** Один `workout_tracks` на тренировку; удаление тренировки
  каскадно удаляет трек.
- **INV-F-12.** `workout_id` трека — PK; повторная вставка трека невозможна.
- **INV-F-13.** Импортированные тренировки учитываются в рейтинге по сумме
  `duration_minutes` наравне с ручными (существующее правило FEAT-005/FEAT-006).
- **INV-F-14.** Форма импорта соблюдает FEAT-007: файл проверяется по типу и
  размеру, ошибки понятны пользователю, служебные коды и trace_id не
  показываются, имя файла не логируется.
- **INV-F-15.** `point_count` хранит число исходных точек, а не сохранённых.
- **INV-F-16.** `GET /api/v2/workouts/summary` возвращает только тренировки
  владельца: `totals` и `kinds` — за всё время, `monthly` — ровно 6 последних
  календарных месяцев UTC, включая текущий, по возрастанию и с нулями для
  пустых месяцев; `distance_km` округляется до 2 знаков, отсутствующие
  калории дают 0.
- **INV-F-17.** Дашборд `/workouts` использует сводку и список независимо:
  ошибка одного запроса не скрывает другой; пустая история показывает пустое
  состояние; тёмная тема `.theme-workouts` действует только на этом маршруте.
- **Сквозные:** `INV-G01`–`INV-G20`, в частности `INV-G16` (пагинация),
  `INV-G17` (UTC), `INV-G18`–`INV-G20` (ошибки/логи), `RFC-014`.

## 4. Бизнес-правила

- **BR-01.** Пользователь загружает только свои файлы; импорт идёт от его имени.
- **BR-02.** Вид определяется пользователем, если передан; иначе из формата
  (`TCX Sport`, `FIT sport`, GPX `<type>`), иначе `RUNNING`. `GYM` для импорта
  запрещён.
- **BR-03.** `duration_minutes` — длительность с округлением вверх до минут,
  минимум 1; точное время — в `moving_time_seconds`.
- **BR-04.** Дистанция обязательна для всех не-`GYM` видов, включая импорт.
  Файл без дистанции отклоняется.
- **BR-05.** TCX/FIT без GPS принимаются: маршрут пуст, `has_gps=false`,
  предупреждение `NO_GPS`. GPX без GPS-точек отклоняется.
- **BR-06.** Калории берутся из TCX `<Calories>`/FIT `total_calories`; для GPX
  остаются `null`.
- **BR-07.** Повторная загрузка того же содержимого возвращает существующую
  тренировку, даже если форма передала другой `title`/`kind`.
- **BR-08.** Название по умолчанию: `title` формы → `<name>` GPX → имя файла без
  расширения → `Тренировка`.
- **BR-09.** Импорт не требует `Idempotency-Key`; идемпотентность обеспечена
  хешем файла.
- **BR-10.** Ответ импорта: `201` при создании, `200` при повторе.
- **BR-11.** Пользователь видит уведомления `NO_GPS` и `TRACK_DOWNSAMPLED` в
  интерфейсе после импорта.
- **BR-12.** Неподдерживаемый формат/повреждённый файл — `422`
  `WORKOUT_IMPORT_UNSUPPORTED_FORMAT`/`WORKOUT_IMPORT_INVALID_FILE`; слишком
  большой файл — `413 PAYLOAD_TOO_LARGE`.
- **BR-13.** Сводка `/workouts/summary` считается без фильтров страницы:
  `totals`/`kinds` — за всё время, `monthly` — за последние 6 календарных
  месяцев. Фильтры по виду/источнику применяются только к таблице списка.

## 5. API и поведение

### 5.1 Импорт

`POST /api/v2/workouts/import`, `multipart/form-data`, Bearer/Token auth.

| Поле | Обязательно | Правила |
|---|---|---|
| `file` | да | `.gpx`/`.tcx`/`.fit`, до 20 МБ. |
| `title` | нет | 1–150 символов. |
| `kind` | нет | `RUNNING`/`CYCLING`/`SWIMMING`/`WALKING`/`HIKING`/`OTHER`. |

Ответ `WorkoutImportResponse`:
`{workout: WorkoutDetailResponse, already_imported: bool, warnings: string[]}`.

Ошибки: `401`, `403`, `422` (в т.ч. новые коды), `413`, `429`, `500`.

### 5.2 Список

`GET /api/v2/workouts` — существующие параметры + `source`. Ответ
`WorkoutPageResponse` с расширенными полями `WorkoutResponse` (см. §5.4).

### 5.3 Детальная страница

`GET /api/v2/workouts/{id}` возвращает `WorkoutDetailResponse`:
`WorkoutResponse` + `track: WorkoutTrackResponse | null`.

`PATCH /api/v2/workouts/{id}` поддерживает все виды; `DELETE` без изменений.

### 5.4 Поля ответа

`WorkoutResponse`: существующие поля + `title`, `source`, `imported_at`,
`moving_time_seconds`, `average_heart_rate`, `max_heart_rate`,
`elevation_gain_m`, `average_speed_kmh`, `max_speed_kmh`.

`WorkoutTrackResponse`: `route`, `samples`, `splits`, `has_gps`, `point_count`,
`file_name`.

`WorkoutImportResponse`, новый формат `details` для кардио-видов — см.
[api-v2.md](../contracts/api-v2.md).

### 5.5 Веб-интерфейс

- `/workouts` (auth): дашборд по референсу — карточки «Тренировок / Дистанция /
  Калории / Время» со спарклайнами, кольцевая диаграмма по видам, график по
  месяцам, длительность по видам и таблица последних тренировок с фильтрами
  по виду и источнику, «Показать ещё», пустое состояние, ошибки и ссылка на
  импорт. Тёмная тема `.theme-workouts`: фон `#131719`, карточки `#1a1f22`,
  янтарный акцент.
- `/workouts/import` (auth): файл, название, вид; состояния загрузки/ошибок;
  после успеха — переход на детальную страницу с уведомлением.
- `/workouts/{id}` (auth): заголовок, метрики, карта маршрута (Leaflet),
  графики высоты/пульса, сплиты, упражнения зала для ручных тренировок,
  заметки, уведомления о предупреждениях импорта.
- Навигация в шапке: «Тренировки» для авторизованного пользователя.
- Логи UI: события без имени файла, заголовка, координат и метрик.

### 5.6 Сводка для дашборда

`GET /api/v2/workouts/summary` (auth) возвращает `WorkoutSummaryResponse`:

- `totals` — `{workouts_count, duration_minutes, distance_km, calories}` за всё
  время;
- `monthly` — 6 элементов `{month: "YYYY-MM", workouts_count,
  duration_minutes, distance_km, calories}` за последние календарные месяцы UTC
  (включая текущий), пустые месяцы — с нулями;
- `kinds` — `{kind, workouts_count, duration_minutes, distance_km, calories}` по
  видам, отсортированные по числу тренировок, затем по длительности.

Фильтры к сводке не применяются. `distance_km` округляется до 2 знаков.

## 6. Критерии приёмки

- **AC-01.** Импорт GPX создаёт тренировку: `source=GPX`, вид из `<type>`
  (`RUNNING`), корректные `started_at`, `duration_minutes`,
  `moving_time_seconds`, `distance_km`, `elevation_gain_m`,
  `average_heart_rate`, `max_heart_rate`, сплиты, маршрут; `calories=null`.
- **AC-02.** Импорт TCX с `Sport="Biking"` создаёт `CYCLING`, переносит
  калории, средний/максимальный пульс, дистанцию и сплиты.
- **AC-03.** Импорт FIT создаёт тренировку с видом и сводкой из FIT
  (`session`/`record`).
- **AC-04.** Повторная загрузка того же файла возвращает `200`,
  `already_imported=true`, тот же `id`; список содержит одну запись.
- **AC-05.** Файл с неподдерживаемым расширением/повреждённый/пустой даёт
  `422` с `error_code` из §BR-12; запись не создаётся; файл сверх лимита —
  `413 PAYLOAD_TOO_LARGE`.
- **AC-06.** Чужая тренировка и её трек недоступны (`404 WORKOUT_NOT_FOUND`);
  список содержит только свои тренировки.
- **AC-07.** Список фильтруется по `kind`, `source`, датам и комбинируется с
  курсором; смена фильтра с курсором — `400 INVALID_CURSOR`; `limit` 1…100.
- **AC-08.** `GET /workouts/{id}` возвращает трек (маршрут, сэмплы, сплиты) и
  все метрики; ручные `RUNNING`/`GYM` читаются и пишутся как раньше.
- **AC-09.** `PATCH` ручных `RUNNING`/`GYM` сохраняет правила FEAT-005;
  `PATCH` импортированной кардио-тренировки меняет разрешённые поля, но не
  `kind`/`source` и не создаёт невалидные значения.
- **AC-10.** БД отклоняет невалидные строки: неизвестный вид, не-`GYM` без
  дистанции, `GYM` с дистанцией/без объёма, дубль `(user_id, source,
  external_id)`, трек без тренировки; удаление тренировки удаляет трек.
- **AC-11.** GPX без GPS-точек отклоняется `WORKOUT_IMPORT_INVALID_FILE`;
  TCX/FIT без GPS принимается с `has_gps=false`, пустым маршрутом и
  предупреждением `NO_GPS`.
- **AC-12.** Файл более чем с 5 000 точками сохраняет ≤5 000 маршрутных
  точек/сэмплов, `point_count` равен числу исходных точек, в ответе есть
  `TRACK_DOWNSAMPLED`.
- **AC-13.** Логи импорта не содержат имени файла, заголовка, координат,
  сэмплов, пульса и калорий; use case пишет `entering/completed` и span.
- **AC-14.** Импорт с `started_at` в будущем отклоняется; сбой разбора не
  оставляет частичных записей.
- **AC-15.** OpenAPI/контракт/каталог ошибок/README/ADR обновлены; импорт и
  детальный просмотр требуют аутентификации.
- **AC-16.** Веб-список: состояния загрузки/пусто/ошибка, таблица с видом,
  датой, дистанцией/объёмом, длительностью, калориями и источником, фильтры,
  пагинация.
- **AC-17.** Веб-форма импорта: обязательный файл, проверка расширения и
  размера 20 МБ, `maxLength` названия, понятные ошибки без служебных данных,
  блокировка на время запроса, переход на детальную страницу.
- **AC-18.** Веб-деталь: статистика, карта маршрута, графики, сплиты, пустое
  состояние без GPS, упражнения зала для ручных тренировок, заметки.
- **AC-19.** `npm run typecheck`, `npm run lint`, `npm test`, `npm run build`
  проходят; новые компоненты/форматирование покрыты тестами.
- **AC-20.** Импортированная тренировка учитывается в `duration_minutes`
  рейтинга (регрессионный тест).
- **AC-21.** Миграция применяется, проходит `alembic check`, откатывается на
  один шаг и снова применяется; тесты backend/линтеры/типизация проходят.
- **AC-22.** Браузерные e2e подтверждают список с фильтрами, импорт GPX с
  переходом на деталь (реальный Leaflet-маршрут, графики, сплиты) и
  перенаправление гостя на вход; существующие e2e не сломаны.
- **AC-23.** `GET /api/v2/workouts/summary` требует аутентификации; отдаёт
  только свои тренировки, `totals` и `kinds` за всё время, `monthly` — шесть
  последних месяцев UTC с нулями для пустых месяцев, виды отсортированы по
  количеству; пустая история даёт нули и пустой `kinds`.
- **AC-24.** `/workouts` показывает дашборд с карточками, кольцевой диаграммой,
  графиком по месяцам, длительностью по видам и таблицей последних
  тренировок; при пустой истории — пустое состояние; ошибка сводки не скрывает
  таблицу; страница использует тёмную тему и адаптивна на 390 px.

## 7. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-05, INV-F-06 | `tests/integration/test_workout_import_api.py::test_import_gpx_creates_workout_with_track` | тест | подтверждено |
| AC-02 | INV-F-05, INV-F-06 | `tests/integration/test_workout_import_api.py::test_import_tcx_cycling_and_kind_override` | тест | подтверждено |
| AC-03 | INV-F-06 | `tests/integration/test_workout_import_api.py::test_import_fit` | тест | подтверждено |
| AC-04 | INV-F-03 | `tests/integration/test_workout_import_api.py::test_import_duplicate_returns_existing` | тест | подтверждено |
| AC-05 | INV-F-04 | `tests/integration/test_workout_import_api.py::test_import_rejects_bad_files`, `::test_import_rejects_oversize_file` | тест | подтверждено |
| AC-06 | INV-F-01 | `tests/integration/test_workout_import_api.py::test_imported_workout_ownership` | тест | подтверждено |
| AC-07 | INV-F-10 | `tests/integration/test_workout_import_api.py::test_list_filters_and_cursor` | тест | подтверждено |
| AC-08 | INV-F-01, INV-F-09 | `tests/integration/test_workout_import_api.py::test_detail_returns_track_and_manual_workout_has_none` | тест | подтверждено |
| AC-09 | INV-F-09 | `tests/integration/test_workouts_api.py` + `tests/integration/test_workout_import_api.py::test_patch_imported_workout` | тест | подтверждено |
| AC-10 | INV-F-11, INV-F-12, INV-F-15 | `tests/integration/test_workout_import_api.py::test_import_db_constraints`; миграция | тест | подтверждено |
| AC-11 | INV-F-04, INV-F-05 | `tests/integration/test_workout_import_api.py::test_import_without_gps` | тест | подтверждено |
| AC-12 | INV-F-06, INV-F-15 | `tests/integration/test_workout_import_api.py::test_import_downsample` | тест | подтверждено |
| AC-13 | INV-F-08 | `tests/integration/test_workout_import_api.py::test_import_logs_without_sensitive_fields` | тест | подтверждено |
| AC-14 | INV-F-02, INV-F-07 | `tests/integration/test_workout_import_api.py::test_import_rejects_future_started_at` | тест | подтверждено |
| AC-15 | — | `specs/contracts/api-v2.md`, `specs/contracts/error-catalog.md`; `tests/integration/test_openapi_security.py` | тест + документ | подтверждено |
| AC-16 | INV-F-10 | `frontend/src/features/workouts/WorkoutsPage.test.tsx` | тест | подтверждено |
| AC-17 | INV-F-14 | `frontend/src/features/workouts/ImportWorkoutPage.test.tsx`, `importWorkoutForm.test.ts` | тест | подтверждено |
| AC-18 | INV-F-05 | `frontend/src/features/workouts/WorkoutDetailPage.test.tsx` | тест | подтверждено |
| AC-19 | INV-F-14 | `npm run typecheck`, `npm run lint`, `npm test`, `npm run build` | линтер | подтверждено |
| AC-20 | INV-F-13 | `tests/integration/test_workout_import_api.py::test_imported_workout_counts_in_rating` | тест | подтверждено |
| AC-21 | INV-F-11, INV-F-12 | `tests/integration/test_migrations.py`; `alembic check` | миграция | подтверждено |
| AC-22 | INV-F-05, INV-F-10, INV-F-14 | `frontend/e2e/workouts.spec.ts`; `npx playwright test` → `22 passed` | тест | подтверждено |
| AC-23 | INV-F-16 | `tests/integration/test_workouts_api.py::test_workout_summary_requires_auth_and_starts_empty`, `::test_workout_summary_aggregates_only_own_workouts` | тест | подтверждено |
| AC-24 | INV-F-17 | `frontend/src/features/workouts/WorkoutsPage.test.tsx`, `workoutStats.test.ts`; `frontend/e2e/workouts.spec.ts`; визуальная проверка 1280/390 px | тест + e2e + ручная | подтверждено |

## 8. Проверки

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/python -m pytest
.venv/bin/python scripts/check_specs.py
```

```bash
cd frontend
npm run typecheck
npm run lint
npm test
npm run build
```

## 9. Не входит

- OAuth-коннекторы и вебхуки провайдеров.
- Планы тренировок, календарь, рекорды, восстановление, ИИ, тренерские
  функции.
- Экспорт тренировок и планов.
- Погода и нормализация темпа по склону.
- Редактирование маршрута/сэмплов после импорта.
- Мультиспортивные TCX/FIT с несколькими активностями/сессиями: берётся
  первая (отдельные сегменты мультиспорта не объединяются).

## 10. Открытые вопросы

- Решение о прямых коннекторах провайдеров: отдельная фича после получения
  ключей приложений. Текущий пользовательский путь — экспорт файла из
  стороннего сервиса и импорт здесь.
