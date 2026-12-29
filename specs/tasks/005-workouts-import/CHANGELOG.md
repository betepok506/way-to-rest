# Журнал изменений FEAT-014

Формат записи:

```text
## YYYY-MM-DD — этап N — короткое имя
- План: ссылка на файл этапа
- Что: ...
- Как: ...
- Зачем: ...
- Отклонения: ...
- Проверка: команда → результат (лог)
```

Записи добавляются после завершения каждого этапа. Отклонения от плана
обязательно фиксируются с причиной.

---

## 2026-12-28 — этап 1 — модель данных и миграция
- **План:** [01-data-model.md](01-data-model.md)
- **Что:** `WorkoutKind` расширен видами `CYCLING/SWIMMING/WALKING/HIKING/OTHER`,
  добавлен `WorkoutSource`; в `Workout`/`WorkoutDTO` добавлены `title`, источник,
  внешний ID, время импорта и метрики; добавлены `WorkoutSplit`/`WorkoutTrack`;
  ORM и миграция `b1c2d3e4f5a6` добавляют колонки, CHECK/UNIQUE-индекс и
  `workout_tracks`; репозиторий поддерживает трек, поиск по источнику и фильтр
  `source`; существующие use cases/схемы/роутер адаптированы.
- **Как:** расширяли существующую `workouts`, чтобы сохранить владение, рейтинг,
  пагинацию и ручные тренировки; тяжёлый трек вынесен в 1:1 таблицу с CASCADE.
- **Зачем:** нужна база для импорта файлов, маршрута, сплитов и детальной
  статистики без дублирования доменной сущности.
- **Отклонения:** от плана нет; из логов репозитория убраны новые ключи
  `source`/`has_track`, чтобы не нарушать существующий контракт
  `FEAT-005` (логи без лишних полей).
- **Проверка:** `.venv/bin/ruff check app migrations` → 0 ошибок;
  `.venv/bin/mypy` → `Success: no issues found in 97 source files`;
  `.venv/bin/python -m pytest tests/integration/test_workouts_api.py -q --no-cov`
  → `14 passed`.

## 2026-12-28 — этап 2 — парсеры и импорт
- **План:** [02-import-pipeline.md](02-import-pipeline.md)
- **Что:** добавлены адаптеры GPX/TCX/FIT (`defusedxml`, `fitdecode`),
  общая математика трека (haversine, набор высоты с гистерезисом 2 м,
  время в движении, сплиты по км, прореживание до 5 000 точек, лимит 200 000
  исходных), порт `WorkoutFileParser`, `ImportWorkoutUseCase` с SHA-256-
  дедупликацией, endpoint `POST /api/v2/workouts/import`, лимит multipart
  `WORKOUT_IMPORT_MAX_BYTES` (20 МБ) для этого пути, новые коды ошибок,
  зависимости `python-multipart`, `fitdecode`, `defusedxml`.
- **Как:** парсеры нормализуют точки в `RawSample`, общий builder считает
  сводку/сплиты/каналы; импорт атомарно создаёт `Workout` + `WorkoutTrack` в
  UoW; вид берётся из формы, затем из файла, иначе `OTHER`/`RUNNING` по
  правилам формата. В FIT координаты переводятся из semicircles.
- **Зачем:** получить единый воспроизводимый путь импорта из экспорта
  Garmin/Strava/COROS/Suunto/Polar без OAuth и внешних вызовов.
- **Отклонения:** лимит точек задан константами парсеров, а не отдельным
  полем конфигурации (план допускал `workout_import_max_points`); вынесено
  в открытые вопросы — менять лимит без релиза не требуется. GPX без
  валидных координат отклоняется, как требует BR-05; TCX/FIT без GPS
  принимаются с `NO_GPS`.
- **Проверка:** `.venv/bin/python -m pytest
  tests/integration/test_workout_import_api.py -q --no-cov` → `16 passed`;
  `.venv/bin/python -m pytest tests/integration/test_migrations.py
  tests/integration/test_workouts_api.py -q --no-cov` → `15 passed`;
  ручной smoke parse: `run.gpx` → `RUNNING`, 1.502 км, 2 сплита;
  `ride.tcx` → `CYCLING`, 120 ккал; `activity.fit` → `CYCLING`, 88.797 км,
  2045 ккал, 89 сплитов.

## 2026-12-28 — этап 3 — API чтения, список и изменение
- **План:** [03-read-api.md](03-read-api.md)
- **Что:** `GET /workouts` получил фильтр `source` и новые поля;
  `GET /workouts/{id}` возвращает `WorkoutDetailResponse` с треком;
  `PATCH` поддерживает кардио-виды и `title`, при этом `kind`/`source`
  неизменяемы; `PATCH`/`DELETE`/владение проверены; OpenAPI-тест расширен;
  обновлены `api-v2.md`, `error-catalog.md`, `FEAT-005`, `ADR-002`,
  `.env.example`; добавлен регрессионный тест рейтинга.
- **Как:** схемы Pydantic strict/extra=forbid, discriminated union по `kind`;
  DTO детали содержит опциональный трек; список не читает JSONB трека.
- **Зачем:** дать веб-интерфейсу и внешним клиентам полный контракт без
  поломки ручных тренировок и пагинации.
- **Отклонения:** нет.
- **Проверка:** `.venv/bin/python -m pytest
  tests/integration/test_workout_import_api.py
  tests/integration/test_workouts_api.py
  tests/integration/test_openapi_security.py -q --no-cov` → все прошли;
  `tests/integration/test_migrations.py` → прошёл (upgrade/check/downgrade).

## 2026-12-28 — этап 4 — веб-интерфейс
- **План:** [04-web-ui.md](04-web-ui.md)
- **Что:** добавлены маршруты `/workouts`, `/workouts/import`,
  `/workouts/{id}` и пункт навигации «Тренировки»; страницы списка
  (фильтры, курсор, ошибки/пусто), импорта (multipart, проверка файла,
  блокировка, переход на деталь) и детали (метрики, Leaflet-маршрут,
  SVG-графики высоты/пульса, сплиты, упражнения зала, заметки); общий
  API-клиент научился отправлять `FormData`; добавлены типы, форматирование,
  серии для графиков, ошибки импорта и тесты.
- **Как:** фича изолирована в `features/workouts`; список не грузит трек;
  деталь использует локальный Leaflet через существующий `getLeaflet()`;
  графики — лёгкий SVG без новых зависимостей; формы соблюдают FEAT-007.
- **Зачем:** дать пользователю полный цикл «загрузил файл → увидел список →
  открыл маршрут и статистику» в существующей дизайн-системе.
- **Отклонения:** ручного создания новых видов через UI нет (только импорт и
  ручные `RUNNING`/`GYM` через существующий API) — соответствует FEAT-014 §2.
  Не добавлены отдельные графики скорости/мощности: в спецификации закреплены
  высота и пульс, скорость доступна в метриках.
- **Проверка:** `npm run typecheck` → без ошибок; `npm run lint` → 0 ошибок
  (2 предупреждения react(set-state-in-effect) в загрузке/Leaflet);
  `npm test` → `251 passed` (35 файлов); `npm run build` → успешно,
  чанки `WorkoutsPage`, `ImportWorkoutPage`, `WorkoutDetailPage` собраны.

## 2026-12-28 — этап 5 — проверка, документация, журнал
- **План:** [05-verification.md](05-verification.md)
- **Что:** обновлены `api-v2.md`, `error-catalog.md`, `FEAT-005`,
  `FEAT-014` (доказательства и статус `Implemented`), `ADR-002`,
  `.env.example`, `requirements.txt`, root/frontend README; доказательная
  таблица FEAT-014 заполнена реальными тестами; парсинг вынесен в
  `asyncio.to_thread`, чтобы не блокировать event loop (INV-G04).
- **Как:** прогон полного набора и точечных проверок после последних правок;
  ссылки и форматирование проверены `ruff format --check`,
  `scripts/check_specs.py`.
- **Зачем:** закрыть AC доказательствами и оставить воспроизводимый след
  решений.
- **Отклонения:** прямые OAuth-коннекторы не реализованы (обоснование в
  `00-overview.md`); лимит исходных точек задан константой
  `MAX_SOURCE_POINTS`, а не `workout_import_max_points` из плана этапа 2;
  дополнительные графики скорости/мощности не добавлялись — в FEAT-014
  закреплены высота и пульс, скорость показана в метриках.
- **Проверка:**
  - `.venv/bin/python -m pytest` → `257 passed in 127.54s`,
    `Total coverage: 91.17%` (порог 80%);
  - `.venv/bin/python -m pytest tests/integration/test_workout_import_api.py
    tests/integration/test_workouts_api.py tests/integration/test_migrations.py
    tests/integration/test_openapi_security.py -q --no-cov` → `33 passed`;
  - `.venv/bin/ruff check app tests migrations` → `All checks passed!`;
  - `.venv/bin/mypy` → `Success: no issues found in 104 source files`;
  - `.venv/bin/ruff format --check` → `149 files already formatted`;
  - `.venv/bin/python scripts/check_specs.py` → проверка пройдена;
  - frontend: `npm run typecheck` — ок, `npm run lint` — 0 ошибок,
    `npm test` — `251 passed (35 files)`, `npm run build` — успешно.

## 2026-12-29 — этап 6 — браузерные e2e-сценарии
- **План:** [06-browser-e2e.md](06-browser-e2e.md)
- **Что:** добавлен `frontend/e2e/workouts.spec.ts` (3 сценария: список и
  фильтры, импорт GPX → деталь с реальным Leaflet-маршрутом, графиками и
  сплитами, редирект гостя на `/login`); обновлены `FEAT-014` (AC-22 и
  доказательство), `frontend/TESTING_LOG.md`.
- **Как:** по образцу существующих e2e; API замокан, тайлы подменяются
  PNG 1×1 для детерминизма, сессия кладётся в `sessionStorage` через
  `addInitScript`; отдельно в Chromium с реальной сетью проверена загрузка
  плиток OSM и снят скриншот карты.
- **Зачем:** закрыть браузерный пробел FEAT-014: проверить реальный DOM,
  Leaflet-polyline, графики, сплиты и multipart-запрос формы.
- **Отклонения:** e2e-набор, как и существующие сценарии, работает с мокнутым
  backend, а не с реальным; интеграционный backend покрыт pytest. Реальная
  загрузка плиток проверена разово и в набор не включена (сеть в CI может
  быть недоступна).
- **Проверка:**
  - `PLAYWRIGHT_BROWSERS_PATH="$PWD/node_modules/.cache/ms-playwright"
    npx playwright test` → `19 passed (17.3s)`;
  - разовая проверка в Chromium без mock тайлов: `15/15` плиток OSM
    загружены со статусом `200`, polyline и scale control отрисованы;
  - в окружении пользователя замечен серый фон карты — это признак
    недоступных запросов к `tile.openstreetmap.org`; код карты в Chromium
    загружает плитки, адрес подложки настраивается через
    `VITE_MAP_TILE_URL`.

## 2026-12-29 — этап 7 — дашборд тренировок по тёмному референсу

- **План:** [07-dashboard.md](07-dashboard.md)
- **Запрос:** скомпоновать информацию о тренировках по тёмному
  референсу-дашборду: карточки показателей со спарклайнами, кольцевая
  диаграмма, график по месяцам, список по видам и таблица последних
  тренировок.
- **Что:**
  - добавлен `GET /api/v2/workouts/summary` (`WorkoutSummaryResponse`):
    итоги за всё время, 6 последних календарных месяцев UTC (с нулями для
    пустых) и разбивка по видам; только свои тренировки, без фильтров
    страницы. SQL-агрегация — в `workout_repository.aggregate_for_user`,
    сценарий — `GetWorkoutSummaryUseCase`;
  - `/workouts` перестроен в дашборд: `WorkoutSummaryCards`,
    `WorkoutKindDonut`, `WorkoutMonthlyChart`, `WorkoutKindBreakdown`;
  - список тренировок стал таблицей с фильтрами по виду/источнику,
    пагинацией и ссылками на деталь; сводка и список загружаются
    независимо, ошибка одного не скрывает другой;
  - добавлена тёмная тема `.theme-workouts` (фон `#131719`, карточки
    `#1a1f22`, янтарный акцент) только для маршрута `/workouts`; шапка,
    навигация, кнопки и поля перекрашены в рамках темы;
  - обновлены FEAT-014 (INV-F-16/17, BR-13, §5.6, AC-23/24),
    `api-v2.md`, README, `frontend/README.md`, `frontend/TESTING_LOG.md`,
    план этапов.
- **Отклонения:** дашборд считает итоги по всем тренировкам, а фильтры
  вида/источника применяются только к таблице; это осознанно и
  зафиксировано в BR-13. Тёмная тема пока не распространяется на
  `/workouts/import` и `/workouts/{id}` — они остаются в прежней палитре.
  Добавлен новый endpoint, потому что клиентский пересчёт первых 20
  записей давал бы неверные итоги.
- **Проверка:**
  - backend: `pytest` → **270 passed**, покрытие **85.43%**;
  - frontend: `typecheck` — без ошибок, `lint` — 0 ошибок (2 прежних
    предупреждения), `npm test` → **301 passed** (44 файла), `build` —
    успешно;
  - Playwright → **22 passed**, сценарий тренировок обновлён под
    дашборд, сводку и таблицу;
  - визуально проверено на 1280 и 390 px с мок-API
    (`/tmp/stoloto-workouts-dashboard.png`,
    `/tmp/stoloto-workouts-dashboard-mobile.png`).
