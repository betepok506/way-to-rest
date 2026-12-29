# RFC-014: Пагинация и фильтрация

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/application/pagination.py`,
  `app/presentation/schemas/`, `app/presentation/routers/`
- **Зависимости:** RFC-003 (FastAPI), RFC-005 (Ошибки)

## 1. Пагинация (cursor-based для больших объемов)

Фактический контракт: каждый list-эндпоинт возвращает страницу
`{"items": [...], "next_cursor": string | null, "has_more": bool}` через собственную
Pydantic-схему `*PageResponse`, а не сырым списком. Схемы объявлены рядом с
ответами в `app/presentation/schemas/*.py`:

- `EventPageResponse`, `EventParticipantPageResponse`, `SportTypePageResponse` —
  `app/presentation/schemas/events.py`;
- `NotificationPageResponse` — `app/presentation/schemas/notifications.py`;
- `CommunityPageResponse`, `CommunityMemberPageResponse` —
  `app/presentation/schemas/communities.py`;
- `WorkoutPageResponse` — `app/presentation/schemas/workouts.py`;
- `LeaderboardPageResponse` — `app/presentation/schemas/ratings.py`.

Пример фактической реализации `GET /api/v2/events`:

```python
# app/presentation/schemas/events.py
class EventPageResponse(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    items: list[EventResponse]
    next_cursor: str | None
    has_more: bool

# app/presentation/routers/events.py
@router.get("", response_model=EventPageResponse)
async def list_events(
    params: Annotated[EventListParams, Query()],
    use_case: ListEventsUseCaseDep,
) -> EventPageResponse:
    page = await use_case.execute(...)
    return EventPageResponse(
        items=[_event_response(item) for item in page.items],
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )
```

- Кодеки непрозрачных курсоров — `app/application/pagination.py`; неверный курсор
  даёт `400 INVALID_CURSOR`.
- `limit` по умолчанию `20`, допустимый диапазон `1…100`.
- Клиент передаёт значение `next_cursor` в параметре `cursor`.
- Конкретные сортировки и привязка курсора к фильтрам перечислены в
  [api-v2](../contracts/api-v2.md) §1.

## 2. Фильтрация и сортировка

Query-модели объявляются в `app/presentation/schemas/*.py` и передаются в use case
как типизированные команды/фильтры. Приведение значений из строки запроса и
ограничения (`ge`/`le`, `Literal`, enum) задаются в Pydantic-модели.

```python
# app/presentation/schemas/events.py (фрагмент)
class EventListParams(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=False, str_strip_whitespace=True)

    q: str | None = Field(default=None, min_length=1, max_length=100)
    sport_type_id: UUID | None = None
    access_type: AccessType | None = None
    ...
    sort: EventSortField = EventSortField.STARTS_AT
    order: SortOrder = SortOrder.ASC
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=4096)
```

- Сортировка разрешена только по явно разрешённым полям (например,
  `starts_at`/`created_at` для событий).
- Cursor привязан к фильтрам и сортировке там, где это влияет на выборку
  (события — `sort`/`order`/фильтры, уведомления — `unread_only`, сообщества —
  фильтры, тренировки — фильтры, рейтинг — scope/location-параметры); несовпадение
  даёт `400 INVALID_CURSOR`.
- Фильтры объединяются по `AND`; лишние query-параметры → `422 VALIDATION_ERROR`.

## 3. Инварианты
- **INV-14-01:** Все list-endpoints возвращают страницу с полями `items`,
  `next_cursor`, `has_more` через конкретную `*PageResponse`, а не сырой список.
- **INV-14-02:** `limit` не может быть больше 100 (защита от утечки памяти).
- **INV-14-03:** Для больших таблиц (>100k записей) используется cursor-based пагинация, не offset.
- **INV-14-04:** Сортировка разрешена только по проиндексированным полям.
- **INV-14-05:** Фильтры валидируются через Pydantic (Literal, Enum).
