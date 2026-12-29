# WayToRest API — платформа популяризации спорта

Сервис аутентификации, профилей пользователей, API-ключей, событий на карте,
тренировок, рейтингов и админки коэффициентов.
Стек: Python 3.12, FastAPI, SQLAlchemy 2.0 (async) + asyncpg, Pydantic V2,
Structlog, OpenTelemetry.

Архитектура — гексагональная (`domain` → `application` → `infrastructure` / `presentation`),
правила проекта описаны в [AGENTS.md](AGENTS.md), шаблон фиче-спеки — в
[`specs/_templates/feature.md`](specs/_templates/feature.md).

## Быстрый старт (dev)

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt

docker compose up -d postgres
cp .env.example .env   # заполните DATABASE_URL
alembic upgrade head
```

Для локальной БД PostGIS устанавливается в образ, который собирается из
`docker/postgres/Dockerfile`. Без PostGIS миграция событий и bbox-поиск не применятся.

Запуск (фабрика `create_app` — только через `--factory`):

```bash
uvicorn app.presentation.main:create_app --factory --host 127.0.0.1 --port 8000
```

Для локальной разработки есть скрипт-обёртка в корне:

```bash
.venv/bin/python main.py
```

Фабрика приложения находится в `app/presentation/main.py` (`create_app`), а
корневой `main.py` запускает её с автоперезагрузкой.

VS Code: установите расширения из `.vscode/extensions.json`. Конфигурации запуска
берут переменные из `.env`. Конфигурация `Python: текущий файл (корень проекта)`
запускает любой открытый скрипт с рабочей директорией в корне проекта.

Проверки:

```bash
ruff check . && ruff format --check .
mypy
pytest            # собирает PostGIS-образ при необходимости, поднимает PostgreSQL и применяет миграции
python scripts/check_specs.py   # структура фиче-спек, RFC-статусы и локальные ссылки
```

Те же backend-проверки и frontend-сборка с компонентными и Playwright e2e-тестами
запускаются в CI: [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Веб-интерфейс

Клиент на React + Vite находится в [`frontend/`](frontend/README.md).
Правила, структура и логика авторизации описаны в
[frontend/README.md](frontend/README.md).
Реализованы публичная карта событий, создание события с карты и из меню с
автоматическим адресом по точке, вход, регистрация, просмотр и редактирование
профиля, раздел «Тренировки» с импортом GPX/TCX/FIT, маршрутом, графиками и
сплитами, дашборд тренировок с показателями и диаграммами, таблица лидеров с
фильтрами и поиском, публичный профиль с рейтингом
и графиком, профиль-дашборд с последними тренировками и вкладками
«Рейтинг» / «Таблица рейтинга», админка коэффициентов и титулов. Карта
загружает события по bbox,
показывает метки, ленту и фильтры из `GET /api/v2/events`.
Требования к обработчикам полей —
[FEAT-007](specs/features/007-web-field-handlers.md), страница карты —
[FEAT-008](specs/features/008-event-map-page.md), создание события —
[FEAT-009](specs/features/009-event-creation.md), обратное геокодирование —
[FEAT-010](specs/features/010-reverse-geocoding.md), веб-аутентификация и
профиль — [FEAT-013](specs/features/013-web-auth-profile.md).
Тренировки и импорт — [FEAT-014](specs/features/014-workouts-import-analysis.md).
Рейтинги, таблица лидеров и админка — [FEAT-015](specs/features/015-ratings-leaderboard.md).

Backend-требования к аккаунту, сессиям и API-ключам —
[FEAT-011](specs/features/011-auth-profile-api-keys.md), к health-check —
[FEAT-012](specs/features/012-health-checks.md).

```bash
cd frontend
npm install
npm run dev
```

Vite запускается на `http://localhost:3000` (или следующем свободном порту)
и проксирует `/api/*` на `http://127.0.0.1:8000`. Backend должен быть запущен.
Чек-лист ручных проверок авторизации —
[frontend/TESTING_LOG.md](frontend/TESTING_LOG.md).

## Конфигурация

Все настройки — через `pydantic-settings` (`app/infrastructure/config.py`), пример в
`.env.example`. Секреты в `SecretStr`, `.env` в `.gitignore`. В production:

- JWT-ключи должны присутствовать в секрет-хранилище —
  автогенерация отключена (fail-fast);
- `CORS_ORIGINS` не может содержать `"*"`;
- при нескольких инстансах rate limiting должен быть общим (Ingress/Gateway или
  shared-store), per-process limiter — базовый уровень;
- OTLP-трассировка экспортируется в одну точку (OpenTelemetry Collector), который
  маршрутизирует спаны в Tempo/Langfuse (см. RFC-002);
- `/docs` и OpenAPI по умолчанию отключены в production (`DOCS_ENABLED=true` включает явно);
- размер тела запроса ограничен `MAX_BODY_SIZE_BYTES` (по умолчанию 1 МиБ).
- импорт тренировок (`POST /api/v2/workouts/import`) ограничен отдельным
  `WORKOUT_IMPORT_MAX_BYTES` (по умолчанию 20 МиБ).
- обратное геокодирование формы события использует Nominatim; параметры
  `GEOCODER_*`, включая явный `GEOCODER_PROXY`, задаются в `.env`.
- рейтинг считается в окне `RATING_WINDOW_DAYS` (по умолчанию 90 дней), история
  в профиле — `RATING_HISTORY_DAYS` (180 дней); администраторы админки задаются
  `ADMIN_USERNAMES` (username через запятую).

## Эндпоинты

- `POST /api/v2/auth/register`, `POST /api/v2/auth/login`, `POST /api/v2/auth/logout`
- `POST /api/v2/token/refresh`, `POST /api/v2/token/verify`
- `GET /api/v2/user/me`, `PATCH /api/v2/user/profile`
- `POST /api/v2/user/api-key` — выпуск/ротация ключа (сырой секрет возвращается один
  раз); `GET /api/v2/user/api-key` — только метаданные; `DELETE` — отзыв
  (`Authorization: Token <key>` или `Bearer <jwt>`)
- `GET /api/v2/sport-types` — справочник видов спорта
- `GET /api/v2/geocoding/reverse` — адрес по координатам для формы события
- `POST /api/v2/events`, `GET /api/v2/events` — создание и поиск событий
  (фильтры по виду спорта, типу доступности, времени, геолокации — круг или bbox —
  и названию, cursor-пагинация); `GET|PATCH|DELETE /api/v2/events/{event_id}`;
  `POST /api/v2/events/{event_id}/participants` — отклик;
  `DELETE /api/v2/events/{event_id}/participants/me` — отмена отклика;
  `GET /api/v2/events/{event_id}/participants` — активные участники
- `GET /api/v2/users/{username}` — публичный профиль пользователя
- `GET /api/v2/notifications`, `GET /api/v2/notifications/unread-count`,
  `PATCH /api/v2/notifications/{id}/read`, `POST /api/v2/notifications/read-all`
  — in-app уведомления
- `GET|POST /api/v2/communities`, `GET|PATCH|DELETE /api/v2/communities/{id}`,
  `GET|POST /api/v2/communities/{id}/members`,
  `DELETE /api/v2/communities/{id}/members/me`,
  `PATCH|DELETE /api/v2/communities/{id}/members/{user_id}`,
  `POST /api/v2/communities/{id}/ownership` — сообщества и федерации
- `GET|POST /api/v2/workouts`, `GET|PATCH|DELETE /api/v2/workouts/{id}` — тренировки;
  `POST /api/v2/workouts/import` — импорт GPX/TCX/FIT (до 20 МБ), `GET /{id}`
  возвращает маршрут, сэмплы и сплиты; `GET /api/v2/workouts/summary` — сводка
  для дашборда (итоги, 6 месяцев, виды)
- `GET /api/v2/ratings/me`, `GET /api/v2/ratings/leaderboard` — рейтинги
- `GET /api/v2/rankings/leaderboard` — таблица лидеров с фильтрами по виду,
  категории и городу, поиском по ФИО/нику и cursor-пагинацией;
  `GET /api/v2/rankings/meta` — справочники фильтров;
  `GET /api/v2/rankings/users/{username}` — рейтинг, история и достижения
  участника
- `/api/v2/admin/overview`, `/api/v2/admin/sport-fields`,
  `/api/v2/admin/categories`, `/api/v2/admin/rating-titles` — админка
  коэффициентов, категорий и титулов (только `ADMIN_USERNAMES`)
- `GET /health`, `GET /ready`

Напоминания о событиях создаются командой:

```bash
python -m app.presentation.cli.notifications
```

По умолчанию команда выполняется один раз (для cron/внешнего расписания).
Флаг `--loop` запускает её периодически с интервалом
`NOTIFICATION_REMINDER_INTERVAL_MINUTES` (по умолчанию 5 минут).

Swagger UI (в development): `/docs`. Для защищённых запросов нажмите `Authorize`
и выберите одну из схем: `BearerAuth` (JWT access-токен из `/api/v2/auth/login`)
или `TokenAuth` (`Token <api_key>`). Обе схемы используют заголовок
`Authorization`; авторизуйте одну схему за раз.

Формат ошибок — RFC-005 (`error_code`, `message`, `details`, `trace_id`).
Поддерживается идемпотентность `POST`/`PUT`/`PATCH` по заголовку `Idempotency-Key`
(RFC-010); для критичных операций её можно сделать обязательной через
`IDEMPOTENCY_REQUIRED_PATHS`. По умолчанию она обязательна для
`POST /api/v2/communities` и `POST /api/v2/workouts`.

API-ключи хранятся в БД только в виде SHA-256; при регистрации ключ не создаётся —
его нужно явно выпустить через `POST /api/v2/user/api-key`. При превышении
`MAX_BODY_SIZE_BYTES` возвращается единый `413 PAYLOAD_TOO_LARGE` (RFC-005).
Для импорта тренировок действует отдельный лимит `WORKOUT_IMPORT_MAX_BYTES`.
