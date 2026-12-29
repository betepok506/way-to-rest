# FEAT-004: Группы, сообщества и федерации

## Метаданные

- **Код:** FEAT-004
- **Статус:** Implemented
- **Дата:** 2026-12-16
- **Дата ревизии:** 2026-12-28
- **Область:** backend, REST API v2
- **Связанные документы:** [FEAT-001](001-events-and-map.md),
  [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [ADR-002](../architecture/ADR-002-data-model.md),
  [RFC-010](../rfc/010-idempotency.md),
  [RFC-014](../rfc/014-pagination.md),
  [аудит](../audit/2026-12-28-spec-compliance.md)
- **План:** [004-product-mvp/03](../tasks/004-product-mvp/03-communities-federations.md)
- **Реализация:** `app/application/use_cases/communities.py`,
  `app/infrastructure/persistence/repositories/community_repository.py`,
  `app/presentation/routers/communities.py`,
  миграция `f7a8b9c0d1e2`.
- **Тесты:** `tests/integration/test_communities_api.py`.

## 1. Цель

1. Пользователь ДОЛЖЕН создавать группу, сообщество или федерацию.
2. Пользователи ДОЛЖНЫ вступать в публичное сообщество и выходить из него.
3. Владелец ДОЛЖЕН управлять ролями и передавать владение.
4. Участники ДОЛЖНЫ создавать события сообщества.

## 2. Область

| Входит | Не входит |
|---|---|
| `GROUP`, `COMMUNITY`, `FEDERATION` | Закрытые группы и приглашения |
| Публичный поиск и вступление | Заявки на вступление |
| Роли `OWNER`, `ADMIN`, `MEMBER` | Вложенные группы и федерации сообществ |
| Связь события с сообществом | События только для участников |
| Передача владения | Верификация федераций |

## 3. Данные и инварианты

### 3.1 `communities`

| Колонка | Тип | NULL | Правило |
|---|---|---|---|
| `id` | UUID | нет | PK. |
| `name` | VARCHAR(150) | нет | 1–150 символов. |
| `description` | TEXT | да | До 2000 символов. |
| `kind` | VARCHAR(20) | нет | `GROUP`, `COMMUNITY`, `FEDERATION`. |
| `owner_id` | UUID | нет | FK → `users.id`, `ON DELETE RESTRICT`. |
| `country`, `region`, `republic`, `city` | VARCHAR(100) | да | География. |
| `created_at`, `updated_at` | TIMESTAMPTZ | нет | UTC. |

- CHECK `ck_communities_kind`: `kind IN ('GROUP', 'COMMUNITY', 'FEDERATION')`.
- `kind` задаётся при создании и не меняется через `PATCH`.

### 3.2 `community_members`

| Колонка | Тип | NULL | Правило |
|---|---|---|---|
| `id` | UUID | нет | PK. |
| `community_id` | UUID | нет | FK → `communities.id`, `ON DELETE CASCADE`. |
| `user_id` | UUID | нет | FK → `users.id`, `ON DELETE CASCADE`. |
| `role` | VARCHAR(16) | нет | `OWNER`, `ADMIN`, `MEMBER`. |
| `created_at`, `updated_at` | TIMESTAMPTZ | нет | UTC. |

- UNIQUE: `(community_id, user_id)`.
- CHECK `ck_community_members_role`: `role IN ('OWNER', 'ADMIN', 'MEMBER')`.
- Частичная уникальность: `uq_community_single_owner` — один `OWNER` на
  сообщество.
- Инвариант: `OWNER`-запись соответствует `communities.owner_id`.
- Индексы: `(community_id, role)`, `(user_id)`.

### 3.3 События

- `events.community_id` — nullable FK → `communities.id`, `ON DELETE SET NULL`;
  индекс `ix_events_community_id`.
- `community_id` задаётся при создании события и не меняется через PATCH.
- `EventResponse` содержит `community_id` и `community_name`.
- `GET /events?community_id=...` фильтрует события сообщества.
- Несуществующий `community_id` возвращает пустую страницу.
- Удаление участника и удаление сообщества не удаляют события; при удалении
  сообщества `events.community_id` становится `NULL`.

### 3.4 Инварианты

- **INV-F-01.** `kind` ограничен `GROUP`/`COMMUNITY`/`FEDERATION`; после
  создания `kind` не меняется.
- **INV-F-02.** Роль участника ограничена `OWNER`/`ADMIN`/`MEMBER`.
- **INV-F-03.** Пара `(community_id, user_id)` уникальна; повторное вступление
  возвращает существующую запись (`200`), а не создаёт дубль.
- **INV-F-04.** В сообществе один `OWNER`; его запись в `community_members`
  согласована с `communities.owner_id` (частичный уникальный индекс).
- **INV-F-05.** Владелец не может быть удалён, понижен или покинуть сообщество
  без передачи владения.
- **INV-F-06.** Ролевая матрица §4: владелец управляет ролями; администратор
  не меняет роли и удаляет только `MEMBER`; изменять сообщество могут
  `OWNER`/`ADMIN`, удалять — только `OWNER`.
- **INV-F-07.** Передать владение может только `OWNER`; новый владелец —
  активный участник; прежний владелец становится `ADMIN`; передача самому
  себе даёт `422`, неучастнику или неактивному — `404`.
- **INV-F-08.** Событие с `community_id` создаёт только участник сообщества;
  нарушение даёт `403 FORBIDDEN`.
- **INV-F-09.** `events.community_id` неизменяем через PATCH; удаление события
  сообщества не требуется, события сохраняются при удалении сообщества и
  участника.
- **INV-F-10.** `GET /communities` поддерживает `q`, `kind`, `city`, `region`;
  `q` ищет по `name` без учёта регистра и экранирует `%`, `_`, `\`; `city` и
  `region` сравниваются после trim, схлопывания пробелов и `lower`.
- **INV-F-11.** Сортировка сообществ `name ASC, id ASC`; участников
  `created_at ASC, id ASC`; `limit` 1…100, по умолчанию 20; курсор привязан к
  фильтрам и при несовпадении даёт `400 INVALID_CURSOR` (`RFC-014`,
  `INV-G16`).
- **INV-F-12.** `POST /communities` требует `Idempotency-Key` (`RFC-010`).
- **INV-F-13.** Ограничения БД: `owner_id` → `users.id` `ON DELETE RESTRICT`;
  `community_members` → `communities.id` и `users.id` `ON DELETE CASCADE`;
  `events.community_id` → `communities.id` `ON DELETE SET NULL`.
- **INV-F-14.** Логи содержат `community_id`, `user_id`, `kind`; описания и
  персональные данные не логируются.
- **Сквозные:** `INV-G15` (миграции), `INV-G16` (пагинация), `INV-G17` (UTC),
  `INV-G18`–`INV-G20` (ошибки и логи), `RFC-010`, `RFC-014`.

## 4. Роли и права

| Действие | OWNER | ADMIN | MEMBER |
|---|---|---|---|
| Изменить сообщество | да | да | нет |
| Удалить сообщество | да | нет | нет |
| Назначить/снять ADMIN | да | нет | нет |
| Передать владение | да | нет | нет |
| Удалить MEMBER | да | да | нет |
| Создать событие сообщества | да | да | да |
| Покинуть сообщество | нет | да | да |

- Владелец не может быть удалён, понижен или покинуть сообщество без передачи.
- Администратор не меняет роли и не удаляет администраторов.
- Создание сообщества создаёт `OWNER`-запись.
- Удаление участника сохраняет его события.
- Удаление сообщества сохраняет события и обнуляет их `community_id`.
- Назначение `OWNER` через PATCH запрещено; владение меняется только через
  `POST /ownership`.

## 5. API

| Метод | Путь | Auth | Успех |
|---|---|---:|---:|
| POST | `/api/v2/communities` | да | 201 `CommunityResponse` |
| GET | `/api/v2/communities` | нет | 200 `CommunityPageResponse` |
| GET | `/api/v2/communities/{id}` | нет | 200 `CommunityResponse` |
| PATCH | `/api/v2/communities/{id}` | да, owner/admin | 200 `CommunityResponse` |
| DELETE | `/api/v2/communities/{id}` | да, owner | 200 `MessageResponse` |
| GET | `/api/v2/communities/{id}/members` | нет | 200 `CommunityMemberPageResponse` |
| POST | `/api/v2/communities/{id}/members` | да | 201/200 `CommunityMemberResponse` |
| DELETE | `/api/v2/communities/{id}/members/me` | да | 200 `MessageResponse` |
| PATCH | `/api/v2/communities/{id}/members/{user_id}` | да, owner | 200 `CommunityMemberResponse` |
| DELETE | `/api/v2/communities/{id}/members/{user_id}` | да, owner/admin | 200 `MessageResponse` |
| POST | `/api/v2/communities/{id}/ownership` | да, owner | 200 `CommunityResponse` |

- `POST /communities` требует `Idempotency-Key`.
- `PATCH /communities` не принимает `kind`; передача `kind` даёт
  `422 VALIDATION_ERROR`.
- `GET /communities`: `q` по имени без учёта регистра, `%`/`_`/`\`
  экранируются; фильтры `kind`, `city`, `region`; `city`/`region`
  нормализуются (trim, схлопывание пробелов, `lower`); сортировка
  `name ASC, id ASC`; `limit` 1…100, по умолчанию 20.
- `GET /communities/{id}/members`: сортировка `created_at ASC, id ASC`;
  `limit` 1…100, по умолчанию 20.
- Повторное вступление возвращает `200`.
- Ошибки: `400 IDEMPOTENCY_KEY_REQUIRED`, `400 INVALID_IDEMPOTENCY_KEY`,
  `400 INVALID_CURSOR`, `401 NOT_AUTHENTICATED`, `403 USER_INACTIVE`,
  `403 FORBIDDEN`, `404 COMMUNITY_NOT_FOUND`,
  `404 COMMUNITY_MEMBERSHIP_NOT_FOUND`, `409 COMMUNITY_OWNER_CONFLICT`,
  `422 VALIDATION_ERROR`, `429 RATE_LIMIT_EXCEEDED`.
- Передать владение может только owner; новый владелец должен быть активным
  участником, передача самому себе возвращает `422`.
- Назначить `OWNER` через `PATCH` нельзя; допустимы только `ADMIN` и `MEMBER`.

## 6. События сообщества

- Создать событие с `community_id` может только участник сообщества.
- Нарушение членства даёт `403 FORBIDDEN`.
- Автор события остаётся автором и после удаления из сообщества.
- `EventResponse` возвращает `community_id` и `community_name`.
- `PATCH /events` не принимает `community_id`; попытка изменить привязку даёт
  `422 VALIDATION_ERROR`.

## 7. Логи и трассировка

- Use cases пишут `entering/completed` и создают span.
- Логи содержат `community_id`, `user_id`, `kind`; описания и персональные данные
  не логируются.

## 8. Критерии приёмки

AC-01…AC-12 перенесены из
[task 03 §7](../tasks/004-product-mvp/03-communities-federations.md) без
изменения смысла. AC-13…AC-25 уточняют фильтры, ошибки, права и побочные
эффекты, найденные при аудите.

- **AC-01.** Пользователь создаёт группу, сообщество или федерацию.
- **AC-02.** Автор становится владельцем: `owner_id` указывает на автора,
  создана `OWNER`-запись.
- **AC-03.** Публичное сообщество можно найти и просмотреть без авторизации.
- **AC-04.** Вступление и выход работают по правилам доступа.
- **AC-05.** Владелец управляет ролями; администратор не меняет роли.
- **AC-06.** Владелец передаёт владение; прежний владелец становится
  администратором.
- **AC-07.** Владелец не может быть удалён или понижен.
- **AC-08.** Событие можно связать только с сообществом, где автор является
  участником.
- **AC-09.** События сообщества доступны через `GET /events?community_id=...`.
- **AC-10.** Несуществующий `community_id` в списке событий даёт пустую
  страницу.
- **AC-11.** Удаление сообщества не удаляет события; их `community_id`
  становится `NULL`.
- **AC-12.** Списки сообществ и участников стабильно пагинируются.
- **AC-13.** `GET /communities` поддерживает фильтры `q`, `kind`, `city`,
  `region`; `q` экранирует `%`/`_`/`\` и игнорирует регистр.
- **AC-14.** Несовпадение курсора с фильтрами или некорректный курсор дают
  `400 INVALID_CURSOR`.
- **AC-15.** Создание сообщества любого из трёх `kind` создаёт запись `OWNER`.
- **AC-16.** Администратор может редактировать сообщество и удалять `MEMBER`,
  но не менять роли, не удалять администраторов и не удалять сообщество.
- **AC-17.** Владелец не может быть удалён, понижен или покинуть сообщество.
- **AC-18.** Передача владения самому себе даёт `422`, неучастнику и
  неактивному пользователю — `404`; состояние сообщества не меняется.
- **AC-19.** Участники сортируются `created_at ASC, id ASC`; пагинация не
  теряет и не дублирует участников.
- **AC-20.** Удаление участника сохраняет созданное им событие сообщества.
- **AC-21.** `community_id` события нельзя изменить через `PATCH`.
- **AC-22.** `kind` сообщества не меняется после создания.
- **AC-23.** Назначение `OWNER` через `PATCH` запрещено; владение меняется
  только через `POST /ownership`.
- **AC-24.** Логи use cases не содержат описания сообщества и персональные
  данные.
- **AC-25.** `POST /communities` без `Idempotency-Key` даёт
  `400 IDEMPOTENCY_KEY_REQUIRED`.

## 9. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-01 | `tests/integration/test_communities_api.py::test_community_create_all_kinds` | тест | подтверждено |
| AC-02 | INV-F-03, INV-F-04 | `tests/integration/test_communities_api.py::test_community_crud_membership_and_search`, `::test_community_create_all_kinds` | тест | подтверждено |
| AC-03 | INV-F-10 | `tests/integration/test_communities_api.py::test_community_crud_membership_and_search` | тест | подтверждено |
| AC-04 | INV-F-03, INV-F-06 | `tests/integration/test_communities_api.py::test_community_crud_membership_and_search` (201, 200, 404, 409) | тест | подтверждено |
| AC-05 | INV-F-02, INV-F-06 | `tests/integration/test_communities_api.py::test_community_roles_and_ownership_transfer`, `::test_admin_can_edit_and_remove_member_but_not_manage_roles_or_admins` | тест | подтверждено |
| AC-06 | INV-F-07 | `tests/integration/test_communities_api.py::test_community_roles_and_ownership_transfer`, `::test_transfer_ownership_by_non_owner_is_forbidden` (ADMIN и MEMBER получают `403 FORBIDDEN`, состояние не меняется) | тест | подтверждено |
| AC-07 | INV-F-05 | `tests/integration/test_communities_api.py::test_owner_cannot_be_removed_demoted_or_leave` | тест | подтверждено |
| AC-08 | INV-F-08 | `tests/integration/test_communities_api.py::test_community_events_and_community_filter` | тест | подтверждено |
| AC-09 | INV-F-09 | `tests/integration/test_communities_api.py::test_community_events_and_community_filter` | тест | подтверждено |
| AC-10 | INV-F-09 | `tests/integration/test_communities_api.py::test_community_events_and_community_filter` | тест | подтверждено |
| AC-11 | INV-F-09, INV-F-13 | `tests/integration/test_communities_api.py::test_community_events_and_community_filter`; `migrations/versions/f7a8b9c0d1e2_add_product_mvp.py` (FK `ON DELETE SET NULL`) | тест | подтверждено |
| AC-12 | INV-F-11 | `tests/integration/test_communities_api.py::test_community_members_pagination_order_and_cursor`, `::test_community_list_sorted_by_name`, `::test_community_list_cursor_binds_filters`, `::test_community_members_of_missing_community_returns_404` | тест | подтверждено |
| AC-13 | INV-F-10 | `tests/integration/test_communities_api.py::test_community_create_all_kinds` (`kind`), `::test_community_search_escapes_wildcards_and_ignores_case` (`q`, `%` и `_`), `::test_community_search_escapes_backslash` (`\\`), `::test_community_filters_city_region_and_combination` (`city`/`region` с нормализацией, сочетание с `q`/`kind`) | тест | подтверждено |
| AC-14 | INV-F-11 | `tests/integration/test_communities_api.py::test_community_list_cursor_binds_filters`, `::test_community_long_name_cursor_roundtrip` | тест | подтверждено |
| AC-15 | INV-F-01, INV-F-04 | `tests/integration/test_communities_api.py::test_community_create_all_kinds` | тест | подтверждено |
| AC-16 | INV-F-06 | `tests/integration/test_communities_api.py::test_admin_can_edit_and_remove_member_but_not_manage_roles_or_admins` | тест | подтверждено |
| AC-17 | INV-F-05 | `tests/integration/test_communities_api.py::test_owner_cannot_be_removed_demoted_or_leave` | тест | подтверждено |
| AC-18 | INV-F-07 | `tests/integration/test_communities_api.py::test_transfer_ownership_rejects_self_non_member_and_inactive` | тест | подтверждено |
| AC-19 | INV-F-11 | `tests/integration/test_communities_api.py::test_community_members_pagination_order_and_cursor` | тест | подтверждено |
| AC-20 | INV-F-09 | `tests/integration/test_communities_api.py::test_event_survives_community_member_removal` | тест | подтверждено |
| AC-21 | INV-F-09 | `tests/integration/test_communities_api.py::test_event_community_id_cannot_be_changed_via_patch` | тест | подтверждено |
| AC-22 | INV-F-01 | `tests/integration/test_communities_api.py::test_community_kind_cannot_be_changed_via_patch` (`PATCH` с `kind` даёт `422 VALIDATION_ERROR`, значение и имя не меняются) | тест | подтверждено |
| AC-23 | INV-F-05, INV-F-07 | `tests/integration/test_communities_api.py::test_member_role_patch_rejects_owner` (`role: OWNER` через `PATCH` даёт `422`, роли и `owner_id` не меняются) | тест | подтверждено |
| AC-24 | INV-F-14 | `tests/integration/test_communities_api.py::test_community_use_cases_log_without_descriptions_or_pii` (RecordingLogger: entering/completed, только id/kind/счётчики, без описаний, города, email и username) | тест | подтверждено |
| AC-25 | INV-F-12 | `tests/integration/test_communities_api.py::test_community_create_requires_idempotency_key` | тест | подтверждено |

## 10. Пробелы и открытые вопросы

Открытых пробелов нет: AC-13, AC-22, AC-23 и AC-24 закрыты интеграционными
тестами (см. §9). Дополнительно тестами подтверждены фильтры `city`/`region`
с нормализацией и в сочетании с `q`/`kind`, экранирование `\` в `q`,
неизменяемость `kind`, запрет назначения `OWNER` через `PATCH`, передача
владения не-владельцем (`403`), `GET /communities/{id}/members` для
несуществующего сообщества (`404`) и логирование всех community use cases
без описаний и персональных данных.
