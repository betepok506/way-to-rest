# FEAT-001: События и поиск по карте

## Метаданные

- **Код:** FEAT-001
- **Статус:** Implemented
- **Дата:** 2026-12-15
- **Область:** backend, REST API v2
- **Стиль:** ASD-STE100, сокращённый русский
- **Связанные документы:** [ADR-001](../architecture/ADR-001-architecture-and-boundaries.md),
  [ADR-002](../architecture/ADR-002-data-model.md),
  [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [002-events-implementation.md](../tasks/002-events-implementation.md),
  [RFC-001](../rfc/001-logging.md), [RFC-002](../rfc/002-tracing.md),
  [RFC-005](../rfc/005-errors.md), [RFC-006](../rfc/006-database.md),
  [RFC-008](../rfc/008-datetime.md), [RFC-014](../rfc/014-pagination.md)
- **Реализация:** миграции `d5e6f7a8b9c0`, `e6f7a8b9c0d1` и `f7a8b9c0d1e2`; use cases
  `app/application/use_cases/events.py`,
  `app/application/use_cases/event_participants.py`,
  `app/application/use_cases/event_rules.py`; тесты
  `tests/integration/test_events_api.py`,
  `tests/integration/test_events_concurrency.py`,
  `tests/integration/test_migrations.py`,
  `tests/integration/test_openapi_security.py`,
  `tests/test_architecture.py`.
- **План:** [002-events-implementation.md](../tasks/002-events-implementation.md).

## 1. Цель

1. Пользователь ДОЛЖЕН создавать события на карте.
2. Пользователь ДОЛЖЕН находить события по названию, виду спорта, типу доступности, времени и геолокации.
3. Сервер ДОЛЖЕН хранить автора события и отклики участников.
4. Сервер ДОЛЖЕН возвращать счётчик откликнувшихся участников.
5. Сервер ДОЛЖЕН логировать каждый use case.

## 2. Область

| Входит | Не входит |
|---|---|
| CRUD событий | Карта и её отрисовка в клиенте |
| Связь события с сообществом | Закрытые события |
| Справочник видов спорта | Геокодирование и обратное геокодирование адреса |
| Отклики и счётчик участников | Модерация заявок |
| Поиск, фильтры, пагинация | Личные и закрытые события |
| Миграция, индексы, начальные данные справочника | Уведомления и напоминания |
| Логирование и трассировка | Оплата, цена, билеты |
| Интеграционные тесты | Повторяющиеся события и серии |
|  | Медиа, обложки событий |
|  | Статус отмены события |

## 3. Термины

- **Сервер** — backend WayToRest API.
- **Клиент** — веб- или мобильное приложение.
- **Событие** — строка таблицы `events`.
- **Автор** — пользователь, который создал событие.
- **Участник** — пользователь со статусом `GOING` в событии.
- **Отклик** — строка таблицы `event_participants`.
- **Вид спорта** — строка справочника `sport_types`.
- **Тип доступности** — значение поля `access_type`.
- **Геофильтр** — круг (центр и радиус) или прямоугольник `bbox`.
- **Карта** — клиентский интерфейс. Сервер хранит координаты.

## 4. Данные

### 4.1. Связи

```text
users (1) ───── (N) events              author_id
sport_types (1) ───── (N) events        sport_type_id
events (1) ───── (N) event_participants
users (1) ───── (N) event_participants
```

- У события ДОЛЖЕН быть один автор.
- Авторство хранится в `events.author_id`. Отдельная таблица авторства не нужна.
- Если нужен список событий пользователя, клиент передаёт фильтр `author_id`.
- Для откликов используется таблица `event_participants`.
- Пара `(event_id, user_id)` ДОЛЖНА быть уникальной.

### 4.2. Справочник `sport_types`

| Колонка | Тип | NULL | Правило |
|---|---|---|---|
| `id` | UUID | нет | PK. |
| `code` | VARCHAR(64) | нет | UNIQUE. Стабильный код для клиентов. |
| `name` | VARCHAR(100) | нет | Название для показа. |
| `is_active` | BOOLEAN | нет | По умолчанию `true`. |
| `sort_order` | INTEGER | нет | По умолчанию `0`. Порядок в API. |
| `created_at` | TIMESTAMPTZ | нет | UTC. |
| `updated_at` | TIMESTAMPTZ | нет | UTC. |

- API возвращает только активные виды спорта.
- Неактивный вид спорта остаётся в справочнике. Старые события ДОЛЖНЫ сохранять ссылку на него.
- Код вида спорта НЕ ДОЛЖЕН меняться.
- Новый вид спорта добавляется строкой справочника. Схема таблицы не меняется.

Начальный список:

| Код | Название |
|---|---|
| `ATHLETICS` | Лёгкая атлетика и бег |
| `CYCLING` | Велоспорт и велопрогулки |
| `WALKING` | Пешие прогулки |
| `NORDIC_WALKING` | Скандинавская ходьба |
| `SKIING` | Лыжный спорт |
| `SWIMMING` | Плавание |
| `SKATING` | Коньки и конькобежный спорт |
| `ROWING` | Гребля |
| `HIKING` | Туризм и походы |
| `CLIMBING` | Скалолазание |
| `STRENGTH` | Силовые тренировки |
| `WORKOUT` | Воркаут |
| `YOGA` | Йога и растяжка |
| `MARTIAL_ARTS` | Единоборства |
| `TEAM_SPORTS` | Командные игры |
| `RACKET_SPORTS` | Ракеточные виды спорта |
| `FITNESS` | Фитнес и танцы |
| `TRIATHLON` | Триатлон |
| `EQUESTRIAN` | Конный спорт |
| `SAILING` | Парусный спорт |
| `ORIENTEERING` | Спортивное ориентирование |
| `OTHER` | Другое |

### 4.3. Таблица `events`

| Колонка | Тип | NULL | Правило |
|---|---|---|---|
| `id` | UUID | нет | PK. Значение создаёт сервер. |
| `author_id` | UUID | нет | FK → `users.id`, `ON DELETE RESTRICT`. Индекс. Значение берётся из токена. |
| `name` | VARCHAR(150) | нет | 1–150 символов. Не пустое после санитизации. |
| `description` | TEXT | нет | 1–2000 символов. |
| `sport_type_id` | UUID | нет | FK → `sport_types.id`, `ON DELETE RESTRICT`. Индекс. |
| `access_type` | VARCHAR(20) | нет | CHECK: `OPEN`, `REGISTRATION`, `COMPETITION`, `PARTNER_SEARCH`. |
| `starts_at` | TIMESTAMPTZ | нет | UTC. |
| `ends_at` | TIMESTAMPTZ | нет | UTC. Больше `starts_at`. |
| `time_zone` | VARCHAR(64) | да | IANA-имя зоны места. Только для отображения. |
| `place_name` | VARCHAR(200) | да | Название места для карты. |
| `address` | VARCHAR(500) | нет | 1–500 символов. Свободный текст. |
| `latitude` | DOUBLE PRECISION | нет | WGS84. От −90 до 90. |
| `longitude` | DOUBLE PRECISION | нет | WGS84. От −180 до 180. |
| `location` | GEOMETRY(POINT, 4326) | нет | Точка для PostGIS. Заполняется из `latitude`/`longitude`. |
| `community_id` | UUID | да | FK → `communities.id`, `ON DELETE SET NULL`. Задаётся при создании. |
| `equipment` | TEXT | да | До 1000 символов. |
| `restrictions` | TEXT | да | До 1000 символов. |
| `max_participants` | INTEGER | да | Больше 0. `NULL` — без ограничения. |
| `created_at` | TIMESTAMPTZ | нет | UTC. |
| `updated_at` | TIMESTAMPTZ | нет | UTC. Обновляется при изменении. |

- `participants_count` не хранится. Сервер вычисляет его по `event_participants`.
- `distance_km` не хранится. Сервер вычисляет его при геофильтре.
- Все временные метки ДОЛЖНЫ быть timezone-aware и храниться в UTC.
- `time_zone` не меняет момент времени. Клиент сам переводит UTC в зону места.
- Сервер НЕ ДОЛЖЕН геокодировать адрес. Клиент передаёт координаты.

### 4.4. Таблица `event_participants`

| Колонка | Тип | NULL | Правило |
|---|---|---|---|
| `id` | UUID | нет | PK. |
| `event_id` | UUID | нет | FK → `events.id`, `ON DELETE CASCADE`. Индекс. |
| `user_id` | UUID | нет | FK → `users.id`, `ON DELETE CASCADE`. Индекс. |
| `status` | VARCHAR(16) | нет | CHECK: `GOING`, `CANCELLED`. По умолчанию `GOING`. |
| `created_at` | TIMESTAMPTZ | нет | Время первого отклика. UTC. |
| `updated_at` | TIMESTAMPTZ | нет | Время последнего изменения. UTC. |

- UNIQUE `(event_id, user_id)`.
- `GOING` — активный отклик.
- `CANCELLED` — пользователь отменил отклик.
- Автор НЕ ДОЛЖЕН добавляться в участники автоматически.
- Отмена участия НЕ ДОЛЖНА удалять строку. Сервер меняет статус на `CANCELLED`.
- Повторный отклик НЕ ДОЛЖЕН создавать вторую строку.
- Счётчик участников равен числу строк со статусом `GOING`.
- `created_at` ДОЛЖЕН сохраняться при первом отклике. Повторный отклик обновляет `updated_at`.

### 4.5. Ограничения БД, индексы и миграция

CHECK-ограничения:

- `ends_at > starts_at`.
- `latitude` в диапазоне `−90…90`.
- `longitude` в диапазоне `−180…180`.
- `max_participants IS NULL OR max_participants > 0`.
- `access_type` входит в четыре значения.
- `status` входит в `GOING`, `CANCELLED`.

Индексы:

| Индекс | Таблица | Колонки | Назначение |
|---|---|---|---|
| `uq_sport_types_code` | `sport_types` | `code` | Уникальность кода. |
| `ix_events_starts_at` | `events` | `(starts_at, id)` | Сортировка и keyset-пагинация. |
| `ix_events_ends_at` | `events` | `ends_at` | Фильтр завершённых событий. |
| `ix_events_sport_type_id` | `events` | `sport_type_id` | Фильтр вида спорта. |
| `ix_events_access_type` | `events` | `access_type` | Фильтр типа доступности. |
| `ix_events_author_id` | `events` | `author_id` | Фильтр автора. |
| `ix_events_latitude_longitude` | `events` | `(latitude, longitude)` | Прямоугольный префильтр геопоиска. |
| `ix_events_location` | `events` | `location` (GiST) | Пространственный индекс PostGIS для bbox. |
| `ix_events_created_at_id` | `events` | `(created_at, id)` | Сортировка по времени создания. |
| `ix_events_community_id` | `events` | `community_id` | Фильтр событий сообщества. |
| `uq_event_participants_event_user` | `event_participants` | `(event_id, user_id)` | Один отклик на пользователя и событие. |
| `ix_event_participants_event_status` | `event_participants` | `(event_id, status)` | Счётчик активных участников. |
| `ix_event_participants_user_id` | `event_participants` | `user_id` | Будущий поиск событий пользователя. |
| `ix_sport_types_sort_order` | `sport_types` | `(sort_order, id)` | Сортировка справочника. |

- Поиск по названию использует `ILIKE` и НЕ использует индекс в MVP.
- Если таблица вырастет, добавить `pg_trgm` GIN-индекс отдельной миграцией.
- Поиск по кругу использует прямоугольный префильтр по `latitude`/`longitude` и Haversine.
- Поиск по bbox использует PostGIS: `ST_Intersects` с `ST_MakeEnvelope`.
- Требуется расширение PostGIS. Образ PostgreSQL ДОЛЖЕН содержать PostGIS.
- `location` заполняется из `latitude`/`longitude` при создании и изменении события.
- Координаты ДОЛЖНЫ быть в WGS84.
- Миграция создаёт три таблицы, CHECK-ограничения и индексы.
- Миграция заполняет `sport_types` начальным списком.
- Миграция `e6f7a8b9c0d1` включает PostGIS, добавляет `location`, заполняет её из
  существующих координат и создаёт GiST-индекс.
- Downgrade удаляет три таблицы.
- Downgrade `e6f7a8b9c0d1` удаляет `location` и GiST-индекс. Расширение PostGIS
  не удаляется: оно может использоваться другими объектами.
- Схема меняется только через Alembic. `create_all()` запрещён.
- После утверждения обновить ADR-002.

### 4.6. Дополнительные поля

Приняты в MVP:

| Поле | Назначение |
|---|---|
| `time_zone` | Правильный показ местного времени. |
| `place_name` | Название места на карте. |
| `participants_count` | Вычисляемое число участников. |
| `distance_km` | Вычисляемое расстояние при геофильтре. |

Предложено на следующую итерацию:

| Поле | Назначение | Причина отложить |
|---|---|---|
| `status` | `PUBLISHED` / `CANCELLED` | Нужна отдельная политика отмены, фильтра и участия. |
| `level` | Уровень: любой, начинающий, средний, продвинутый | Нужно согласовать справочник. |
| `is_free`, `price`, `currency` | Стоимость участия | Нужны правила оплаты и валюты. |
| `contact` | Связь с автором | Нужна политика приватности. |
| `cover_image` | Обложка события | Нужно хранилище файлов. |
| `recurrence` | Повторяющиеся события | Нужны правила серий и исключений. |
| `min_age`, `max_age` | Возрастные ограничения | Сейчас покрываются полем `restrictions`. |

## 5. Бизнес-правила

- **BR-01. Автор.** Сервер ДОЛЖЕН брать автора из аутентификации. Клиент НЕ ДОЛЖЕН передавать `author_id`. Автор НЕ ДОЛЖЕН меняться после создания.
- **BR-02. Обязательные поля.** На создании обязательны `name`, `description`, `sport_type_id`, `access_type`, `starts_at`, `ends_at`, `address`, `latitude`, `longitude`. `time_zone`, `place_name`, `equipment`, `restrictions`, `max_participants` необязательны.
- **BR-03. Время.** `starts_at` ДОЛЖЕН быть меньше `ends_at`. Оба значения ДОЛЖНЫ быть в UTC. `time_zone` ДОЛЖНА быть валидным IANA-именем.
- **BR-04. Место.** `address` — свободный текст. Координаты задаёт клиент. Сервер НЕ ДОЛЖЕН вызывать внешний геокодер.
- **BR-05. Вместимость.** `max_participants = NULL` означает отсутствие ограничения. Сервер НЕ ДОЛЖЕН уменьшать максимум ниже числа активных участников.
- **BR-06. Отклик.** Сервер ДОЛЖЕН требовать аутентификацию. Сервер ДОЛЖЕН проверять существование события. Для нового отклика сервер ДОЛЖЕН проверять условие `ends_at > now` и вместимость. Если активный отклик уже есть, сервер ДОЛЖЕН вернуть его без увеличения счётчика. Автор МОЖЕТ откликнуться. Автор НЕ ДОЛЖЕН добавляться автоматически.
- **BR-07. Отмена участия.** Сервер ДОЛЖЕН требовать аутентификацию. Отмена разрешена только при `ends_at > now`. Сервер ДОЛЖЕН менять статус активного отклика на `CANCELLED`. Если активного отклика нет, сервер ДОЛЖЕН вернуть ошибку.
- **BR-08. Учёт участников.** Счётчик ДОЛЖЕН учитывать только строки `GOING`. Повторный отклик НЕ ДОЛЖЕН увеличивать счётчик. Отмена ДОЛЖНА уменьшать счётчик.
- **BR-09. Доступ.** `GET /events`, `GET /events/{event_id}` и `GET /sport-types` публичны. Создание, изменение и удаление события доступны только автору. Отклики, отмена и список участников требуют аутентификацию.
- **BR-10. Видимость.** Все события публичны. Закрытых событий нет.
- **BR-11. Удаление.** Удаление события выполняется навсегда. Сервер ДОЛЖЕН удалить связанные отклики каскадно. Статуса отмены события нет.
- **BR-12. Вид спорта.** На создании и изменении вид спорта ДОЛЖЕН существовать и быть активным. Старые события МОГУТ ссылаться на неактивный вид спорта.
- **BR-13. Частичное изменение.** Отсутствующее поле НЕ ДОЛЖНО меняться. `null` очищает nullable-поле. `null` для обязательного поля даёт ошибку валидации.
- **BR-14. Тип доступности.** Тип доступности — информационный тег. Все четыре типа используют один механизм отклика. Одобрения и очереди заявок в MVP нет.
- **BR-15. Гонки.** Изменяющие use cases ДОЛЖНЫ блокировать строку события на время транзакции. Уникальность пары `(event_id, user_id)` ДОЛЖНА страховать от двойной записи.
- **BR-16. Удаление пользователя.** Пользователь с созданными событиями НЕ МОЖЕТ быть удалён без отдельной политики (`ON DELETE RESTRICT`). Отклики пользователя удаляются каскадно при удалении пользователя.
- **BR-17. Bbox.** `min_latitude`, `min_longitude`, `max_latitude`, `max_longitude` задаются вместе. `min_latitude < max_latitude` и `min_longitude < max_longitude`. Bbox и круг нельзя задавать одновременно. Сервер ДОЛЖЕН искать точки внутри прямоугольника средствами PostGIS.
- **BR-18. Сортировка.** По умолчанию список событий сортируется `starts_at ASC, id ASC`. Поддерживаются `sort=starts_at|created_at` и `order=asc|desc`. Cursor привязан к выбранной сортировке. Смена `sort`/`order` между страницами даёт `400 INVALID_CURSOR`.
- **BR-19. Сообщество.** Необязательный `community_id` при создании требует участия автора в сообществе. `community_id` не меняется через `PATCH`. При удалении сообщества поле становится `NULL`.

## 6. API

### 6.1. Общие правила

- Базовый путь: `/api/v2`.
- Формат: JSON, UTF-8.
- Успешные ответы возвращают ресурс в корне тела. Обёртки `success`/`data` нет.
- Успешные ответы НЕ ДОЛЖНЫ использовать `204`. Тело есть у всех ответов.
- Ошибки имеют формат RFC-005. Коды берутся из каталога ошибок.
- Даты и время — ISO 8601 в UTC с суффиксом `Z`.
- Схемы строгие: `extra="forbid"`. Неизвестное поле даёт `422 VALIDATION_ERROR`.
- Строки проходят санитизацию по правилу проекта.
- Аутентификация: `Bearer` или `Token`. Правила наследуются из API v2.
- `Idempotency-Key` и rate limit работают по общим правилам API v2.
- Публичные эндпоинты: `GET /sport-types`, `GET /events`, `GET /events/{event_id}`.
- Защищённые эндпоинты: `POST /events`, `PATCH /events/{event_id}`, `DELETE /events/{event_id}`, все эндпоинты участников.
- Поиск и фильтрация событий выполняются через `GET /events`. Отдельный `/events/search` не вводится.
- Отдельного поля `event_type` нет. Вид спорта или тип события хранит `sport_type_id`.
- Карта и её отрисовка находятся в клиенте. Сервер не хранит тайлы карты.
- Ответы НЕ ДОЛЖНЫ содержать ORM-объекты и email пользователей.

Типы доступности:

| Код | Значение |
|---|---|
| `OPEN` | Свободное посещение |
| `REGISTRATION` | По записи |
| `COMPETITION` | Соревнование |
| `PARTNER_SEARCH` | Ищу партнёра |

### 6.2. Пагинация

- Все list-эндпоинты возвращают объект страницы.
- Поля страницы: `items`, `next_cursor`, `has_more`.
- `limit` по умолчанию `20`.
- `limit` ДОЛЖЕН быть в диапазоне `1…100`.
- `cursor` — непрозрачная строка. Клиент передаёт значение `next_cursor`.
- `next_cursor = null` и `has_more = false` на последней странице.
- Неверный курсор даёт `400 INVALID_CURSOR`.
- Курсор связан с сортировкой и фильтрами. Клиент НЕ ДОЛЖЕН менять фильтры между страницами.
- Сортировка списка событий по умолчанию: `starts_at ASC, id ASC`.
- Доступна сортировка `starts_at` или `created_at`, направление `asc` или `desc`.
- Сортировка видов спорта: `sort_order ASC, id ASC`.
- Сортировка участников: `created_at ASC, id ASC`.
- Общее число записей НЕ возвращается.

### 6.3. Схемы

#### CreateEventRequest

| Поле | Тип | Обязательно | Правила |
|---|---|---:|---|
| `name` | string | да | 1–150 символов. |
| `description` | string | да | 1–2000 символов. |
| `sport_type_id` | UUID | да | Активный вид спорта. |
| `access_type` | enum | да | `OPEN`, `REGISTRATION`, `COMPETITION`, `PARTNER_SEARCH`. |
| `starts_at` | datetime | да | UTC. |
| `ends_at` | datetime | да | UTC. Больше `starts_at`. |
| `time_zone` | string \| null | нет | IANA-имя. До 64 символов. |
| `place_name` | string \| null | нет | До 200 символов. |
| `address` | string | да | 1–500 символов. |
| `latitude` | number | да | От −90 до 90. WGS84. |
| `longitude` | number | да | От −180 до 180. WGS84. |
| `equipment` | string \| null | нет | До 1000 символов. |
| `restrictions` | string \| null | нет | До 1000 символов. |
| `max_participants` | integer \| null | нет | От 1 до 10000. `null` — без ограничения. |
| `community_id` | UUID \| null | нет | Сообщество автора; автор ДОЛЖЕН быть его участником. |

- Клиент НЕ ДОЛЖЕН передавать `author_id`, `participants_count`, `distance_km`, `created_at`, `updated_at`.
- Значение `max_participants` при отсутствии поля равно `null`.

#### UpdateEventRequest

- Все поля `CreateEventRequest`, кроме `community_id`, необязательны.
- Отсутствующее поле НЕ меняется.
- `null` очищает `time_zone`, `place_name`, `equipment`, `restrictions`.
- `null` для `max_participants` означает «без ограничения».
- `null` для обязательного поля даёт `422 VALIDATION_ERROR`.
- Автор НЕ ДОЛЖЕН приниматься в теле запроса.
- `community_id` НЕ ДОЛЖЕН приниматься в теле запроса.

#### EventResponse

| Поле | Тип | Описание |
|---|---|---|
| `id` | UUID | Идентификатор события. |
| `author_id` | UUID | Идентификатор автора. |
| `author_username` | string | Имя автора для показа. |
| `name` | string | Название. |
| `description` | string | Описание. |
| `sport_type_id` | UUID | Идентификатор вида спорта. |
| `sport_type_code` | string | Стабильный код вида спорта. |
| `sport_type_name` | string | Название вида спорта. |
| `access_type` | enum | Тип доступности. |
| `starts_at` | datetime | Начало. UTC. |
| `ends_at` | datetime | Окончание. UTC. |
| `time_zone` | string \| null | Зона места. |
| `place_name` | string \| null | Название места. |
| `address` | string | Адрес. |
| `latitude` | number | Широта. |
| `longitude` | number | Долгота. |
| `equipment` | string \| null | Инвентарь. |
| `restrictions` | string \| null | Ограничения. |
| `max_participants` | integer \| null | Максимум участников. |
| `participants_count` | integer | Число активных участников. |
| `community_id` | UUID \| null | Сообщество события. |
| `community_name` | string \| null | Название сообщества. |
| `distance_km` | number \| null | Расстояние до центра геофильтра. Иначе `null`. |
| `created_at` | datetime | Время создания. UTC. |
| `updated_at` | datetime | Время изменения. UTC. |

#### SportTypeResponse

| Поле | Тип |
|---|---|
| `id` | UUID |
| `code` | string |
| `name` | string |
| `sort_order` | integer |

#### ParticipationResponse

| Поле | Тип | Описание |
|---|---|---|
| `event_id` | UUID | Событие. |
| `user_id` | UUID | Пользователь. |
| `status` | enum | `GOING` или `CANCELLED`. |
| `participants_count` | integer | Число активных участников после операции. |
| `created_at` | datetime | Время первого отклика. UTC. |
| `updated_at` | datetime | Время изменения. UTC. |

#### EventParticipantResponse

| Поле | Тип |
|---|---|
| `user_id` | UUID |
| `username` | string |
| `status` | enum |
| `created_at` | datetime |

`MessageResponse` используется из существующего контракта API.

### 6.4. Сводка эндпоинтов

| Метод | Путь | Авторизация | Успех |
|---|---|---|---|
| GET | `/api/v2/sport-types` | нет | 200, страница `SportTypeResponse` |
| POST | `/api/v2/events` | да | 201, `EventResponse` |
| GET | `/api/v2/events` | нет | 200, страница `EventResponse` |
| GET | `/api/v2/events/{event_id}` | нет | 200, `EventResponse` |
| PATCH | `/api/v2/events/{event_id}` | да, автор | 200, `EventResponse` |
| DELETE | `/api/v2/events/{event_id}` | да, автор | 200, `MessageResponse` |
| POST | `/api/v2/events/{event_id}/participants` | да | 201 первый отклик, 200 повторный, `ParticipationResponse` |
| DELETE | `/api/v2/events/{event_id}/participants/me` | да | 200, `ParticipationResponse` |
| GET | `/api/v2/events/{event_id}/participants` | да | 200, страница `EventParticipantResponse` |

### 6.5. Эндпоинты

#### 6.5.1. `GET /api/v2/sport-types`

- Публичный эндпоинт.
- Возвращает активные виды спорта.
- Параметры: `limit`, `cursor`.
- Сортировка: `sort_order ASC, id ASC`.
- Ошибки: `400 INVALID_CURSOR`, `422 VALIDATION_ERROR`, `429`.

#### 6.5.2. `POST /api/v2/events`

- Требует аутентификацию.
- Тело: `CreateEventRequest`.
- Сервер ДОЛЖЕН установить `author_id` из токена.
- Сервер ДОЛЖЕН установить `id`, `created_at`, `updated_at`.
- Сервер ДОЛЖЕН проверить вид спорта и часовой пояс.
- Сервер ДОЛЖЕН проверить существование сообщества и участие автора, если задан `community_id`.
- Ответ: `201 EventResponse`, `participants_count = 0`, `distance_km = null`.
- Ошибки: `401`, `403 FORBIDDEN`, `404 SPORT_TYPE_NOT_FOUND`,
  `404 COMMUNITY_NOT_FOUND`, `422 VALIDATION_ERROR`,
  `422 INVALID_TIME_ZONE`, `429`, ошибки идемпотентности.

#### 6.5.3. `GET /api/v2/events`

- Публичный эндпоинт.
- Возвращает страницу событий.
- Все фильтры объединяются по `AND`.
- Параметры:

| Параметр | Тип | Правило |
|---|---|---|
| `q` | string | 1–100 символов. Поиск по `name` без учёта регистра. |
| `sport_type_id` | UUID | Фильтр вида спорта. |
| `access_type` | enum | Фильтр типа доступности. |
| `author_id` | UUID | Фильтр автора. |
| `community_id` | UUID | Фильтр событий сообщества. |
| `time_from` | datetime | UTC. |
| `time_to` | datetime | UTC. |
| `latitude` | number | Центр геофильтра. |
| `longitude` | number | Центр геофильтра. |
| `radius_km` | number | Радиус. От 0.1 до 500. |
| `min_latitude` | number | Нижняя граница bbox. От −90 до 90. |
| `min_longitude` | number | Левая граница bbox. От −180 до 180. |
| `max_latitude` | number | Верхняя граница bbox. От −90 до 90. |
| `max_longitude` | number | Правая граница bbox. От −180 до 180. |
| `sort` | enum | `starts_at` (по умолчанию) или `created_at`. |
| `order` | enum | `asc` (по умолчанию) или `desc`. |
| `limit` | integer | 1–100. По умолчанию 20. |
| `cursor` | string | Курсор следующей страницы. |

- Время:
  - Если `time_from` и `time_to` отсутствуют, сервер возвращает события с `ends_at > now`.
  - Если `time_from` задан, сервер требует `ends_at > time_from`.
  - Если `time_to` задан, сервер требует `starts_at < time_to`.
  - Если заданы оба, сервер применяет оба условия.
  - `time_from` ДОЛЖЕН быть меньше `time_to`.
  - Для поиска завершённых событий клиент ДОЛЖЕН передать явный временной диапазон.
- Геолокация:
  - `latitude`, `longitude`, `radius_km` задаются вместе. Частичный набор даёт `422`.
  - `min_latitude`, `min_longitude`, `max_latitude`, `max_longitude` задаются вместе. Частичный набор даёт `422`.
  - Сервер выбирает события внутри круга.
  - Сервер использует Haversine.
  - Для bbox сервер использует PostGIS: `ST_Intersects` и `ST_MakeEnvelope`.
  - Круг и bbox нельзя задавать одновременно.
  - `distance_km` заполняется только при поиске по кругу.
- Поиск `q`:
  - Ищет только по `name`.
  - Не ищет по `description`, `address` и другим полям.
  - Символы `%` и `_` экранируются.
- Сортировка: по умолчанию `starts_at ASC, id ASC`; `sort`/`order` меняют поле и направление.
- Поле `sport_type_id` в фильтре МОЖЕТ указывать на неактивный вид спорта. Сервер НЕ ДОЛЖЕН возвращать `404` для фильтра.
- Неизвестный `sport_type_id` или `author_id` в фильтре даёт пустую страницу.
- Ошибки: `400 INVALID_CURSOR`, `422 VALIDATION_ERROR`, `429`.

Пример:

```text
GET /api/v2/events?sport_type_id=6f1c...&access_type=OPEN&time_from=2026-12-15T00:00:00Z&latitude=55.7558&longitude=37.6173&radius_km=20&limit=20
```

#### 6.5.4. `GET /api/v2/events/{event_id}`

- Публичный эндпоинт.
- Возвращает `EventResponse`.
- Завершённые события доступны по идентификатору.
- `distance_km = null`.
- Ошибки: `404 EVENT_NOT_FOUND`, `422 VALIDATION_ERROR` для неверного UUID, `429`.

#### 6.5.5. `PATCH /api/v2/events/{event_id}`

- Требует аутентификацию.
- Изменять событие МОЖЕТ только автор.
- Тело: `UpdateEventRequest`.
- Сервер ДОЛЖЕН проверить автора.
- Сервер ДОЛЖЕН применить правила BR-02, BR-03, BR-05, BR-12, BR-13.
- Сервер ДОЛЖЕН блокировать строку события на время транзакции.
- Если новый `max_participants` меньше числа активных участников, сервер ДОЛЖЕН вернуть `409 EVENT_CAPACITY_CONFLICT`.
- Ответ: `200 EventResponse`.
- Ошибки: `401`, `403 FORBIDDEN`, `404 EVENT_NOT_FOUND`, `404 SPORT_TYPE_NOT_FOUND`,
  `409 EVENT_CAPACITY_CONFLICT`, `422 VALIDATION_ERROR`, `422 INVALID_TIME_ZONE`, `429`.

#### 6.5.6. `DELETE /api/v2/events/{event_id}`

- Требует аутентификацию.
- Удалять событие МОЖЕТ только автор.
- Сервер ДОЛЖЕН блокировать строку события на время транзакции.
- Сервер удаляет событие и все отклики каскадно.
- Ответ: `200 MessageResponse`.
- Ошибки: `401`, `403 FORBIDDEN`, `404 EVENT_NOT_FOUND`, `429`.

#### 6.5.7. `POST /api/v2/events/{event_id}/participants`

- Требует аутентификацию.
- Тело не требуется.
- Сервер ДОЛЖЕН выполнить правила BR-06 и BR-15.
- Первый отклик: `201 ParticipationResponse`.
- Повторный активный отклик: `200 ParticipationResponse`, счётчик не меняется.
- Повторный отклик после отмены: `200 ParticipationResponse`, статус `GOING`.
- Ошибки: `401`, `404 EVENT_NOT_FOUND`, `409 EVENT_FULL`, `409 EVENT_ENDED`, `429`.

#### 6.5.8. `DELETE /api/v2/events/{event_id}/participants/me`

- Требует аутентификацию.
- Сервер ДОЛЖЕН выполнить правила BR-07 и BR-15.
- Ответ: `200 ParticipationResponse`, статус `CANCELLED`.
- Ошибки: `401`, `404 EVENT_NOT_FOUND`, `404 PARTICIPATION_NOT_FOUND`,
  `409 EVENT_ENDED`, `429`.

#### 6.5.9. `GET /api/v2/events/{event_id}/participants`

- Требует аутентификацию.
- Возвращает только активных участников (`GOING`).
- Параметры: `limit`, `cursor`.
- Сортировка: `created_at ASC, id ASC`.
- Поля элемента: `user_id`, `username`, `status`, `created_at`.
- Email и другие данные пользователя НЕ возвращаются.
- Ошибки: `401`, `404 EVENT_NOT_FOUND`, `400 INVALID_CURSOR`, `422 VALIDATION_ERROR`, `429`.

### 6.6. Ошибки

Новые коды для каталога:

| `error_code` | HTTP | Когда |
|---|---:|---|
| `EVENT_NOT_FOUND` | 404 | Событие не найдено. |
| `SPORT_TYPE_NOT_FOUND` | 404 | Вид спорта не найден или неактивен. |
| `PARTICIPATION_NOT_FOUND` | 404 | Активный отклик не найден. |
| `EVENT_FULL` | 409 | Достигнут `max_participants`. |
| `EVENT_ENDED` | 409 | Событие уже завершено. |
| `EVENT_CAPACITY_CONFLICT` | 409 | Новый максимум меньше числа участников. |
| `INVALID_CURSOR` | 400 | Курсор неверный или повреждён. |

Правила:

- `details` для `SPORT_TYPE_NOT_FOUND`: `{"field": "sport_type_id"}`.
- `details` для `EVENT_FULL`: `{"max_participants": <int>}`.
- `details` для `EVENT_CAPACITY_CONFLICT`: `{"participants_count": <int>}`.
- Остальные новые коды возвращают `details = null`.
- Ошибка неавторизованного доступа к изменению чужого события: `403 FORBIDDEN`.
- Ошибка валидации полей и параметров: `422 VALIDATION_ERROR`.
- Неверный часовой пояс: `422 INVALID_TIME_ZONE`.
- 4xx логирует глобальный обработчик ошибок. 5xx логирует глобальный обработчик с `exc_info=True`.
- Ответ НЕ ДОЛЖЕН содержать stack trace, SQL или внутренние идентификаторы.

### 6.7. Примеры

Запрос:

```http
POST /api/v2/events
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "name": "Лёгкая атлетика: интервальная тренировка",
  "description": "Разминка, 8 интервалов по 400 метров, заминка.",
  "sport_type_id": "8f2d4a5e-6b7c-4d8e-9f01-234567890abc",
  "access_type": "OPEN",
  "starts_at": "2026-12-20T06:00:00Z",
  "ends_at": "2026-12-20T07:30:00Z",
  "time_zone": "Europe/Moscow",
  "place_name": "Городской стадион",
  "address": "Москва, улица Спортивная, 1",
  "latitude": 55.7558,
  "longitude": 37.6173,
  "equipment": "Беговая обувь, вода",
  "restrictions": "Участники старше 18 лет",
  "max_participants": 20
}
```

Ответ `201`:

```json
{
  "id": "5c3a2b1d-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
  "author_id": "0b1c2d3e-4f5a-6b7c-8d9e-0f1a2b3c4d5e",
  "author_username": "user_123",
  "name": "Лёгкая атлетика: интервальная тренировка",
  "description": "Разминка, 8 интервалов по 400 метров, заминка.",
  "sport_type_id": "8f2d4a5e-6b7c-4d8e-9f01-234567890abc",
  "sport_type_code": "ATHLETICS",
  "sport_type_name": "Лёгкая атлетика и бег",
  "access_type": "OPEN",
  "starts_at": "2026-12-20T06:00:00Z",
  "ends_at": "2026-12-20T07:30:00Z",
  "time_zone": "Europe/Moscow",
  "place_name": "Городской стадион",
  "address": "Москва, улица Спортивная, 1",
  "latitude": 55.7558,
  "longitude": 37.6173,
  "equipment": "Беговая обувь, вода",
  "restrictions": "Участники старше 18 лет",
  "max_participants": 20,
  "participants_count": 0,
  "distance_km": null,
  "created_at": "2026-12-15T12:00:00Z",
  "updated_at": "2026-12-15T12:00:00Z"
}
```

## 7. Архитектура

### 7.1. Слои и файлы

| Слой | Компонент | Путь |
|---|---|---|
| Domain | Сущности событий | `app/domain/entities.py` |
| Application | DTO и команды | `app/application/dtos.py` |
| Application | Порты | `app/application/ports.py` |
| Application | Use cases событий | `app/application/use_cases/events.py` |
| Application | Use case справочника | `app/application/use_cases/sport_types.py` |
| Infrastructure | ORM-модели | `app/infrastructure/persistence/models.py` |
| Infrastructure | Репозиторий событий | `app/infrastructure/persistence/repositories/event_repository.py` |
| Infrastructure | Репозиторий справочника | `app/infrastructure/persistence/repositories/sport_type_repository.py` |
| Presentation | Схемы событий | `app/presentation/schemas/events.py` |
| Presentation | Роутер событий | `app/presentation/routers/events.py` |
| Presentation | Роутер справочника | `app/presentation/routers/sport_types.py` |
| Presentation | DI | `app/presentation/api/dependencies.py` |
| Presentation | Сборка приложения | `app/presentation/main.py` |
| Infrastructure | Миграция | `migrations/versions/<revision>_add_events.py` |

- Use cases МОЖНО разделить на файлы `create_event.py`, `list_events.py` и другие. Имена ДОЛЖНЫ остаться понятными.
- Роутеры ДОЛЖНЫ быть тонкими. Бизнес-логика находится в use cases.

### 7.2. Domain

Добавить неизменяемые dataclass-сущности:

- `SportType`: `id`, `code`, `name`, `is_active`, `sort_order`, `created_at`, `updated_at`.
- `Event`: `id`, `author_id`, `name`, `description`, `sport_type_id`, `access_type`, `starts_at`, `ends_at`, `time_zone`, `place_name`, `address`, `latitude`, `longitude`, `equipment`, `restrictions`, `max_participants`, `created_at`, `updated_at`.
- `EventParticipant`: `id`, `event_id`, `user_id`, `status`, `created_at`, `updated_at`.

Правила domain:

- Domain НЕ ДОЛЖЕН импортировать infrastructure и presentation.
- Domain НЕ ДОЛЖЕН импортировать SQLAlchemy и Pydantic.
- В domain сейчас нет методов валидации. Валидацию выполняют use cases.
- Enum-значения `access_type` и `status` задаются в domain.

### 7.3. Порты

| Порт | Метод | Назначение |
|---|---|---|
| `SportTypeRepository` | `get_by_id(sport_type_id)` | Найти вид спорта. |
| `SportTypeRepository` | `list_active(cursor, limit)` | Отдать активные виды спорта. |
| `EventRepository` | `add(event)` | Создать событие. |
| `EventRepository` | `get_by_id(event_id)` | Найти событие для проверки прав. |
| `EventRepository` | `get_details(event_id)` | Ответ с автором, видом спорта и счётчиком. |
| `EventRepository` | `list_events(filter, cursor, limit)` | Поиск и фильтрация с пагинацией. |
| `EventRepository` | `save(event)` | Сохранить изменение события. |
| `EventRepository` | `delete(event_id)` | Удалить событие. |
| `EventRepository` | `get_for_update(event_id)` | Найти событие с блокировкой строки. |
| `EventRepository` | `count_active_participants(event_id)` | Число строк `GOING`. |
| `EventRepository` | `get_participant(event_id, user_id)` | Найти отклик. |
| `EventRepository` | `save_participant(participant)` | Создать или изменить отклик. |
| `EventRepository` | `list_active_participants(event_id, cursor, limit)` | Страница активных участников. |

- Репозитории возвращают domain-сущности или read-модели DTO.
- ORM-объекты НЕ ДОЛЖНЫ выходить за пределы infrastructure.
- SQL находится только в репозиториях.
- Read-запросы списка ДОЛЖНЫ получать автора, вид спорта и счётчик участников без N+1.

### 7.4. Use cases

| Use case | Вход | Результат | Транзакция | Блокировка |
|---|---|---|---|---|
| `CreateEventUseCase` | `user_id`, команда | `EventDTO` | да | нет |
| `GetEventUseCase` | `event_id` | `EventDTO` | нет | нет |
| `ListEventsUseCase` | фильтры, `cursor`, `limit` | страница `EventDTO` | нет | нет |
| `UpdateEventUseCase` | `user_id`, `event_id`, команда | `EventDTO` | да | `FOR UPDATE` |
| `DeleteEventUseCase` | `user_id`, `event_id` | `None` | да | `FOR UPDATE` |
| `JoinEventUseCase` | `user_id`, `event_id` | `ParticipationDTO` | да | `FOR UPDATE` |
| `LeaveEventUseCase` | `user_id`, `event_id` | `ParticipationDTO` | да | `FOR UPDATE` |
| `ListEventParticipantsUseCase` | `event_id`, `cursor`, `limit` | страница `ParticipantDTO` | нет | нет |
| `ListSportTypesUseCase` | `cursor`, `limit` | страница `SportTypeDTO` | нет | нет |

Потоки:

1. **Создание.** Use case проверяет вид спорта и часовой пояс. Use case задаёт автора из `user_id`. Use case создаёт запись в транзакции. Сервер возвращает событие.
2. **Изменение.** Use case получает событие с блокировкой. Use case проверяет автора. Use case проверяет новые значения. Use case сохраняет событие.
3. **Удаление.** Use case получает событие с блокировкой. Use case проверяет автора. Use case удаляет событие. Отклики удаляются каскадно.
4. **Отклик.** Use case открывает транзакцию. Use case получает событие с блокировкой. Use case проверяет существующий отклик, окончание события и вместимость. Use case сохраняет отклик. Use case считает активных участников.
5. **Отмена.** Use case открывает транзакцию. Use case получает событие с блокировкой. Use case проверяет окончание события и активный отклик. Use case меняет статус на `CANCELLED`.
6. **Поиск.** Use case разбирает фильтры и курсор. Use case вызывает репозиторий. Use case формирует страницу.
7. **Справочник.** Use case возвращает активные виды спорта с пагинацией.

- Все use cases ДОЛЖНЫ принимать `Logger` и `Tracer` через конструктор.
- Все use cases ДОЛЖНЫ создавать бизнес-спан.
- Все изменяющие use cases ДОЛЖНЫ использовать `UnitOfWork`.

### 7.5. Infrastructure

- ORM-модели: `SportTypeORM`, `EventORM`, `EventParticipantORM`.
- Названия таблиц: `sport_types`, `events`, `event_participants`.
- Миграция создаёт схему и начальные данные справочника.
- Репозитории используют async SQLAlchemy.
- `EventORM.location` заполняется из `latitude`/`longitude` при создании и изменении.
- Bbox-фильтр использует PostGIS: `ST_Intersects` и `ST_MakeEnvelope`.
- `events.location` имеет GiST-индекс.
- Список событий использует keyset-пагинацию по `(starts_at, id)`.
- Список участников использует keyset-пагинацию по `(created_at, id)`.
- Список видов спорта использует keyset-пагинацию по `(sort_order, id)`.
- Сортировка и фильтры ДОЛЖНЫ строиться через SQLAlchemy. Ручная конкатенация SQL запрещена.
- `ILIKE` ДОЛЖЕН экранировать `%` и `_`.
- Вместимость ДОЛЖНА проверяться после блокировки события.
- Уникальный индекс `(event_id, user_id)` ДОЛЖЕН оставаться последней защитой от дублей.
- Счётчик участников ДОЛЖЕН считаться одним запросом со страницей или подзапросом.
- Read-модель события содержит имя автора, код и имя вида спорта, число участников.
- `distance_km` вычисляется из координат события и центра геофильтра.
- `now` для проверок ДОЛЖЕН браться из UTC-функции проекта.

### 7.6. Presentation

- `app/presentation/routers/events.py` реализует эндпоинты событий и участников.
- `app/presentation/routers/sport_types.py` реализует справочник.
- `app/presentation/schemas/events.py` содержит Pydantic V2-схемы.
- Body- и response-схемы ДОЛЖНЫ использовать `strict=True`, `extra="forbid"` и
  `str_strip_whitespace`. Query-модели используют `strict=False` (значения приходят
  строкой) и `extra="forbid"`.
- Query-параметры списка ДОЛЖНЫ валидироваться общей моделью. Условные правила проверяются валидатором.
- Роутер НЕ ДОЛЖЕН содержать SQL и бизнес-логику.
- Роутер ДОЛЖЕН маппить DTO в response-схему.
- Новые фабрики use cases ДОЛЖНЫ быть добавлены в `dependencies.py`.
- Новые роутеры ДОЛЖНЫ быть подключены в `main.py`.
- Ошибки domain передаются через `DomainError`.
- Схема OpenAPI ДОЛЖНА соответствовать этому документу.

### 7.7. Транзакции и гонки

- Транзакция начинается и заканчивается в use case.
- Репозитории используют текущую сессию UoW.
- При ошибке транзакция откатывается.
- Отклик и отмена участия ДОЛЖНЫ блокировать строку события.
- Изменение `max_participants` ДОЛЖНО блокировать строку события.
- Две одновременные попытки занять последнее место НЕ ДОЛЖНЫ превысить максимум.
- Две одновременные попытки одного пользователя откликнуться НЕ ДОЛЖНЫ создать две строки.
- Обновление события и удаление события ДОЛЖНЫ быть атомарны.

## 8. Логирование и трассировка

### 8.1. Правила

- Логи ДОЛЖНЫ идти через `get_logger(__name__)`.
- Use cases ДОЛЖНЫ получать logger через порт `Logger`.
- `print()` запрещён.
- `trace_id` и `span_id` добавляет процессор RFC-001.
- `request_id` и `user_id` контекста добавляет middleware RFC-001.
- Use cases ДОЛЖНЫ создавать бизнес-спан с именем `use_case.<имя>`.
- Ошибки 4xx ДОЛЖНЫ логироваться глобальным обработчиком как warning.
- Ошибки 5xx ДОЛЖНЫ логироваться глобальным обработчиком как error с `exc_info=True`.
- Репозитории ДОЛЖНЫ логировать вход и завершение метода.
- Роутеры НЕ ДОЛЖНЫ логировать бизнес-события повторно.

### 8.2. События

| Событие | Уровень | Поля |
|---|---|---|
| `create_event.entering` | info | `user_id` |
| `create_event.completed` | info | `user_id`, `event_id` |
| `get_event.entering` | info | `event_id` |
| `get_event.completed` | info | `event_id` |
| `list_events.entering` | info | `limit`, `sort`, `order`, `has_time_filter`, `has_geo_filter`, `has_bbox_filter` |
| `list_events.completed` | info | `limit`, `result_count`, `has_more` |
| `update_event.entering` | info | `user_id`, `event_id`, `changed_fields` |
| `update_event.completed` | info | `user_id`, `event_id` |
| `delete_event.entering` | info | `user_id`, `event_id` |
| `delete_event.completed` | info | `user_id`, `event_id` |
| `join_event.entering` | info | `user_id`, `event_id` |
| `join_event.completed` | info | `user_id`, `event_id`, `participants_count` |
| `leave_event.entering` | info | `user_id`, `event_id` |
| `leave_event.completed` | info | `user_id`, `event_id`, `participants_count` |
| `list_event_participants.entering` | info | `event_id`, `limit` |
| `list_event_participants.completed` | info | `event_id`, `result_count`, `has_more` |
| `list_sport_types.entering` | info | `limit` |
| `list_sport_types.completed` | info | `result_count`, `has_more` |
| `event_repository.<method>.entering` | info | `event_id`, `author_id`, `user_id`, `limit`, `sort`, `order`, фильтры в виде флагов |
| `event_repository.<method>.completed` | info | `event_id`, `found`, `deleted`, `count`, `result_count`, `user_id` |
| `sport_type_repository.<method>.entering` | info | `sport_type_id` или `limit` |
| `sport_type_repository.<method>.completed` | info | `sport_type_id`, `found`, `result_count` |

### 8.3. Запрет на данные

- НЕ логировать `q`.
- НЕ логировать `name`, `description`, `address`, `place_name`.
- НЕ логировать `equipment`, `restrictions`.
- НЕ логировать `latitude`, `longitude`.
- НЕ логировать `username` и email.
- НЕ логировать тело запроса.
- НЕ логировать значение `cursor`.
- НЕ логировать токены, пароли и заголовок `Authorization`.
- `user_id` и `event_id` логировать МОЖНО.

## 9. Тесты и критерии приёмки

### 9.1. Тесты

- Интеграционные тесты через `httpx.AsyncClient` и PostgreSQL (testcontainers).
- Проверка миграций: `tests/integration/test_migrations.py` (upgrade head → check →
  downgrade -1 → upgrade head).
- Тесты ограничений БД: `test_event_db_constraints_reject_invalid_rows` (CHECK
  времени, вместимости и типа доступности).
- Тесты архитектурных инвариантов: `tests/test_architecture.py`.
- Тесты OpenAPI: `tests/integration/test_openapi_security.py`.
- Тесты справочника: начальные строки, только активные, сортировка, пагинация.
- Тесты создания: автор из токена, ответ 201, поля ответа, запрет `author_id` в теле.
- Тесты валидации: `ends_at <= starts_at`, координаты вне диапазона, пустое имя, неверная зона, неактивный вид спорта, лимиты текста.
- Тесты прав: неавтор получает 403, аноним получает 401.
- Тесты изменения: частичное обновление, `null` для nullable, `null` для обязательного поля.
- Тесты удаления: каскад откликов, повторный запрос даёт 404.
- Тесты поиска: `q` без учёта регистра, экранирование `%` и `_`, фильтры по sport, access, author, времени и геолокации.
- Тесты времени: поведение по умолчанию, явный диапазон, пересечение, события на границе.
- Тесты гео: точка внутри и снаружи круга, `distance_km`, частичный набор параметров.
- Тесты bbox: событие внутри и снаружи прямоугольника, частичный набор границ, конфликт с кругом, неверный порядок границ.
- Тесты пагинации: `limit`, курсор, `has_more`, неверный курсор, стабильный порядок.
- Тесты участия: первый отклик, повтор, отмена, повторный отклик, полный, завершённый, повтор после отмены.
- Тест вместимости: уменьшение `max_participants` ниже числа участников.
- Тест гонки: одновременные отклики на последнее место. Максимум НЕ ДОЛЖЕН быть превышен.
- Тесты списка участников: только `GOING`, пагинация, авторизация.
- Тесты ошибок: формат RFC-005, `error_code`, `trace_id`; отсутствие stack trace
  и SQL обеспечивается обработчиками ошибок.
- Тесты логирования: обязательные события есть. Запрещённые поля отсутствуют.

### 9.2. Критерии приёмки

- **AC-01.** Все эндпоинты и схемы FEAT-001 соответствуют этому документу и
  OpenAPI; защищённые операции объявлены с `BearerAuth`/`TokenAuth`, а
  `EventParticipantResponse.status` принимает только `GOING`.
- **AC-02.** Интеграционные, миграционные и архитектурные тесты FEAT-001
  проходят.
- **AC-03.** Два одновременных отклика на последнее место: ровно один успешен,
  второй получает `409 EVENT_FULL`, число активных участников не превышает
  `max_participants`.
- **AC-04.** `participants_count` равен числу строк `GOING`: повторный отклик не
  меняет счётчик, отмена уменьшает, `max_participants = null` не ограничивает
  количество; уменьшение лимита ниже числа участников даёт
  `409 EVENT_CAPACITY_CONFLICT`.
- **AC-05.** Авторство берётся из токена и не меняется: `author_id` в теле POST
  и PATCH даёт `422 VALIDATION_ERROR`; автор не добавляется в участники
  автоматически, но может откликнуться сам.
- **AC-06.** Ошибки возвращаются в формате RFC-005 с `error_code`, `details` и
  `trace_id`, без stack trace и SQL; коды `EVENT_*`, `SPORT_TYPE_NOT_FOUND`,
  `PARTICIPATION_NOT_FOUND`, `FORBIDDEN`, `NOT_AUTHENTICATED` и
  `VALIDATION_ERROR` соответствуют контракту.
- **AC-07.** Логи use cases и репозиториев содержат события entering/completed с
  `user_id`/`event_id`/`participants_count`; запрещённые поля из §8.3 в логах
  отсутствуют.
- **AC-08.** Миграции работают на PostgreSQL: `upgrade head` → `alembic check` →
  `downgrade -1` → `upgrade head`; БД отклоняет строки, нарушающие
  CHECK-ограничения.
- **AC-09.** ADR-002, API-контракт и каталог ошибок обновлены под FEAT-001
  (таблицы, индексы, CHECK, `events.community_id`, коды ошибок).
- **AC-10.** Код FEAT-001 соблюдает архитектурные инварианты: границы слоёв, SQL
  только в репозиториях, отсутствие `print`, `os.getenv`, `time.sleep`,
  `create_all()` и naive datetime.
- **AC-11.** Поиск и фильтры: `q` ищет только по `name` без учёта регистра и
  экранирует `%`/`_`; время работает по умолчанию и с явными границами; круг и
  bbox валидируются, bbox использует PostGIS; неизвестный или неактивный
  `sport_type_id` в фильтре даёт пустую страницу; завершённое событие доступно по
  `GET /events/{event_id}`.
- **AC-12.** Сортировка и пагинация: `starts_at`/`created_at` и `asc`/`desc`,
  курсор связан с сортировкой и фильтрами, `limit` 1…100,
  `next_cursor`/`has_more`; справочник возвращает только активные виды спорта в
  порядке `sort_order, id`.
- **AC-13.** Доступ: `GET /events`, `GET /events/{event_id}`,
  `GET /sport-types` публичны; анонимные `PATCH`/`DELETE` и отклики дают `401`;
  чужие `PATCH`/`DELETE` дают `403 FORBIDDEN`; список участников доступен только
  аутентифицированным.
- **AC-14.** Событие сообщества создаётся только участником сообщества;
  `community_id` нельзя изменить через `PATCH`; после удаления сообщества
  `community_id` становится `null`.
- **AC-15.** Жизненный цикл: удаление события каскадно удаляет отклики; после
  удаления `GET` даёт `404`; отмена участия меняет статус на `CANCELLED` и
  сохраняет `created_at` при повторном отклике; отклик и отмена после `ends_at`
  дают `409 EVENT_ENDED`; список участников возвращает только `GOING` с
  пагинацией.

### 9.3. Инварианты

- **INV-F-01. Авторство.** `author_id` события берётся только из
  аутентификации, не принимается в теле запроса и не меняется через `PATCH`; в
  БД — FK `events.author_id → users.id` (`ON DELETE RESTRICT`) и индекс
  `ix_events_author_id`. Ссылки: BR-01, BR-13, RFC-013.
- **INV-F-02. Поля, время и координаты.** Обязательные поля, длины, UTC,
  `ends_at > starts_at`, валидный IANA `time_zone`, диапазоны координат и
  допустимый `access_type`; в БД — `ck_events_time_range`,
  `ck_events_latitude_range`, `ck_events_longitude_range`,
  `ck_events_access_type`. Ссылки: BR-02, BR-03, BR-12, RFC-008, INV-G17.
- **INV-F-03. Вместимость и гонки.** `max_participants` — `NULL` или больше 0
  (`ck_events_max_participants_positive`); вместимость проверяется после
  `FOR UPDATE`; повторный активный отклик не занимает место; два одновременных
  отклика на последнее место не превышают лимит. Ссылки: BR-05, BR-06, BR-15,
  §7.7.
- **INV-F-04. Отклики.** Уникальность `(event_id, user_id)`
  (`uq_event_participants_event_user`), статус `GOING`/`CANCELLED`
  (`ck_event_participants_status`); автор не становится участником
  автоматически; отмена меняет статус, не удаляет строку; повторный отклик
  сохраняет `created_at`; FK удаляют отклики каскадно. Ссылки: BR-06, BR-07,
  BR-08, BR-11, BR-16.
- **INV-F-05. Счётчик.** `participants_count` вычисляется как число строк
  `GOING`, не хранится; повторный отклик не увеличивает его, отмена уменьшает.
  Ссылки: BR-08, §4.3.
- **INV-F-06. Доступ и видимость.** `GET /events`, `GET /events/{event_id}` и
  `GET /sport-types` публичны; создание, изменение и удаление события — только
  автор; отклики, отмена и список участников требуют аутентификацию; все события
  публичны. Ссылки: BR-09, BR-10, RFC-003, RFC-013.
- **INV-F-07. Поиск, фильтры, сортировка и пагинация.** Время по умолчанию
  `ends_at > now`, явные границы применяются по `ends_at`/`starts_at`; круг и bbox
  задаются только целиком и не вместе, bbox использует PostGIS; `q` ищет только
  по `name` с экранированием `%`/`_`; неизвестный или неактивный
  `sport_type_id` в фильтре даёт пустую страницу; `sort`/`order` и курсор
  связаны; list-ответы — `items`, `next_cursor`, `has_more`. Ссылки: BR-17,
  BR-18, RFC-014, INV-G16.
- **INV-F-08. Схема и миграции.** Схема создаётся только Alembic (INV-G15);
  CHECK/UNIQUE/FK/индексы из §4.5, расширение PostGIS, GiST-индекс и обратимость
  downgrade; `create_all()` запрещён. Ссылки: RFC-006, INV-G15.
- **INV-F-09. Ошибки и наблюдаемость.** Ошибки — RFC-005: `error_code`,
  `message`, `details`, `trace_id`, без stack trace и SQL (INV-G19, INV-G20);
  use cases создают спаны `use_case.<имя>` и события `*.entering`/`*.completed`;
  запрещённые поля из §8.3 не логируются. Ссылки: RFC-001, RFC-002, RFC-005,
  INV-G06, INV-G07, INV-G18, INV-G19.
- **INV-F-10. Архитектурные границы.** Domain/application не импортируют
  infrastructure/presentation; SQL только в репозиториях; нет `print`,
  `os.getenv`, `time.sleep`, `create_all()` и naive datetime. Ссылки: INV-G01,
  INV-G02, INV-G05, INV-G06, INV-G09, INV-G15, INV-G17, RFC-006, RFC-012.
- **INV-F-11. Сообщество.** `community_id` необязателен при создании, требует
  участия автора; через `PATCH` не меняется; при удалении сообщества
  `ON DELETE SET NULL`. Ссылки: BR-19, FK `events.community_id`.
- **INV-F-12. API-контракт.** Схемы используют `strict=True` и
  `extra="forbid"`; публичные и защищённые пути объявлены в OpenAPI;
  `EventParticipantResponse.status` — только `GOING`; ответы не содержат
  ORM-объекты и email. Ссылки: RFC-003, INV-G03, §6.

### 9.4. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-06, INV-F-12 | `tests/integration/test_events_api.py::test_openapi_contains_event_paths`; `tests/integration/test_openapi_security.py::test_openapi_declares_bearer_and_token_auth`; `tests/integration/test_openapi_security.py::test_openapi_event_participant_status_matches_contract`; `app/presentation/schemas/events.py` | тест | подтверждено |
| AC-02 | INV-F-01…INV-F-12 | `.venv/bin/python -m pytest tests/integration/test_events_api.py tests/integration/test_events_concurrency.py tests/integration/test_openapi_security.py tests/integration/test_migrations.py tests/test_architecture.py -q --no-cov` — 44 passed | тест | подтверждено |
| AC-03 | INV-F-03 | `tests/integration/test_events_concurrency.py::test_concurrent_join_does_not_overbook` | тест | подтверждено |
| AC-04 | INV-F-03, INV-F-04, INV-F-05 | `tests/integration/test_events_api.py::test_join_leave_and_capacity`; `test_rejoin_after_cancellation`; `test_event_with_null_capacity_has_no_participant_limit`; `test_update_capacity_conflict`; `app/application/use_cases/event_participants.py` | тест | подтверждено |
| AC-05 | INV-F-01, INV-F-04 | `tests/integration/test_events_api.py::test_create_event_sets_author_and_defaults`; `test_create_event_rejects_author_in_body`; `test_update_event_partial_and_clear_nullable`; `test_author_can_join_own_event_without_autoparticipation` | тест | подтверждено |
| AC-06 | INV-F-09, INV-F-12 | `tests/integration/test_error_contract.py::test_not_found_route_has_unified_format`; `test_method_not_allowed_has_unified_format`; `tests/integration/test_events_api.py::test_join_leave_and_capacity`; `test_create_event_validates_fields`; `test_update_and_delete_event_are_author_only`; `app/presentation/api/exception_handlers.py` | тест | подтверждено |
| AC-07 | INV-F-09 | `tests/integration/test_events_api.py::test_event_workflow_logs_without_payload`; `test_event_mutation_and_participation_logs_without_payload` | тест | подтверждено |
| AC-08 | INV-F-02, INV-F-03, INV-F-04, INV-F-08 | `tests/integration/test_migrations.py::test_migrations_upgrade_check_downgrade_upgrade`; `tests/integration/test_events_api.py::test_event_db_constraints_reject_invalid_rows`; миграции `d5e6f7a8b9c0`, `e6f7a8b9c0d1` | миграция | подтверждено |
| AC-09 | INV-F-08, INV-F-12 | Ручная сверка `specs/architecture/ADR-002-data-model.md`, `specs/contracts/api-v2.md`, `specs/contracts/error-catalog.md` с §4.5 и §6.6 | ручная проверка | подтверждено |
| AC-10 | INV-F-10 | `tests/test_architecture.py::test_core_layers_do_not_import_outer_layers`; `test_app_does_not_use_forbidden_primitives`; `test_app_does_not_use_naive_datetime`; `test_routers_do_not_contain_sql`; `test_core_layers_do_not_contain_sql` | тест | подтверждено |
| AC-11 | INV-F-07 | `tests/integration/test_events_api.py::test_list_events_default_upcoming_and_explicit_time`; `test_list_events_time_filter_boundaries`; `test_search_and_filters`; `test_search_escapes_underscore_like_wildcard`; `test_geo_filter_and_distance`; `test_bbox_filter_returns_events_inside_rectangle`; `test_list_events_unknown_or_inactive_sport_type_returns_empty_page`; `test_get_finished_event_by_id` | тест | подтверждено |
| AC-12 | INV-F-07 | `tests/integration/test_events_api.py::test_list_events_sort_orders_and_cursor_binding`; `test_event_pagination_and_invalid_cursor`; `test_sport_types_are_seeded_and_sorted`; `test_sport_types_hides_inactive` | тест | подтверждено |
| AC-13 | INV-F-06 | `tests/integration/test_events_api.py::test_create_event_requires_auth`; `test_update_and_delete_event_are_author_only`; `test_anonymous_update_and_delete_event_are_unauthorized`; `test_get_event_is_public`; `test_join_leave_and_capacity`; `tests/integration/test_openapi_security.py::test_openapi_declares_bearer_and_token_auth` | тест | подтверждено |
| AC-14 | INV-F-11 | `tests/integration/test_communities_api.py::test_community_events_and_community_filter`; `test_event_survives_community_member_removal`; `test_event_community_id_cannot_be_changed_via_patch` | тест | подтверждено |
| AC-15 | INV-F-04, INV-F-05, INV-F-06 | `tests/integration/test_events_api.py::test_delete_event_cascades_participants`; `test_delete_missing_event_returns_not_found`; `test_leave_without_participation_and_missing_event`; `test_join_and_leave_after_event_end`; `test_rejoin_after_cancellation`; `test_participants_pagination` | тест | подтверждено |

## 10. Изменения в существующих документах (выполнено)

- [ADR-002](../architecture/ADR-002-data-model.md): добавлены таблицы `events`,
  `event_participants`, `sport_types`, индексы и миграция.
- [api-v2.md](../contracts/api-v2.md): добавлены префиксы `/events` и `/sport-types`,
  схемы, эндпоинты и формат страницы.
- [error-catalog.md](../contracts/error-catalog.md): добавлены новые коды ошибок и
  расширена область кода `INVALID_TIME_ZONE` на события.
- `specs/tasks/`: создана декомпозиция задач.
- `specs/features/`: статус обновлён на реализованный.

## 11. Принятые решения

1. Автор не становится участником события автоматически.
2. Модерация откликов не введена. Отклик сразу получает `GOING`.
3. Отмена события без удаления не введена. Поле `status` предложено на следующую итерацию.
4. `username` автора показывается в публичном `EventResponse`, `username` участников — авторизованным пользователям.
5. Отдельного поля `event_type` нет. Вид спорта или тип события хранит `sport_type_id`.
6. Отмена участия после окончания события запрещена.
7. Создавать событие в прошлом разрешено. По умолчанию такие события не попадают в список.
8. `max_participants = null` означает «без ограничения».
9. Поиск по прямоугольной области (`bbox`) и PostGIS реализованы. Круглый поиск сохранён.
