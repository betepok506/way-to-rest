# ADR-002: Модель данных

## Метаданные

- **Статус:** Active
- **Дата:** 2026-12-15
- **Дата ревизии:** 2026-12-28
- **СУБД:** PostgreSQL 17 + PostGIS (локально — контейнер `stoloto-postgres`, порт 5433)
- **ORM / миграции:** SQLAlchemy 2.0 async + asyncpg; Alembic — единственный способ
  изменения схемы (INV-G15)
- **Связанные документы:** [ADR-001](ADR-001-architecture-and-boundaries.md),
  [FEAT-001](../features/001-events-and-map.md),
  [FEAT-002](../features/002-public-profile.md),
  RFC-006 (БД), RFC-008 (UTC), RFC-010 (идемпотентность),
  `specs/contracts/api-v2.md`
- **Реализация:** `app/infrastructure/persistence/models.py`, `migrations/versions/`

## Контекст

Сервис хранит данные аутентификации/профиля, API-ключи, refresh-токены, ключи
идемпотентности, события, участников событий и справочник видов спорта. Остальные
продуктовые сущности (уведомления, группы/сообщества/федерации, тренировки,
рейтинги) реализованы в FEAT-003–FEAT-006 и описаны ниже.

Схема должна поддерживать:

- уникальность пользователя по `username` и `email`;
- профиль 1:1 с пользователем;
- безопасную ротацию refresh-токенов с blacklist;
- длинные API-ключи (`Authorization: Token <key>`, принцип wger);
- идемпотентность HTTP-операций с TTL;
- события и отклики участников (FEAT-001);
- все временные метки в UTC (INV-G17);
- отсутствие ORM-объектов на границах сервисов (INV-G03).

## Решение

### 1. Общая картина связей

```text
users (1) ───── (1) user_profiles
  │
  ├── (N) api_tokens            user_id → users.id, ON DELETE CASCADE
  ├── (N) outstanding_tokens    user_id → users.id, ON DELETE CASCADE
  ├── (N) events                author_id → users.id, ON DELETE RESTRICT
  ├── (N) event_participants    user_id → users.id, ON DELETE CASCADE
  ├── (N) community_members     user_id → users.id, ON DELETE CASCADE
  ├── (N) notifications         user_id → users.id, ON DELETE CASCADE
  ├── (N) workouts              user_id → users.id, ON DELETE CASCADE
  │       └── (0..1) workout_tracks  workout_id → workouts.id, ON DELETE CASCADE
  └── (N) blacklisted_tokens    связь только по jti (без FK на users/outstanding)

idempotency_keys                операционная таблица, не связана с users FK;
                                scope = "user:<uuid>" | "anon:<ip>"

sport_types (1) ─── (N) events
events (1) ──────── (N) event_participants
communities (1) ─── (N) community_members
communities (1) ─── (N) events             community_id, ON DELETE SET NULL
events (1) ──────── (N) notifications       event_id, ON DELETE SET NULL
user_profiles ───── нормализованные expression-индексы географии
user_profiles.category_id ─── (0..1) participant_categories.id, ON DELETE SET NULL

participant_categories  справочник категорий участников и коэффициентов
sport_rating_fields     коэффициенты (sport, metric); уникальны
rating_titles           титулы (sport/ALL, min_points) с цветами
achievements            определения достижений (прогресс вычисляется на чтении)
```

Домен и приложение не работают с ORM напрямую: репозитории преобразуют строки
таблиц в dataclass-сущности `app/domain/entities.py` и обратно.

### 2. Таблицы

Новые продуктовые таблицы FEAT-003–FEAT-006:

| Таблица | Назначение | Связи / ограничения |
|---|---|---|
| `notifications` | In-app уведомления | `user_id` CASCADE; `event_id` SET NULL; UNIQUE `(user_id, dedup_key)` |
| `communities` | Группы, сообщества, федерации | `owner_id` RESTRICT; `kind` CHECK |
| `community_members` | Участники и роли | UNIQUE `(community_id, user_id)`; один `OWNER` |
| `workouts` | Тренировки (ручные и импортированные) | `user_id` CASCADE; JSONB `details`; CHECK вида/полей/источника; UNIQUE `(user_id, source, external_id)` для импорта |
| `workout_tracks` | Маршрут, сэмплы и сплиты тренировки | PK/FK `workout_id` → `workouts.id` CASCADE; JSONB `route`/`samples`/`splits` |
| `participant_categories` | Категории участников и коэффициенты | UNIQUE `code`, `name`; CHECK коэффициента и кода |
| `sport_rating_fields` | Коэффициенты параметров по виду | UNIQUE `(sport, metric)`; CHECK вида, метрики и коэффициента |
| `rating_titles` | Титулы по видам и общий `ALL` | UNIQUE `(sport, min_points)`, `(sport, title)`; CHECK цвета |
| `achievements` | Определения достижений | UNIQUE `code`; CHECK метрики, порога и цвета |

Колонка `events.community_id` — nullable FK с `ON DELETE SET NULL`.
Подробные поля и инварианты — в FEAT-004 и FEAT-005.

#### `workouts` и `workout_tracks` (FEAT-014)

К FEAT-005 добавлены `title`, `source` (`MANUAL`/`GPX`/`TCX`/`FIT`),
`external_id` (SHA-256 импорта), `imported_at` и метрики `moving_time_seconds`,
`average_heart_rate`, `max_heart_rate`, `elevation_gain_m`,
`average_speed_kmh`, `max_speed_kmh`. Вид расширен до `RUNNING`, `GYM`,
`CYCLING`, `SWIMMING`, `WALKING`, `HIKING`, `OTHER`: не-`GYM` требуют
`distance_km > 0`, `GYM` — `total_volume_kg` и `distance_km IS NULL`.
Частичный UNIQUE-индекс `(user_id, source, external_id) WHERE external_id IS
NOT NULL` запрещает дубли импорта.

`workout_tracks` (1:1, PK = FK): `route` (список `[lat, lon]`), `samples`
(объект массивов временных рядов), `splits` (список сплитов по км), `has_gps`,
`point_count`, `file_name`, `created_at`. Тяжёлые JSONB вынесены из
`workouts`, чтобы список не читал маршрут. Полные правила — в
[FEAT-014 §3](../features/014-workouts-import-analysis.md).

#### Рейтинговая система (FEAT-015)

Новый слой рейтинга не изменяет существующие таблицы тренировок, кроме индекса
`ix_workouts_started_at_kind` для окна и вида:

- `participant_categories` — `code`, `name`, `coefficient`, `sort_order`; профиль
  ссылается на категорию через `user_profiles.category_id` (`ON DELETE SET NULL`).
- `sport_rating_fields` — `(sport, metric, coefficient)`; поля динамически
  добавляются и удаляются админкой. Метрика — одна из колонок тренировки
  (`duration_minutes`, `distance_km`, ...).
- `rating_titles` — `sport` (`ALL` или вид), `title`, `color`, `min_points`;
  титул выбирается по максимальному `min_points <= rating`.
- `achievements` — `code`, `title`, `description`, `color`, `metric`, `threshold`;
  прогресс вычисляется на чтении, отдельной таблицы начислений нет.

В `user_profiles` добавлены `first_name`, `last_name`, `middle_name` (до 100) и
`category_id`; для категории создан индекс `ix_user_profiles_category_id`.
Рейтинг не хранится: сумма баллов за окно 90 дней считается SQL, история — по
дневным суммам. Полные формулы и ограничения — в
[FEAT-015](../features/015-ratings-leaderboard.md).

#### `users`

| Колонка | Тип / ограничения | Назначение |
|---|---|---|
| `id` | `UUID`, PK, значение генерирует приложение (`uuid4`) | идентификатор пользователя |
| `username` | `VARCHAR(150)`, NOT NULL, UNIQUE INDEX `ix_users_username` | логин; хранится после санитизации, регистр сохраняется |
| `email` | `VARCHAR(254)`, NOT NULL, UNIQUE INDEX `ix_users_email` | email; приложение нормализует к lower-case |
| `hashed_password` | `VARCHAR(255)`, NOT NULL | bcrypt-хеш (практически 60 символов) |
| `is_active` | `BOOLEAN`, NOT NULL, default `true` (ORM + server_default) | мягкая деактивация; отдельного soft-delete нет |
| `created_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()` | время создания (UTC) |
| `updated_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()`, `onupdate now()` на уровне ORM | время изменения (UTC) |

#### `user_profiles`

| Колонка | Тип / ограничения | Назначение |
|---|---|---|
| `user_id` | `UUID`, PK, FK → `users.id` ON DELETE CASCADE | владелец профиля |
| `country`, `region`, `republic`, `city` | `VARCHAR(100)`, NULL | свободные строки профиля (справочников нет) |
| `time_zone` | `VARCHAR(64)`, NULL | IANA-имя часового пояса |
| `first_name`, `last_name`, `middle_name` | `VARCHAR(100)`, NULL | ФИО для поиска и публичного профиля |
| `category_id` | `UUID`, NULL, FK → `participant_categories.id` ON DELETE SET NULL | категория участника и её коэффициент |
| `updated_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()`, `onupdate now()` | последнее изменение |

Профиль создаётся одновременно с пользователем. Связь 1:1 обеспечивается PK по
`user_id`. Полей для удаления/`deleted_at` и аудита нет.

#### `api_tokens`

| Колонка | Тип / ограничения | Назначение |
|---|---|---|
| `id` | `UUID`, PK | идентификатор записи |
| `user_id` | `UUID`, NOT NULL, FK → `users.id` ON DELETE CASCADE, INDEX | владелец ключа |
| `key_hash` | `VARCHAR(64)`, NOT NULL, UNIQUE INDEX `ix_api_tokens_key_hash` | SHA-256 от секрета; сырой ключ не хранится |
| `created_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()` | время выдачи |

Инвариант «у пользователя не более одного актуального API-ключа» обеспечивается
**логикой use case** (`CreateApiKeyUseCase` в транзакции UoW удаляет все ключи
пользователя, затем создаёт новый; `get_by_user` выбирает последний по
`created_at DESC`), а не ограничением БД. При конкурентном создании возможны два
ключа. Частичный уникальный индекс по `user_id` в схеме отсутствует (см. «Открытые
вопросы»). Ключ не создаётся при регистрации: его выпускает только
`POST /api/v2/user/api-key`.

#### `outstanding_tokens`

| Колонка | Тип / ограничения | Назначение |
|---|---|---|
| `id` | `UUID`, PK | идентификатор записи |
| `user_id` | `UUID`, NOT NULL, FK → `users.id` ON DELETE CASCADE, INDEX | владелец refresh-токена |
| `jti` | `VARCHAR(64)`, NOT NULL, UNIQUE INDEX | идентификатор выданного refresh-токена |
| `expires_at` | `TIMESTAMPTZ`, NOT NULL, INDEX | срок действия |
| `created_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()` | время выдачи |

Строка создаётся на каждый `issue_refresh`. Активным считается токен, для которого
есть строка с `jti`, `expires_at > now()` и отсутствует запись в
`blacklisted_tokens`. Просроченные строки автоматически не удаляются.

#### `blacklisted_tokens`

| Колонка | Тип / ограничения | Назначение |
|---|---|---|
| `id` | `UUID`, PK | идентификатор записи |
| `jti` | `VARCHAR(64)`, NOT NULL, UNIQUE INDEX | погашенный refresh-токен |
| `expires_at` | `TIMESTAMPTZ`, NOT NULL, INDEX | срок исходного токена (для будущей очистки) |
| `blacklisted_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()` | время отзыва |

Внешнего ключа на `outstanding_tokens`/`users` нет: запись живёт по `jti`.
Уникальность `jti` используется для идемпотентности/защиты от гонки при ротации.
Записи не удаляются фоновыми задачами (см. «Открытые вопросы»).

#### `idempotency_keys`

| Колонка | Тип / ограничения | Назначение |
|---|---|---|
| `id` | `UUID`, PK | идентификатор записи |
| `scope` | `VARCHAR(128)`, NOT NULL | `user:<uuid>` или `anon:<ip>` |
| `key` | `VARCHAR(255)`, NOT NULL | значение заголовка `Idempotency-Key` |
| `request_hash` | `VARCHAR(64)`, NOT NULL | SHA-256 от метода/пути/query/тела |
| `status_code` | `INTEGER`, NULL | `NULL` — запрос выполняется; иначе сохранённый статус |
| `response_body` | `BYTEA`, NULL | сырое тело сохранённого ответа (может содержать PII/токены) |
| `response_headers` | `JSONB`, NULL | список пар `[name, value]` заголовков ответа |
| `created_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()` | время резервации |
| `expires_at` | `TIMESTAMPTZ`, NOT NULL, INDEX | TTL (по умолчанию 24 часа) |

Ограничение `uq_idempotency_keys_scope_key` — `UNIQUE (scope, key)`. Истёкшие записи
удаляются при чтении и фоновой задачей очистки. Ответы с кодом ≥500 и размером
> 1 МиБ не сохраняются.

#### `sport_types` (FEAT-001)

| Колонка | Тип / ограничения | Назначение |
|---|---|---|
| `id` | `UUID`, PK | идентификатор вида спорта |
| `code` | `VARCHAR(64)`, NOT NULL, `uq_sport_types_code` | стабильный код |
| `name` | `VARCHAR(100)`, NOT NULL | название для показа |
| `is_active` | `BOOLEAN`, NOT NULL, default `true` | активность в API |
| `sort_order` | `INTEGER`, NOT NULL, default `0` | порядок в справочнике |
| `created_at`, `updated_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()` | время изменения (UTC) |

Начальные 22 строки создаёт миграция `d5e6f7a8b9c0`. Неактивные виды спорта
остаются для старых событий, но не отдаются в API и запрещены при создании и
изменении события.

#### `events` (FEAT-001)

| Колонка | Тип / ограничения | Назначение |
|---|---|---|
| `id` | `UUID`, PK | идентификатор события |
| `author_id` | `UUID`, NOT NULL, FK → `users.id` ON DELETE RESTRICT | автор |
| `name`, `description` | `VARCHAR(150)`, `TEXT`, NOT NULL | название и описание |
| `sport_type_id` | `UUID`, NOT NULL, FK → `sport_types.id` ON DELETE RESTRICT | вид спорта |
| `access_type` | `VARCHAR(20)`, NOT NULL, CHECK | `OPEN`, `REGISTRATION`, `COMPETITION`, `PARTNER_SEARCH` |
| `starts_at`, `ends_at` | `TIMESTAMPTZ`, NOT NULL | интервал события (UTC) |
| `time_zone` | `VARCHAR(64)`, NULL | IANA-зона места для отображения |
| `place_name`, `address` | `VARCHAR(200)`, `VARCHAR(500)` | название и адрес места |
| `latitude`, `longitude` | `DOUBLE PRECISION`, NOT NULL, CHECK | координаты WGS84 |
| `location` | `GEOMETRY(POINT, 4326)`, NOT NULL | точка PostGIS для bbox-поиска |
| `equipment`, `restrictions` | `TEXT`, NULL | инвентарь и ограничения |
| `max_participants` | `INTEGER`, NULL | максимум участников; NULL — без ограничения |
| `community_id` | `UUID`, NULL, FK → `communities.id` ON DELETE SET NULL | сообщество события; индекс `ix_events_community_id` |
| `created_at`, `updated_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()` | технические поля (UTC) |

CHECK-ограничения: `ends_at > starts_at`, допустимые координаты, положительный
`max_participants`, допустимый `access_type`. Индексы:
`starts_at+id`, `ends_at`, `created_at+id` (`ix_events_created_at_id`),
`sport_type_id`, `access_type`, `author_id`, `community_id`
(`ix_events_community_id`), `latitude+longitude`, GiST-индекс по `location`.
Поиск по кругу использует
префильтр и Haversine. Поиск по bbox использует PostGIS (`ST_Intersects` и
`ST_MakeEnvelope`). Счётчик участников не хранится в `events`.

#### `event_participants` (FEAT-001)

| Колонка | Тип / ограничения | Назначение |
|---|---|---|
| `id` | `UUID`, PK | идентификатор отклика |
| `event_id` | `UUID`, NOT NULL, FK → `events.id` ON DELETE CASCADE | событие |
| `user_id` | `UUID`, NOT NULL, FK → `users.id` ON DELETE CASCADE | участник |
| `status` | `VARCHAR(16)`, NOT NULL, default `GOING`, CHECK | `GOING` или `CANCELLED` |
| `created_at`, `updated_at` | `TIMESTAMPTZ`, NOT NULL, `server_default now()` | время отклика и изменения |

Уникальность `(event_id, user_id)` общая для всех статусов. Ограничение
уникальности названо `uq_event_participants_event_user`. Счётчик участников равен
числу строк со статусом `GOING`.

### 3. Инварианты и правила приложения

1. **Пользователь:** `username` и `email` уникальны. Email перед проверкой
   уникальности и сохранением приводится к нижнему регистру и санитизируется;
   `username` санитизируется, но регистр не меняется. Уникальные индексы БД
   регистрозависимы; инвариант «email без учёта регистра» держится на приложении.
2. **Профиль:** ровно один на пользователя; при регистрации создаётся всегда.
   В `PATCH /profile` `null`/отсутствующее поле означает «не менять поле», а явная
   очистка выполняется через `clear_fields` (список полей; реализовано в
   `UpdateProfileUseCase`, тест
   `tests/integration/test_user_api.py::test_update_profile_clears_fields`).
   `time_zone` проверяется через `ZoneInfo` только при обновлении профиля; при
   регистрации проверка отсутствует (открытое решение
   [DEF-003](../tasks/001-deferred-hardening.md)).
3. **API-ключ:** создаётся только явным `POST /api-key` (при регистрации не
   выпускается). Сырой секрет возвращается один раз в ответе этого запроса; в БД
   хранится SHA-256. `POST` отзывает все прежние ключи и выдаёт новый (в одной
   транзакции UoW); `GET /api-key` возвращает только метаданные (`created_at`);
   `DELETE /api-key` удаляет все ключи.
4. **Refresh-токен:** выпуск создаёт строку outstanding; ротация гасит старый `jti`
   в blacklist и создаёт новый outstanding; проверка активности включает срок,
   blacklist и принадлежность пользователю (проверка владельца — в use case).
   Logout гасит все активные refresh-токены пользователя.
5. **Идемпотентность:** уникальность ключа — по паре `(scope, key)`;
   `response_body`/`response_headers` могут содержать токены и PII (например, ответ
   login), поэтому таблица требует повышенного контроля доступа и соблюдения TTL.
6. **Время:** все `datetime` в БД — `TIMESTAMPTZ` (UTC, INV-G17). UUID генерируются
   приложением (Python `uuid4`), серверных UUID-default нет.
7. **Секреты:** `hashed_password`, `api_tokens.key_hash` (необратимый хеш, но
   чувствителен к перебору/утечке), `idempotency_keys.response_body` относятся к
   чувствительным данным. Логи приложения не содержат паролей, токенов,
   email/username и сырого IP.
8. **Событие:** `author_id` обязателен и не меняется после создания; автор
   задаётся сервером из токена. Создавать и изменять событие может только автор.
   Событие доступно публично по идентификатору.
9. **Участник:** автор не добавляется в участники автоматически. Пара
   `(event_id, user_id)` уникальна; повторный отклик не увеличивает счётчик.
   Счётчик учитывает только `GOING`.
10. **Вместимость:** отклик, отмена отклика и изменение `max_participants`
    выполняются в транзакции с блокировкой строки события `FOR UPDATE`. Два
    одновременных отклика не могут превысить максимум. Удаление события удаляет
    отклики каскадно.

### 4. Транзакции и конкурентность

- Сессия — на HTTP-запрос. Граница транзакции — use case (`UnitOfWork`,
  `SqlAlchemyUnitOfWork` в `app/infrastructure/persistence/unit_of_work.py`):
  изменяющие use cases выполняют все операции внутри `uow.transaction()`, при
  исключении транзакция откатывается, при успехе коммитится.
- Репозитории внутри активного UoW используют savepoint (`write_transaction` →
  `begin_nested`), поэтому их промежуточные коммиты не фиксируют данные. Вне UoW
  (прямые вызовы, фоновые задачи) `write_transaction` сохраняет прежнюю семантику
  явного begin/commit (INV-06-06).
- Составные операции атомарны: refresh (blacklist старого + новый outstanding),
  создание/ротация API-ключа (удаление старых + добавление нового), логин
  (выдача + запись outstanding), logout (массовая запись blacklist). Регистрация
  создаёт пользователя и профиль одним вызовом репозитория; ключ больше не входит
  в эту операцию.
- Гонка при refresh: уникальный `jti` в `blacklisted_tokens` приводит к
  `IntegrityError` у проигравшего запроса; репозиторий возвращает `None`, use case
  отвечает `401 TOKEN_INVALID`.
- Гонка при logout: массовая вставка использует `INSERT ... ON CONFLICT DO NOTHING`,
  дубликаты не приводят к 500.
- Гонка при регистрации: `IntegrityError` на уникальных индексах users
  преобразуется в `409 RESOURCE_CONFLICT`.
- Гонка при создании API-ключа не защищена ограничением БД (см. выше).
- Создание, изменение и удаление события, отклик и отмена отклика выполняются в
  транзакции UoW.
- Отклик, отмена отклика и изменение `max_participants` блокируют строку события.
  Уникальный индекс `(event_id, user_id)` защищает от двойной записи.

### 5. Миграции

- Схема создаётся только Alembic (INV-G15); `Base.metadata.create_all()` запрещён.
- Текущие ревизии:
  - `249da2a4dfd5` — `initial_schema` (users, user_profiles, api_tokens,
    outstanding_tokens, blacklisted_tokens);
  - `b8f2c1d4e5a6` — `add_idempotency_keys`.
  - `c4d5e6f7a8b9` — `hash_api_keys`: `api_tokens.key` → `api_tokens.key_hash`,
    существующие значения хешируются. Downgrade восстанавливает только схему
    (в `key` попадёт хеш), plaintext необратим — ключи нужно перевыпустить или
    восстановить из резервной копии.
  - `d5e6f7a8b9c0` — `add_events`: таблицы `sport_types`, `events`,
    `event_participants`, индексы, CHECK-ограничения и 22 вида спорта.
  - `e6f7a8b9c0d1` — `add_event_location`: расширение PostGIS, колонка `location`,
    заполнение из координат и GiST-индекс.
  - `f7a8b9c0d1e2` — `add_product_mvp`: сортировка событий, `notifications`,
    `communities`, `community_members`, `events.community_id`, `workouts` и
    expression-индексы нормализованной географии профиля.
  - `a8b9c0d1e2f3` — `notifications_index_direction`: индекс уведомлений
    `(user_id, created_at DESC)`.
  - `c3d4e5f6a7b8` — `rating_system`: таблицы `participant_categories`,
    `sport_rating_fields`, `rating_titles`, `achievements`, поля ФИО и категории
    профиля, seed-данные, бэкфилл категории `AMATEUR`, индекс
    `ix_workouts_started_at_kind`.
  - `d4e5f6a7b8c9` — `rating_palette`: сине-серая палитра seed-титула
    «Любитель» и достижения `FIRST_WORKOUT` вместо зелёного (UI-ревью
    FEAT-015); остальные цвета титулов и достижений не меняются.
- Образ БД собирается из `docker/postgres/Dockerfile`: PostgreSQL 17 и PostGIS.
- Служебная таблица PostGIS `spatial_ref_sys` исключена из autogenerate в
  `migrations/env.py`.
- Версия миграций — линейная; проверка дрейфа — `alembic check` (сейчас проходит без
  расхождений).
- Для production применять миграции только по стратегии expand/contract: сначала
  совместимое изменение схемы, затем релиз кода, затем удаление старого. Downgrade
  должен быть подготовлен для каждой миграции.
- Тестовая БД поднимается через `testcontainers` (PostGIS на PostgreSQL 17), миграции
  применяются в `conftest.py`.

### 6. Модель PII и retention (текущее состояние)

| Данные | Где | Чувствительность | Retention сейчас |
|---|---|---|---|
| email, username | `users` | PII | бессрочно |
| страна/регион/республика/город | `user_profiles` | PII | бессрочно |
| hashed_password | `users` | секретный хеш | бессрочно; смена пароля — отдельная фича |
| API-ключ | `api_tokens.key_hash` (SHA-256) | хеш bearer-секрета | до ротации/удаления |
| refresh `jti` | `outstanding_tokens` | операционный идентификатор | не очищается |
| blacklist `jti` | `blacklisted_tokens` | операционный идентификатор | не очищается |
| idempotency response | `idempotency_keys` | может содержать токены/PII, в т.ч. сырой API-ключ из ответа POST | TTL 24 ч + фоновая очистка |
| события и координаты | `events` | публичные пользовательские данные | бессрочно |
| отклики | `event_participants` | связь пользователя с событием | до удаления события/пользователя |
| уведомления | `notifications` | идентификатор и payload | до удаления пользователя; событие обнуляется |
| сообщества | `communities`, `community_members` | публичные данные и роли | до удаления сообщества/пользователя |
| тренировки | `workouts` | приватные данные, notes/details | до удаления пользователя |
| IP клиента | не сохраняется в БД | PII | в логах только усечённый SHA-256 |

### 7. Будущие продуктовые сущности (вне текущей схемы)

Реализованы: уведомления (FEAT-003), сообщества и федерации (FEAT-004), тренировки
(FEAT-005), рейтинги (FEAT-006).
Вне текущей схемы остаются: результаты соревнований, расширенная аналитика,
справочники географии и часовых поясов, отдельные роли/права, аудит и push/email
доставка.

## Последствия

Положительные:

- Схема минимальна и соответствует текущим сценариям; все миграции воспроизводимы.
- Уникальные индексы и явные транзакции дают предсказуемую защиту от основных гонок.
- Чётко разделены PII и операционные данные; idempotency имеет TTL.
- API-ключи хранятся только в виде SHA-256; сырой секрет возвращается один раз при
  создании и не может быть получен повторно через API.
- Составные операции (refresh, ротация API-ключа, логин) атомарны благодаря UoW.
- События и отклики имеют явные индексы, CHECK-ограничения и защиту от
  переполнения вместимости.

Отрицательные / долги:

- Сохранённые ответы idempotency могут содержать токены/PII (включая сырой API-ключ
  при POST с `Idempotency-Key`), что повышает требования к доступу к БД и резервным
  копиям.
- Таблицы токенов растут без ограничения; нет очистки истёкших/старых записей.
- Профиль хранит географию как свободные строки без ссылочной целостности.
- Инвариант «один API-ключ на пользователя» не гарантирован на уровне БД.
- Схема и образ PostgreSQL требуют PostGIS из-за геометрии и GiST-индекса событий.

## Открытые вопросы

1. **Уникальность API-ключа:** добавить ли частичный уникальный индекс по
   `api_tokens(user_id)` (при необходимости — с учётом активных/удалённых)?
2. **Политики API-ключей:** нужны ли срок жизни ключа, scopes и отдельная история
   ротаций (сейчас ключ действует бессрочно и даёт полные права пользователя)?
3. **Retention:** нужны ли фоновые задачи очистки `outstanding_tokens` и
   `blacklisted_tokens` по `expires_at`? Каковы сроки хранения для аудита/безопасности?
4. **География:** справочники не введены; в FEAT-006 используется нормализованное
   сравнение строк через expression-индексы. Нужно ли переходить на справочники?
5. **Валидация `time_zone` при регистрации:** очистка полей уже реализована через
   `clear_fields`; открытым остаётся вопрос, валидировать ли `time_zone` в
   `POST /auth/register` (DEF-003).
6. **PII в idempotency:** допустимо ли хранить тела ответов с токенами (включая
   сырой API-ключ при POST с `Idempotency-Key`) в открытом виде 24 часа, или нужно
   шифрование/выборка полей?
7. **Мультитенантность/группы:** FEAT-004 ввёл плоские `communities` с ролями;
   иерархия федерация → сообщества и права федераций остаются открытым вопросом.
