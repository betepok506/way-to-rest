# FEAT-006: Рейтинги

## Метаданные

- **Код:** FEAT-006
- **Статус:** Implemented
- **Дата:** 2026-12-16
- **Дата ревизии:** 2026-12-28
- **Область:** backend, REST API v2
- **Связанные документы:** [FEAT-004](004-communities-federations.md),
  [FEAT-005](005-workouts.md), [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [ADR-002](../architecture/ADR-002-data-model.md),
  [RFC-014](../rfc/014-pagination.md),
  [аудит](../audit/2026-12-28-spec-compliance.md)
- **План:** [004-product-mvp/05](../tasks/004-product-mvp/05-ratings.md)
- **Реализация:** `app/application/use_cases/ratings.py`,
  `app/infrastructure/persistence/repositories/rating_repository.py`,
  `app/presentation/routers/ratings.py`,
  миграция `f7a8b9c0d1e2`.
- **Тесты:** `tests/integration/test_ratings_api.py`.

## 1. Цель

1. Пользователь ДОЛЖЕН видеть свой рейтинг.
2. Рейтинг ДОЛЖЕН строиться по пользователям, городам, регионам, республикам
   и сообществам.
3. Рейтинг ДОЛЖЕН считаться по тренировкам пользователя.
4. Детали тренировок НЕ ДОЛЖНЫ раскрываться.

## 2. Область

| Входит | Не входит |
|---|---|
| `global`, `city`, `region`, `republic`, `community` | Недельные и месячные периоды |
| Сумма минут тренировок | Веса по типу и объёму |
| Позиция и cursor-пагинация | Сравнение городов между собой |
| Публичный leaderboard | История места, сезоны, награды |
| Свой рейтинг | Кэш и античит |

## 3. Формула и инварианты

- `score = SUM(workouts.duration_minutes)`.
- Период — всё время.
- Учитываются только активные пользователи.
- В публичный leaderboard попадают только пользователи с `score > 0`.
- Позиция считается по `score DESC, user_id ASC`.
- Позиция вычисляется запросом, отдельная таблица рейтинга не вводится.

### 3.1 Инварианты

- **INV-F-01.** `score` равен сумме `duration_minutes` тренировок
  пользователя за всё время; `calories` и другие поля в формулу не входят.
- **INV-F-02.** В рейтинге участвуют только активные пользователи
  (`users.is_active = true`).
- **INV-F-03.** В публичный leaderboard попадают только пользователи с
  `score > 0`; при `score = 0` позиции в `/ratings/me` равны `null`.
- **INV-F-04.** Порядок определяется `score DESC, user_id ASC`; позиции
  вычисляются `ROW_NUMBER()` и при равном score различаются по `user_id`.
- **INV-F-05.** География сравнивается по нормализованному ключу
  `(country, region, republic, city)`: trim, схлопывание пробелов, `lower`
  (не `casefold`).
- **INV-F-06.** Для `city` обязательны `country` и `city`, `region`/
  `republic` опциональны; для `region` — `country` и `region`; для
  `republic` — `country` и `republic`; для `global` и `community`
  location-параметры запрещены.
- **INV-F-07.** Пользователь без обязательных geography-полей не попадает в
  соответствующий георейтинг и получает `null` в `/ratings/me`.
- **INV-F-08.** `scope=community` содержит только участников сообщества;
  сообщество должно существовать (`404 COMMUNITY_NOT_FOUND`); учитываются
  `GROUP`, `COMMUNITY` и `FEDERATION`.
- **INV-F-09.** Cursor содержит `scope`, location-параметры, `score` и
  `user_id`; другой scope/location даёт `400 INVALID_CURSOR`; пагинация не
  теряет и не дублирует пользователей при неизменных данных.
- **INV-F-10.** Публичный ответ содержит только `user_id`, `username`,
  `score`, `position` и не раскрывает детали тренировок.
- **INV-F-11.** Рейтинг не хранится: агрегация выполняется при запросе;
  изменение профиля или тренировок отражается на следующем запросе.
- **INV-F-12.** Логи содержат только `scope`, `limit`, `result_count`,
  `has_more`; география, username, `score` и `user_id` не логируются.
- **INV-F-13.** Запрос использует `workouts` JOIN `users`, для георейтингов —
  JOIN `user_profiles`, для сообществ — JOIN `community_members`; индексы
  `workouts(user_id, started_at)`, `community_members(community_id, user_id)`
  и expression-индексы нормализованных полей профиля.
- **Сквозные:** `INV-G15` (миграции), `INV-G16` (пагинация), `INV-G17` (UTC),
  `INV-G18`–`INV-G20` (ошибки и логи), `RFC-014`.

## 4. География

- Ключ географии: нормализованные `country`, `region`, `republic`, `city`.
- Нормализация: trim, схлопывание пробелов, lower; `casefold` не
  используется.
- Для `city`: обязательны `country` и `city`; `region`/`republic` опциональны.
- Для `region`: обязательны `country` и `region`.
- Для `republic`: обязательны `country` и `republic`.
- Для `global` и `community` location-параметры запрещены.
- Пользователь без нужных полей не попадает в соответствующий георейтинг.
- `/ratings/me` для `city_position` использует `region`/`republic` профиля,
  если они заполнены; для совпадения с публичным city leaderboard клиент
  передаёт те же необязательные компоненты.
- Справочник городов и регионов не вводится; одноимённые города без
  region/republic могут объединяться.

## 5. API

| Метод | Путь | Auth | Успех | Ошибки |
|---|---|---:|---:|---:|
| GET | `/api/v2/ratings/me` | да | 200 `MyRatingResponse` | 401, 403, 429 |
| GET | `/api/v2/ratings/leaderboard` | нет | 200 `LeaderboardPageResponse` | 400, 404, 422, 429 |

### 5.1 Leaderboard

- Параметры: `scope`, `country`, `region`, `republic`, `city`, `community_id`,
  `limit`, `cursor`.
- `scope`: `global`, `city`, `region`, `republic`, `community`.
- Ответ: `items` (`user_id`, `username`, `score`, `position`), `next_cursor`,
  `has_more`.
- Cursor привязан к scope и location-параметрам.
- Для `scope=community` сообщество должно существовать; иначе
  `404 COMMUNITY_NOT_FOUND`.
- `scope=community` включает группы, сообщества и федерации.
- Рейтинг федерации — рейтинг её пользователей; федерация плоская.
- Ошибки: `400 INVALID_CURSOR`, `404 COMMUNITY_NOT_FOUND`,
  `422 VALIDATION_ERROR`, `429 RATE_LIMIT_EXCEEDED`.

### 5.2 Свой рейтинг

- Ответ: `score`, `global_position`, `city_position`, `region_position`,
  `republic_position`.
- Позиции в сообществах доступны через leaderboard.
- Если пользователь не входит в scope или score равен 0, позиция `null`.
- Позиции города/региона/республики используют текущий профиль.

## 6. Данные и индексы

- Новые таблицы не нужны.
- Агрегация выполняется по `workouts` с JOIN `users`.
- Для георейтингов используется JOIN `user_profiles`.
- Для сообществ используется JOIN `community_members`.
- Индексы: `workouts(user_id, started_at)`,
  `community_members(community_id, user_id)`.
- Expression-индексы профиля: нормализованные `country`, `region`, `republic`,
  `city`.
- Live-агрегация: между страницами score и позиции могут измениться.

## 7. Логи и приватность

- Use cases пишут `entering/completed` и создают span.
- Допустимые поля: `scope`, `limit`, `result_count`, `has_more`.
- География, username, score и `user_id` в логи не пишутся.
- Публичный ответ не раскрывает детали тренировок.

## 8. Критерии приёмки

AC-01…AC-11 перенесены из
[task 05 §8](../tasks/004-product-mvp/05-ratings.md) без изменения смысла.
AC-12…AC-19 уточняют валидацию, cursor, ничьи, нормализацию и права,
найденные при аудите.

- **AC-01.** Score равен сумме минут тренировок пользователя.
- **AC-02.** Общий рейтинг сортирует по score убыванию.
- **AC-03.** Позиция соответствует сортировке `score DESC, user_id ASC`.
- **AC-04.** Городской/региональный/республиканский рейтинг содержит только
  нужных пользователей.
- **AC-05.** Рейтинг сообщества содержит только участников сообщества.
- **AC-06.** Неактивные пользователи исключены.
- **AC-07.** Пользователи с score 0 не попадают в публичный leaderboard.
- **AC-08.** Пользователи без нужной географии получают NULL-позицию.
- **AC-09.** Пагинация не теряет и не дублирует пользователей при неизменных
  данных.
- **AC-10.** Публичный ответ не раскрывает детали тренировок.
- **AC-11.** Тесты покрывают все scope, позиции, NULL-случаи и права.
- **AC-12.** Неверный scope, отсутствие обязательных geography-параметров и
  лишние location-параметры дают `422 VALIDATION_ERROR`.
- **AC-13.** Cursor привязан к scope и location-параметрам; несовпадение даёт
  `400 INVALID_CURSOR`.
- **AC-14.** При равном score позиции различаются по `user_id ASC`.
- **AC-15.** `scope=community` включает `GROUP`, `COMMUNITY` и `FEDERATION`.
- **AC-16.** География фильтров и профиля нормализуется: trim, схлопывание
  пробелов, `lower`, без `casefold`.
- **AC-17.** `/ratings/me` требует авторизацию; неактивный пользователь
  получает `403`; при score 0 позиции равны `null`.
- **AC-18.** Изменение географии профиля отражается на следующем запросе
  рейтинга.
- **AC-19.** Логи не содержат географию, username, `score` и `user_id`.

## 9. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-01 | `tests/integration/test_ratings_api.py::test_rating_scopes_positions_and_cursor` (90 = 60 + 30), `::test_calories_do_not_affect_rating_score` | тест | подтверждено |
| AC-02 | INV-F-04 | `tests/integration/test_ratings_api.py::test_rating_scopes_positions_and_cursor` | тест | подтверждено |
| AC-03 | INV-F-04 | `tests/integration/test_ratings_api.py::test_rating_scopes_positions_and_cursor`, `::test_ties_are_ordered_by_user_id` | тест | подтверждено |
| AC-04 | INV-F-05, INV-F-07 | `tests/integration/test_ratings_api.py::test_rating_scopes_positions_and_cursor` (city/region/republic) | тест | подтверждено |
| AC-05 | INV-F-08 | `tests/integration/test_ratings_api.py::test_community_rating_and_missing_community`, `::test_community_rating_kinds_include_only_members` | тест | подтверждено |
| AC-06 | INV-F-02 | `tests/integration/test_ratings_api.py::test_inactive_users_and_zero_score_are_excluded` | тест | подтверждено |
| AC-07 | INV-F-03 | `tests/integration/test_ratings_api.py::test_inactive_users_and_zero_score_are_excluded` | тест | подтверждено |
| AC-08 | INV-F-07 | `tests/integration/test_ratings_api.py::test_my_rating_returns_null_positions_without_geography` | тест | подтверждено |
| AC-09 | INV-F-09 | `tests/integration/test_ratings_api.py::test_leaderboard_pagination_is_complete_without_duplicates` | тест | подтверждено |
| AC-10 | INV-F-10 | `app/presentation/schemas/ratings.py::LeaderboardItemResponse`; `tests/integration/test_ratings_api.py::test_rating_scopes_positions_and_cursor` | тест | подтверждено |
| AC-11 | INV-F-01…INV-F-13 | `tests/integration/test_ratings_api.py::test_rating_scopes_positions_and_cursor`, `::test_community_rating_and_missing_community`, `::test_inactive_users_and_zero_score_are_excluded`, `::test_ties_are_ordered_by_user_id`, `::test_my_rating_returns_null_positions_without_geography`, `::test_rating_cursor_is_bound_to_location`, `::test_my_rating_requires_auth_and_active_user`, `::test_community_rating_kinds_include_only_members`, `::test_geography_filters_are_trimmed_and_case_normalized`, `::test_profile_geography_change_updates_my_rating`, `::test_rating_use_cases_log_without_geography_or_pii`; права — `tests/integration/test_openapi_security.py::test_openapi_declares_bearer_and_token_auth` | тест | подтверждено |
| AC-12 | INV-F-06 | `tests/integration/test_ratings_api.py::test_leaderboard_rejects_invalid_scope_and_location_params` | тест | подтверждено |
| AC-13 | INV-F-09 | `tests/integration/test_ratings_api.py::test_rating_cursor_is_bound_to_location`, `::test_rating_scopes_positions_and_cursor` | тест | подтверждено |
| AC-14 | INV-F-04 | `tests/integration/test_ratings_api.py::test_ties_are_ordered_by_user_id` | тест | подтверждено |
| AC-15 | INV-F-08 | `tests/integration/test_ratings_api.py::test_community_rating_and_missing_community` (`GROUP`), `::test_community_rating_kinds_include_only_members` (`COMMUNITY`, `FEDERATION`) | тест | подтверждено |
| AC-16 | INV-F-05 | `tests/integration/test_ratings_api.py::test_rating_scopes_positions_and_cursor` (регистр), `::test_geography_filters_are_trimmed_and_case_normalized` (trim, схлопывание пробелов, профиль и фильтры); `app/application/use_cases/ratings.py::_normalize`, SQL `lower`/`trim` в `rating_repository.py` | тест | подтверждено |
| AC-17 | INV-F-03 | `tests/integration/test_ratings_api.py::test_my_rating_requires_auth_and_active_user` (`401`, `403`), `::test_my_rating_score_zero_returns_null_positions`; `tests/integration/test_openapi_security.py::test_openapi_declares_bearer_and_token_auth` | тест | подтверждено |
| AC-18 | INV-F-11 | `tests/integration/test_ratings_api.py::test_profile_geography_change_updates_my_rating` | тест | подтверждено |
| AC-19 | INV-F-12 | `tests/integration/test_ratings_api.py::test_rating_use_cases_log_without_geography_or_pii` | тест | подтверждено |

## 10. Пробелы и открытые вопросы

Пробелы, из-за которых статус был `Review`, закрыты автоматическими тестами:

- **AC-11 / права:** `401` без авторизации и `403 USER_INACTIVE` для
  деактивированного пользователя — тест `test_my_rating_requires_auth_and_active_user`.
- **AC-15 / INV-F-08:** рейтинг сообщества для `GROUP`, `COMMUNITY` и
  `FEDERATION` содержит только участников — `test_community_rating_and_missing_community`
  и `test_community_rating_kinds_include_only_members`.
- **AC-16 / INV-F-05:** регистр, trim и схлопывание пробелов в фильтрах и
  профиле — `test_geography_filters_are_trimmed_and_case_normalized`.
- **AC-17 / INV-F-03:** `/ratings/me` при score 0 возвращает `score: 0` и
  `null`-позиции — `test_my_rating_score_zero_returns_null_positions`.
- **AC-18 / INV-F-11:** смена географии профиля отражается на следующем
  `/ratings/me` — `test_profile_geography_change_updates_my_rating`.
- **AC-19 / INV-F-12:** логи без географии, username, score и `user_id` —
  `test_rating_use_cases_log_without_geography_or_pii`.
- Нормализация синхронизирована с task 05: используется `lower`, `casefold`
  не применяется.

Открытых вопросов нет; статус переведён в `Implemented`.
