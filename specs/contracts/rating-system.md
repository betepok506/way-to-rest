# Контракт рейтинговой системы (FEAT-015)

Базовый префикс: `/api/v2`. Формат ошибок — RFC-005, см.
[error-catalog.md](error-catalog.md). Все даты — UTC (RFC-008).
Старый контракт рейтингов по минутам — [api-v2.md](api-v2.md), раздел
`ratings`.

## 1. Общие типы

```json
{
  "kind": "RUNNING",
  "sport": "RUNNING | ALL",
  "metric": "duration_minutes",
  "category": {"code": "AMATEUR", "name": "Любитель"},
  "title": {"name": "Продвинутый", "color": "#2563EB"}
}
```

`kind` — `RUNNING | GYM | CYCLING | SWIMMING | WALKING | HIKING | OTHER`.
`sport` дополнительно допускает `ALL` (только для титулов).
`metric` — `duration_minutes | moving_time_seconds | distance_km |
calories | average_heart_rate | max_heart_rate | elevation_gain_m |
average_speed_kmh | max_speed_kmh | total_volume_kg`.

## 2. Публичные рейтинги

### 2.1. Таблица лидеров

`GET /api/v2/rankings/leaderboard`

Параметры query:

| Параметр | Тип | Обязателен | Описание |
|---|---|---|---|
| `kind` | `WorkoutKind` | нет | Вид тренировки; нет — все виды (`ALL`) |
| `category` | string, 2..32 | нет | Код категории профиля |
| `city` | string, 1..100 | нет | Город профиля (нормализуется) |
| `q` | string, 1..100 | нет | Поиск по нику/ФИО |
| `limit` | int, 1..100 | нет | По умолчанию 20 |
| `cursor` | string | нет | Cursor предыдущей страницы |

Ответ `200`:

```json
{
  "items": [
    {
      "user_id": "00000000-0000-0000-0000-000000000001",
      "username": "runner_ivan",
      "full_name": "Иванов Иван Иванович",
      "category": {"code": "AMATEUR", "name": "Любитель"},
      "city": "Москва",
      "rating": 542,
      "position": 1,
      "title": {"name": "Продвинутый", "color": "#2563EB"}
    }
  ],
  "next_cursor": null,
  "has_more": false,
  "window_days": 90
}
```

- `items` отсортированы по `rating DESC, user_id ASC`.
- Попадают только активные пользователи с `rating > 0`.
- `position` — место внутри выбранных `kind`, `category`, `city`; поиск
  `q` на позицию не влияет.
- `q` разбивается на слова; каждое слово ищется как подстрока без учёта
  регистра по `username` и полям ФИО, должны совпасть все слова.
- `full_name`, `city`, `category`, `title` могут быть `null`.
- При изменении фильтров со старым `cursor` — `400 INVALID_CURSOR`.

Ошибки: `400 INVALID_CURSOR`, `422 VALIDATION_ERROR`,
`429 RATE_LIMIT_EXCEEDED`.

### 2.2. Метаданные фильтров

`GET /api/v2/rankings/meta`

```json
{
  "categories": [
    {"code": "AMATEUR", "name": "Любитель"},
    {"code": "PROFESSIONAL", "name": "Профессионал"}
  ],
  "cities": ["Казань", "Москва"],
  "window_days": 90,
  "history_days": 180
}
```

`cities` — непустые города активных пользователей, без дублей,
отсортированы. Категории — по `sort_order`.

### 2.3. Рейтинг пользователя и история

`GET /api/v2/rankings/users/{username}`

Параметры query: `kind` (необязателен).

Ответ `200`:

```json
{
  "username": "runner_ivan",
  "kind": "ALL",
  "rating": 542,
  "position": 12,
  "title": {"name": "Продвинутый", "color": "#2563EB"},
  "window_days": 90,
  "history_days": 180,
  "history": [
    {"date": "2026-07-03", "rating": 0},
    {"date": "2026-12-29", "rating": 542}
  ],
  "achievements": [
    {
      "code": "FIRST_WORKOUT",
      "title": "Первая тренировка",
      "description": "Завершите первую тренировку",
      "color": "#0369A1",
      "unlocked": true,
      "progress": 3,
      "target": 1
    }
  ]
}
```

- `position` — место среди всех активных пользователей по выбранному виду;
  `null`, если `rating = 0`.
- `history` содержит по одной точке на каждый день (UTC) от
  `today - history_days + 1` до сегодня включительно.
- Для тренировок старше начала истории учитывается только их вклад в
  скользящее окно на первую дату.
- Неизвестный или неактивный пользователь — `404 USER_NOT_FOUND`.

Ошибки: `404 USER_NOT_FOUND`, `422 VALIDATION_ERROR`,
`429 RATE_LIMIT_EXCEEDED`.

## 3. Администрирование

Все маршруты требуют `Authorization: Bearer <access>` или
`Authorization: Token <api-key>`. Без токена — `401 NOT_AUTHENTICATED`,
не админ — `403 ADMIN_REQUIRED`. Список администраторов — env
`ADMIN_USERNAMES` (через запятую, сравнение без учёта регистра).

### 3.1. Общее

`GET /api/v2/admin/overview`

```json
{"users_count": 120, "active_users_count": 114}
```

`users_count` — все зарегистрированные пользователи.

### 3.2. Коэффициенты видов

`GET /api/v2/admin/sport-fields?sport=RUNNING`

```json
{
  "items": [
    {
      "id": "20000000-0000-4000-8000-000000000001",
      "sport": "RUNNING",
      "metric": "duration_minutes",
      "coefficient": 0.5,
      "created_at": "2026-12-29T12:00:00Z",
      "updated_at": "2026-12-29T12:00:00Z"
    }
  ],
  "next_cursor": null,
  "has_more": false
}
```

`POST /api/v2/admin/sport-fields`

```json
{"sport": "RUNNING", "metric": "average_heart_rate", "coefficient": 0.01}
```

`201` — созданное поле; `409 RATING_FIELD_EXISTS` при дубле
`(sport, metric)`; `422 VALIDATION_ERROR` для неизвестного вида/метрики или
коэффициента вне диапазона `0..1000000`.

`PATCH /api/v2/admin/sport-fields/{field_id}`

```json
{"coefficient": 0.02}
```

`200` — поле; `404 RATING_FIELD_NOT_FOUND`.

`DELETE /api/v2/admin/sport-fields/{field_id}` → `200` `MessageResponse`; `404` если нет.

Метрика поля не редактируется: чтобы сменить метрику, поле удаляют и
создают заново.

### 3.3. Категории участников

`GET /api/v2/admin/categories`

```json
{
  "items": [
    {
      "id": "10000000-0000-4000-8000-000000000001",
      "code": "AMATEUR",
      "name": "Любитель",
      "coefficient": 1.0,
      "sort_order": 1,
      "created_at": "2026-12-29T12:00:00Z",
      "updated_at": "2026-12-29T12:00:00Z"
    }
  ],
  "next_cursor": null,
  "has_more": false
}
```

`POST /api/v2/admin/categories`

```json
{"code": "MS", "name": "Мастер спорта", "coefficient": 1.35}
```

`code` — `[A-Za-z][A-Za-z0-9_]{1,31}`, приводится к верхнему регистру.
`name` — 1..100, `coefficient` — `> 0` и `<= 1000000`.
`201` — категория; `409 PARTICIPANT_CATEGORY_EXISTS` при дубле кода/имени.

`PATCH /api/v2/admin/categories/{category_id}` — `{"name"?, "coefficient"?}`;
`200`; `404 PARTICIPANT_CATEGORY_NOT_FOUND`; `409` при дубле имени.

`DELETE /api/v2/admin/categories/{category_id}` → `200` `MessageResponse`;
`409 PARTICIPANT_CATEGORY_IN_USE`, если категория назначена хотя бы одному
профилю; `404` если нет.

### 3.4. Титулы

`GET /api/v2/admin/rating-titles?sport=RUNNING` (`sport` — вид или `ALL`)

```json
{
  "items": [
    {
      "id": "30000000-0000-4000-8000-000000000001",
      "sport": "RUNNING",
      "title": "Новичок",
      "color": "#6B7280",
      "min_points": 0,
      "created_at": "2026-12-29T12:00:00Z",
      "updated_at": "2026-12-29T12:00:00Z"
    }
  ],
  "next_cursor": null,
  "has_more": false
}
```

`POST /api/v2/admin/rating-titles`

```json
{"sport": "RUNNING", "title": "Новичок", "color": "#6B7280", "min_points": 0}
```

`201`; `409 RATING_TITLE_EXISTS` при дубле `(sport, min_points)` или
`(sport, title)`; `422 VALIDATION_ERROR` для цвета не `#RRGGBB` или
отрицательного порога.

`PATCH /api/v2/admin/rating-titles/{title_id}` — любые из `title`, `color`,
`min_points`; `200`; `404 RATING_TITLE_NOT_FOUND`; `409` при дубле.

`DELETE /api/v2/admin/rating-titles/{title_id}` → `200` `MessageResponse`.

## 4. Профиль и связанные изменения

`GET /api/v2/user/me` дополнительно возвращает `is_admin` (boolean).

`GET /api/v2/user/me` и `PATCH /api/v2/user/profile` возвращают в `profile`
поля:

```json
{
  "first_name": "Иван",
  "last_name": "Иванов",
  "middle_name": "Иванович",
  "category": {"code": "AMATEUR", "name": "Любитель"}
}
```

`PATCH /api/v2/user/profile` принимает `first_name`, `last_name`,
`middle_name` (до 100, можно очистить через `clear_fields`) и `category`
(код существующей категории). Неизвестная категория — `422 VALIDATION_ERROR`.

`GET /api/v2/users/{username}` дополнительно возвращает `first_name`,
`last_name`, `middle_name`, `full_name` (строка «Фамилия Имя Отчество» или
`null`) и `category` (`{code, name} | null`). Email, часовой пояс и
служебные поля не раскрываются.

## 5. Ошибки

Новые коды: `ADMIN_REQUIRED`, `RATING_FIELD_NOT_FOUND`,
`RATING_FIELD_EXISTS`, `PARTICIPANT_CATEGORY_NOT_FOUND`,
`PARTICIPANT_CATEGORY_EXISTS`, `PARTICIPANT_CATEGORY_IN_USE`,
`RATING_TITLE_NOT_FOUND`, `RATING_TITLE_EXISTS`.
