# WayToRest API — платформа популяризации спорта

Сервис аутентификации, профилей пользователей, API-ключей и событий на карте.
Стек: Python 3.12, FastAPI, SQLAlchemy 2.0 (async) + asyncpg, Pydantic V2,
Structlog, OpenTelemetry.

Архитектура — гексагональная (`domain` → `application` → `infrastructure` / `presentation`),
правила проекта описаны в [AGENTS.md](AGENTS.md), шаблоны — в `specs/rfc/`.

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
```

## Веб-интерфейс

Клиент на React + Vite находится в [`frontend/`](frontend/README.md).
Правила, структура и логика авторизации описаны в
[frontend/README.md](frontend/README.md).
Реализованы вход, регистрация, просмотр и редактирование профиля.
Требования к обработчикам полей —
[FEAT-007](specs/features/007-web-field-handlers.md).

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

## Эндпоинты

- `POST /api/v2/auth/register`, `POST /api/v2/auth/login`, `POST /api/v2/auth/logout`
- `POST /api/v2/token/refresh`, `POST /api/v2/token/verify`
- `GET /api/v2/user/me`, `PATCH /api/v2/user/profile`
- `POST /api/v2/user/api-key` — выпуск/ротация ключа (сырой секрет возвращается один
  раз); `GET /api/v2/user/api-key` — только метаданные; `DELETE` — отзыв
  (`Authorization: Token <key>` или `Bearer <jwt>`)
- `GET /api/v2/sport-types` — справочник видов спорта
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
- `GET|POST /api/v2/workouts`, `GET|PATCH|DELETE /api/v2/workouts/{id}` — тренировки
- `GET /api/v2/ratings/me`, `GET /api/v2/ratings/leaderboard` — рейтинги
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
