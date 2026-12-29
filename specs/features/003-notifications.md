# FEAT-003: In-app уведомления

## Метаданные

- **Код:** FEAT-003
- **Статус:** Implemented
- **Дата:** 2026-12-16
- **Дата ревизии:** 2026-12-28
- **Область:** backend, REST API v2
- **Связанные документы:** [FEAT-001](001-events-and-map.md),
  [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md),
  [ADR-002](../architecture/ADR-002-data-model.md),
  [RFC-010](../rfc/010-idempotency.md), [RFC-014](../rfc/014-pagination.md),
  [аудит](../audit/2026-12-28-spec-compliance.md)
- **План:** [004-product-mvp/02](../tasks/004-product-mvp/02-participation-notifications.md)
- **Реализация:** `app/application/use_cases/notifications.py`,
  `app/application/use_cases/event_notifications.py`,
  `app/infrastructure/persistence/repositories/notification_repository.py`,
  `app/presentation/routers/notifications.py`,
  `app/presentation/cli/notifications.py`,
  миграции `f7a8b9c0d1e2`, `a8b9c0d1e2f3`.
- **Тесты:** `tests/integration/test_notifications_api.py`,
  `tests/integration/test_notifications_cli.py`.

## 1. Цель

1. Пользователь ДОЛЖЕН видеть свои уведомления в inbox.
2. Автор ДОЛЖЕН получать уведомление о новом отклике.
3. Участники ДОЛЖНЫ получать уведомления об изменении события.
4. Участники ДОЛЖНЫ получать напоминание за 24 часа до события.

## 2. Область

| Входит | Не входит |
|---|---|
| In-app уведомления | Email, push, SMS |
| Типы `PARTICIPANT_JOINED`, `EVENT_UPDATED`, `EVENT_REMINDER` | Настройки уведомлений |
| Список, счётчик, отметка прочтения | Уведомления сообществ и приглашений |
| CLI-команда напоминаний | Дайджесты и периодические сводки |

## 3. Данные и инварианты

### 3.1 `notifications`

| Колонка | Тип | NULL | Правило |
|---|---|---|---|
| `id` | UUID | нет | PK. |
| `user_id` | UUID | нет | FK → `users.id`, `ON DELETE CASCADE`. |
| `kind` | VARCHAR(32) | нет | `PARTICIPANT_JOINED`, `EVENT_UPDATED`, `EVENT_REMINDER`. |
| `event_id` | UUID | да | FK → `events.id`, `ON DELETE SET NULL`. |
| `payload` | JSONB | нет | Данные для показа; формат по `kind` — §3.2. |
| `dedup_key` | VARCHAR(255) | да | Ключ дедупликации. |
| `read_at` | TIMESTAMPTZ | да | NULL — не прочитано. |
| `created_at` | TIMESTAMPTZ | нет | UTC. |

- UNIQUE: `(user_id, dedup_key)`; `dedup_key IS NULL` допустим и не
  конфликтует с другими строками.
- Индексы: `(user_id, created_at DESC)`, `(user_id, read_at)`, `(event_id)`.
- CHECK для `kind` и `payload` в БД нет: значения `kind` ограничивает enum
  `NotificationKind`, а состав `payload` — use case и API-контракт.
- Все временные значения — UTC (`INV-G17`).

### 3.2 Формат `payload`

| `kind` | Формат | Тип полей |
|---|---|---|
| `PARTICIPANT_JOINED` | `{"participant_user_id": "<uuid string>"}` | `participant_user_id`: строка UUID откликнувшегося пользователя. |
| `EVENT_UPDATED` | `{"changed_fields": ["<field>", ...]}` | `changed_fields`: список строк с именами фактически изменённых полей события. |
| `EVENT_REMINDER` | `{"starts_at": "<ISO 8601 datetime>"}` | `starts_at`: строка ISO 8601 в UTC. |

Схема ответа хранит `payload` как `dict[str, object]`; зафиксированный выше
состав полей является частью контракта для каждого `kind`.

### 3.3 Ключи дедупликации

- Отклик: `participant_join:<event>:<user>:<participant.updated_at>`.
- Напоминание: `reminder:<event>:<user>:<starts_at>`.
- Изменение события: `NULL`.

### 3.4 Инварианты

- **INV-F-01.** Уведомление создаётся только для активной учётной записи
  (`users.is_active = true`, BR-01).
- **INV-F-02.** Автор не получает уведомление о собственном отклике (BR-02).
- **INV-F-03.** `PARTICIPANT_JOINED` создаётся только при переходе участия в
  `GOING` (BR-03).
- **INV-F-04.** Повторный активный отклик не создаёт уведомление (BR-04).
- **INV-F-05.** Повторный отклик после отмены (`CANCELLED`) создаёт новое
  уведомление (BR-05).
- **INV-F-06.** `EVENT_UPDATED` создаётся только при фактическом изменении
  значения; `changed_fields` содержит только изменённые поля (BR-06).
- **INV-F-07.** `EVENT_UPDATED` получают только `GOING`-участники с активной
  записью и не действующий пользователь (BR-07).
- **INV-F-08.** Напоминание получает только `GOING`-участник с активной
  учётной записью (BR-08).
- **INV-F-09.** Окно напоминания: `now < starts_at <= now + 24h` и
  `ends_at > now` (BR-09).
- **INV-F-10.** Повторный запуск напоминаний не создаёт дубли; защита —
  UNIQUE `(user_id, dedup_key)` и `ON CONFLICT DO NOTHING` (BR-10).
- **INV-F-11.** При переносе события новый `starts_at` даёт новый ключ
  напоминания; старое уведомление сохраняется (BR-11).
- **INV-F-12.** Уведомление создаётся в той же транзакции, что и изменение
  участия или события (BR-12).
- **INV-F-13.** Удаление пользователя каскадно удаляет его уведомления:
  FK `user_id` → `users.id` `ON DELETE CASCADE`.
- **INV-F-14.** Удаление события обнуляет `event_id` и сохраняет уведомление:
  FK `event_id` → `events.id` `ON DELETE SET NULL`.
- **INV-F-15.** Формат `payload` соответствует §3.2 для каждого `kind`.
- **INV-F-16.** Пользователь видит и отмечает только свои уведомления;
  чужое или отсутствующее уведомление даёт `404 NOTIFICATION_NOT_FOUND`.
- **INV-F-17.** Список сортируется по `created_at DESC, id DESC`; курсор
  привязан к `unread_only`, несовпадение даёт `400 INVALID_CURSOR`; `limit`
  1…100, по умолчанию 20 (`RFC-014`, `INV-G16`).
- **INV-F-18.** Значения `kind` ограничены `NotificationKind`; в БД CHECK для
  `kind` и `payload` нет, состав `payload` проверяется контрактом и use case.
- **INV-F-19.** Повторная отметка прочтения не меняет `read_at`; `read-all`
  меняет только непрочитанные и возвращает число обновлённых записей.
- **INV-F-20.** CLI без `--loop` выполняет один проход, с `--loop` — цикл с
  интервалом `NOTIFICATION_REMINDER_INTERVAL_MINUTES`; после прохода tracing
  закрывается.
- **INV-F-21.** Логи use cases и CLI содержат `user_id`, `event_id`, `kind`
  и счётчики; email, `payload`, текст события и `notes` не логируются.
- **Сквозные:** `INV-G15` (миграции), `INV-G16` (пагинация), `INV-G17` (UTC),
  `INV-G18`–`INV-G20` (ошибки и логи), `RFC-010`, `RFC-014`.

## 4. Бизнес-правила

- **BR-01.** Уведомление создаётся только для активной учётной записи.
- **BR-02.** Автор не получает уведомление о собственном отклике.
- **BR-03.** Уведомление об отклике создаётся только при переходе в `GOING`.
- **BR-04.** Повторный активный отклик не создаёт уведомление.
- **BR-05.** Повторный отклик после отмены создаёт новое уведомление.
- **BR-06.** Уведомление об изменении создаётся только при фактическом изменении
  значения.
- **BR-07.** Действующий пользователь не получает уведомление о своём изменении.
- **BR-08.** Напоминание создаётся для `GOING`-участника с активной учётной записью.
- **BR-09.** Окно напоминания: `now < starts_at <= now + 24h` и `ends_at > now`.
- **BR-10.** Повторный запуск напоминаний не создаёт дубли.
- **BR-11.** При переносе события создаётся новый ключ напоминания.
- **BR-12.** Уведомление создаётся в той же транзакции, что и изменение участия
  или события.

## 5. API

### 5.1 Сводка

| Метод | Путь | Auth | Успех | Ошибки |
|---|---|---|---:|---:|
| GET | `/api/v2/notifications` | да | 200 `NotificationPageResponse` | 400, 401, 403, 422, 429 |
| GET | `/api/v2/notifications/unread-count` | да | 200 `UnreadCountResponse` | 401, 403, 429 |
| PATCH | `/api/v2/notifications/{id}/read` | да | 200 `NotificationResponse` | 401, 403, 404, 429 |
| POST | `/api/v2/notifications/read-all` | да | 200 `MarkAllNotificationsResponse` | 401, 403, 429 |

### 5.2 Поведение

- `GET /notifications` поддерживает `unread_only`, `limit`, `cursor`.
- Сортировка: `created_at DESC, id DESC`.
- `limit`: 1…100, по умолчанию 20.
- Cursor привязан к `unread_only`.
- `PATCH .../read` идемпотентен: повторное чтение возвращает уведомление.
- Чужое уведомление даёт `404 NOTIFICATION_NOT_FOUND`.
- Ошибки: `400 INVALID_CURSOR`, `401 NOT_AUTHENTICATED`, `403 USER_INACTIVE`,
  `404 NOTIFICATION_NOT_FOUND`, `422 VALIDATION_ERROR`,
  `429 RATE_LIMIT_EXCEEDED`.
- `NotificationResponse`: `id`, `kind`, `event_id`, `payload`, `read_at`,
  `created_at`.
- `UnreadCountResponse`: `unread_count`.
- `MarkAllNotificationsResponse`: `updated`.

## 6. Напоминания

- Одноразовая команда: `python -m app.presentation.cli.notifications`.
- Планировщик может запускать команду по cron или внешнему расписанию.
- Для встроенного цикла доступен флаг `--loop`; интервал задаётся
  `NOTIFICATION_REMINDER_INTERVAL_MINUTES` (по умолчанию 5 минут).
- Без `--loop` команда создаёт уведомления и завершает работу.
- Повторный запуск безопасен.

## 7. Логи и трассировка

- Use cases пишут `entering/completed` и создают span.
- Допустимые поля: `user_id`, `event_id`, `kind`, счётчики.
- Запрещено логировать email, текст события, `payload`, `notes` и содержимое
  уведомлений.

## 8. Критерии приёмки

AC-01…AC-11 перенесены из
[task 02 §8](../tasks/004-product-mvp/02-participation-notifications.md) без
изменения смысла. AC-12…AC-18 уточняют контракт данных, CLI и неявно
требуемые инварианты.

- **AC-01.** Пользователь видит только свои уведомления; чужое уведомление
  недоступно, а его отметка прочтения даёт `404 NOTIFICATION_NOT_FOUND`.
- **AC-02.** Повторный запуск напоминаний не создаёт дубли.
- **AC-03.** Автор не получает уведомление о своём отклике.
- **AC-04.** Повторный активный отклик не создаёт уведомление.
- **AC-05.** Повторный отклик после отмены создаёт новое уведомление.
- **AC-06.** Изменение события уведомляет только `GOING`-участников и не
  действующего пользователя.
- **AC-07.** No-op изменение события не создаёт уведомление.
- **AC-08.** Напоминание получают только активные `GOING`-участники в окне
  24 часов; событие вне окна уведомления не создаёт.
- **AC-09.** Прочитанные и непрочитанные уведомления разделяются: работают
  `unread_only`, `unread-count` и `read-all`.
- **AC-10.** Удаление пользователя удаляет его уведомления.
- **AC-11.** Тесты покрывают участие, список участников, уведомления и
  дедупликацию.
- **AC-12.** `payload` соответствует зафиксированному формату для каждого
  `kind`: `participant_user_id` — строка UUID, `changed_fields` — список
  строк, `starts_at` — строка ISO 8601 в UTC.
- **AC-13.** Повторная отметка прочтения идемпотентна; повторный `read-all`
  возвращает `updated = 0`.
- **AC-14.** Перенос события создаёт новое напоминание с новым `dedup_key`;
  ранее созданное напоминание сохраняется.
- **AC-15.** CLI поддерживает одноразовый запуск, `--loop` и интервал из
  настроек; после прохода закрывает tracing.
- **AC-16.** Удаление события обнуляет `event_id` его уведомлений и сохраняет
  историю уведомлений.
- **AC-17.** Уведомление создаётся в одной транзакции с изменением участия
  или события.
- **AC-18.** Логи use cases не содержат `payload`, email, текст события и
  `notes`.

## 9. Доказательства

| Критерий | Инварианты | Доказательство | Тип | Статус |
|---|---|---|---|---|
| AC-01 | INV-F-16, INV-F-17 | `tests/integration/test_notifications_api.py::test_notification_pagination_and_foreign_access`, `::test_join_rejoin_and_update_notifications` | тест | подтверждено |
| AC-02 | INV-F-10 | `tests/integration/test_notifications_api.py::test_event_reminders_are_deduplicated` | тест | подтверждено |
| AC-03 | INV-F-02 | `tests/integration/test_notifications_api.py::test_self_join_does_not_notify_author` | тест | подтверждено |
| AC-04 | INV-F-03, INV-F-04 | `tests/integration/test_notifications_api.py::test_join_rejoin_and_update_notifications` | тест | подтверждено |
| AC-05 | INV-F-05 | `tests/integration/test_notifications_api.py::test_join_rejoin_and_update_notifications` | тест | подтверждено |
| AC-06 | INV-F-07 | `tests/integration/test_notifications_api.py::test_event_update_notifies_only_going_participants`, `::test_inactive_recipient_does_not_get_notifications` | тест | подтверждено |
| AC-07 | INV-F-06 | `tests/integration/test_notifications_api.py::test_join_rejoin_and_update_notifications` (no-op PATCH) | тест | подтверждено |
| AC-08 | INV-F-01, INV-F-08, INV-F-09 | `tests/integration/test_notifications_api.py::test_reminders_window_payload_and_reschedule`, `::test_reminders_skip_inactive_and_left_participants`, `::test_inactive_recipient_does_not_get_notifications`, `::test_reminder_window_exact_boundaries` (детерминированный патч `now_utc`: `starts_at == now` и `now + 24h + 1s` — без уведомления, `now + 24h` — с уведомлением, событие в процессе идёт без напоминания; `ends_at > now` следует из `starts_at > now` и CHECK `ends_at > starts_at`) | тест | подтверждено |
| AC-09 | INV-F-19 | `tests/integration/test_notifications_api.py::test_join_rejoin_and_update_notifications`, `::test_mark_read_is_idempotent` | тест | подтверждено |
| AC-10 | INV-F-13 | `tests/integration/test_notifications_api.py::test_deleting_user_cascades_notifications`; `migrations/versions/f7a8b9c0d1e2_add_product_mvp.py` (FK `ON DELETE CASCADE`) | тест | подтверждено |
| AC-11 | INV-F-01…INV-F-20 | `tests/integration/test_events_api.py::test_join_leave_and_capacity`, `::test_rejoin_after_cancellation`, `::test_participants_pagination`; `tests/integration/test_notifications_api.py`; `tests/integration/test_notifications_cli.py` | тест | подтверждено |
| AC-12 | INV-F-15, INV-F-18 | `tests/integration/test_notifications_api.py::test_join_rejoin_and_update_notifications` (`participant_user_id`, `changed_fields`), `::test_event_update_notifies_only_going_participants`, `::test_reminders_window_payload_and_reschedule` (`starts_at`) | тест | подтверждено |
| AC-13 | INV-F-19 | `tests/integration/test_notifications_api.py::test_mark_read_is_idempotent` | тест | подтверждено |
| AC-14 | INV-F-11 | `tests/integration/test_notifications_api.py::test_reminders_window_payload_and_reschedule` | тест | подтверждено |
| AC-15 | INV-F-20 | `tests/integration/test_notifications_cli.py::test_main_runs_once_without_loop`, `::test_main_loop_uses_configured_interval`, `::test_run_once_wraps_batch_and_shuts_down_tracing`, `::test_run_forever_runs_batch_and_sleeps_configured_interval` | тест | подтверждено |
| AC-16 | INV-F-14 | `migrations/versions/f7a8b9c0d1e2_add_product_mvp.py` (FK `ON DELETE SET NULL`), `tests/integration/test_migrations.py::test_migrations_upgrade_check_downgrade_upgrade`, `tests/integration/test_notifications_api.py::test_deleting_event_keeps_notification_with_null_event_id` | тест | подтверждено |
| AC-17 | INV-F-12 | `tests/integration/test_notifications_api.py::test_join_rolls_back_when_notification_fails`, `::test_event_update_rolls_back_when_notification_fails` (сбой `NotificationRepository.add` откатывает отклик и изменение события) | тест | подтверждено |
| AC-18 | INV-F-21 | `tests/integration/test_notifications_api.py::test_notification_use_cases_log_enter_exit_without_pii` (RecordingLogger: entering/completed без `payload`, email, текста события, `notes`) | тест | подтверждено |

## 10. Пробелы и открытые вопросы

Открытых пробелов нет: AC-08, AC-16, AC-17 и AC-18 закрыты
интеграционными тестами (см. §9). Точная граница напоминания проверяется
детерминированным патчем `now_utc` в use case, откат транзакции — сбоем
`NotificationRepository.add`, логирование — `RecordingLogger` без
`payload`, email, текста события и `notes`.
