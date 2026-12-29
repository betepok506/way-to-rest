# Этап 2. Парсеры и импорт

## Что должен содержать этап

1. Порт приложения `WorkoutFileParser`:
   `parse(content: bytes, *, kind_override: WorkoutKind | None) -> ParsedWorkoutDTO`.
   Реестр выбирает адаптер по расширению файла.
2. Адаптеры инфраструктуры:
   - `gpx.py` — GPX 1.1: `trkpt`, `ele`, `time`, расширения Garmin
     (`hr`, `cad`, `speed`), `<type>`, `<name>`; дистанция/набор высоты/
     скорость считаются по координатам.
   - `tcx.py` — Training Center Database: `Activity Sport`, `Lap`
     (`TotalTimeSeconds`, `DistanceMeters`, `Calories`, пульс), `Trackpoint`
     (время, позиция, высота, дистанция, пульс, каденс, скорость/мощность).
   - `fit.py` — через `fitdecode`: `record` (время, GPS в semicircles,
     расстояние, высота, пульс, скорость, каденс, мощность), `session` (сводка,
     вид спорта, калории), `lap` при отсутствии session.
   - `common.py` — общая математика: haversine, набор высоты с гистерезисом
     2 м, время в движении (порог 0.3 м/с), скорость, сплиты по км,
     прореживание до 5 000 точек, предупреждения `NO_GPS` /
     `TRACK_DOWNSAMPLED`.
3. Лимиты: расширения `gpx/tcx/fit`; размер ≤ `WORKOUT_IMPORT_MAX_BYTES`
   (20 МБ); исходных точек ≤ от 200 000; сохранённых ≤ 5 000.
4. Use case `ImportWorkoutUseCase`:
   - SHA-256, вид/источник, поиск существующей тренировки;
   - парсинг с ошибками `WORKOUT_IMPORT_UNSUPPORTED_FORMAT` /
     `WORKOUT_IMPORT_INVALID_FILE`;
   - проверка будущей даты, дистанции/длительности, вида;
   - атомарное создание `Workout` + `WorkoutTrack`;
   - возврат `WorkoutImportResultDTO` (`already_imported`, `warnings`).
5. Endpoint `POST /api/v2/workouts/import` (multipart: `file`, `title`, `kind`),
   `201`/`200`, аутентификация, ответ `WorkoutImportResponse`.
6. Middleware лимита тела: для пути импорта действует лимит 20 МБ, для
   остальных — `MAX_BODY_SIZE_BYTES` (1 МБ). Конфиг:
   `workout_import_max_bytes=20_971_520`, `workout_import_max_points=200_000`.
7. Зависимости: `python-multipart`, `fitdecode`, `defusedxml`; mypy-игнор для
   библиотек без типов.
8. Логи без персональных данных и содержимого файла.
9. Тесты:
   - GPX/TCX/FIT импорт, значения сводки, маршрут, сплиты, калории;
   - дубль, невалидные файлы, лимит размера, будущая дата;
   - отсутствие GPS (TCX/FIT принят, GPX отклонён), прореживание;
   - владение, логи без чувствительных данных, атомарность.

## Критерии приёмки этапа

- **2.1.** GPX с 10+ точками и пульсом создаёт тренировку с корректными
  сводными метриками и `route`/`samples`/`splits`; `calories=null`.
- **2.2.** TCX `Sport="Biking"` импортируется как `CYCLING`, калории и пульс
  переносятся; `Sport="Running"` — как `RUNNING`.
- **2.3.** FIT-файл импортируется; вид берётся из `session.sport`; сводка
  согласована с `session`/`record`.
- **2.4.** Повторный тот же файл → `200`, `already_imported=true`, без новой
  записи; уникальный индекс БД подтверждает инвариант.
- **2.5.** Неподдерживаемое расширение и повреждённый/пустой файл → `422`
  с новыми кодами; сверх лимита → `413 PAYLOAD_TOO_LARGE`; запись не создана.
- **2.6.** Файл без GPS по TCX/FIT принимается с `NO_GPS` и пустым маршрутом;
  GPX без точек — `422`.
- **2.7.** >5 000 точек: сохранено ≤5 000, `point_count` — исходное число,
  `TRACK_DOWNSAMPLED` присутствует; сводка и сплиты посчитаны по полному
  набору.
- **2.8.** Будущая дата старта отклоняется; логи не содержат имя файла,
  заголовок, координаты, пульс, калории.
- **2.9.** Ручные `POST /workouts` и `PATCH` FEAT-005 не сломаны; новые виды
  нельзя создать ручным POST.

## Что на выходе

- `app/application/ports.py` — порт парсера.
- `app/application/dtos.py` — `ParsedWorkoutDTO`, `WorkoutImportCommand`,
  `WorkoutImportResultDTO`.
- `app/application/use_cases/workout_import.py`.
- `app/infrastructure/importers/` — `gpx.py`, `tcx.py`, `fit.py`,
  `common.py`, `registry.py`.
- `app/presentation/routers/workouts.py`, `schemas/workouts.py`,
  `app/presentation/api/dependencies.py`,
  `app/presentation/api/body_limit.py`, `app/infrastructure/config.py`.
- Тесты `tests/integration/test_workout_import_api.py`.
- Лог этапа в [CHANGELOG.md](CHANGELOG.md).
