# Этап 3. API чтения, список и изменение

## Что должен содержать этап

1. `GET /api/v2/workouts`:
   - фильтр `source`;
   - новые поля в `WorkoutResponse` без трека;
   - прежняя сортировка/курсор/пагинация; фильтр входит в отпечаток курсора.
2. `GET /api/v2/workouts/{id}`:
   - `WorkoutDetailResponse` с `track` (маршрут, сэмплы, сплиты, `has_gps`,
     `point_count`, `file_name`);
   - `track=null` для ручных тренировок без трека;
   - владение-only, `404 WORKOUT_NOT_FOUND`.
3. `POST /api/v2/workouts` и `PATCH /api/v2/workouts/{id}`:
   - ручные виды остаются `RUNNING`/`GYM`;
   - `title` можно задать/изменить;
   - `PATCH` поддерживает все виды; `kind` и `source` не меняются;
   - `details` кардио-видов — `{heart_rate_avg?, elevation_gain_m?, rpe?}`,
     зала — упражнения.
4. Схемы Pydantic strict/extra=forbid, DTO кардио-деталей, сериализация.
5. OpenAPI: security для новых route; тест `test_openapi_security`.
6. Ошибки/контракт: новые коды в `specs/contracts/error-catalog.md`,
   эндпоинты и поля в `specs/contracts/api-v2.md`; `FEAT-005` получает ссылку
   на расширение.
7. Тесты:
   - список с фильтрами `kind`/`source`/даты, курсор, `limit`;
   - детальный ответ с треком и без;
   - `PATCH` новых видов и запрет менять `kind`/`source`;
   - рейтинг учитывает импортированные тренировки (AC-20).

## Критерии приёмки этапа

- **3.1.** Список возвращает новые поля; трек отсутствует; фильтр `source`
  работает отдельно и вместе с `kind`/датами; смена фильтра с курсором даёт
  `400 INVALID_CURSOR`.
- **3.2.** Деталь возвращает `track` с маршрутом/сэмплами/сплитами; ручная
  тренировка — `track: null`.
- **3.3.** `PATCH` меняет `title`/`notes`/`calories`/`started_at`/
  `duration_minutes`/`distance_km`/кардио-`details`; `kind`/`source` меняются
  только ошибкой; `GYM`-правила сохранены.
- **3.4.** Импортированная тренировка увеличивает рейтинг пользователя на
  `duration_minutes` и не ломает существующие рейтинги.
- **3.5.** Документы/OpenAPI согласованы; security объявлен.
- **3.6.** Все backend-тесты, `ruff`, `mypy` проходят.

## Что на выходе

- Обновлённые `routers/workouts.py`, `schemas/workouts.py`,
  `use_cases/workouts.py`, `dtos.py`, `ports.py`, репозиторий, DI.
- `tests/integration/test_workouts_api.py` (расширение),
  `tests/integration/test_workout_import_api.py`,
  `tests/integration/test_openapi_security.py`.
- `specs/contracts/api-v2.md`, `specs/contracts/error-catalog.md`,
  `specs/features/005-workouts.md`, `specs/architecture/ADR-002-data-model.md`.
- Лог этапа в [CHANGELOG.md](CHANGELOG.md).
