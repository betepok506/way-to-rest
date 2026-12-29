# 002: Реализация FEAT-001 (события и поиск по карте)

## Метаданные

- **Статус:** Done
- **Дата:** 2026-12-15
- **Спецификация:** [FEAT-001](../features/001-events-and-map.md)
- **Связанные документы:** [ADR-002](../architecture/ADR-002-data-model.md),
  [api-v2.md](../contracts/api-v2.md),
  [error-catalog.md](../contracts/error-catalog.md)

## План

### 1. Domain и application-контракты

- [x] Добавить `AccessType`, `ParticipantStatus`, `SportType`, `Event`, `EventParticipant`.
- [x] Добавить DTO, команды и фильтры событий.
- [x] Добавить порты `EventRepository` и `SportTypeRepository`.
- [x] Добавить кодек курсоров и geo-утилиту.

### 2. Use cases

- [x] `CreateEventUseCase`.
- [x] `GetEventUseCase`.
- [x] `ListEventsUseCase`.
- [x] `UpdateEventUseCase`.
- [x] `DeleteEventUseCase`.
- [x] `JoinEventUseCase`.
- [x] `LeaveEventUseCase`.
- [x] `ListEventParticipantsUseCase`.
- [x] `ListSportTypesUseCase`.
- [x] Логирование и бизнес-спаны.

### 3. Persistence и миграция

- [x] ORM-модели `SportTypeORM`, `EventORM`, `EventParticipantORM`.
- [x] Миграция с таблицами, CHECK-ограничениями, индексами и seed справочника.
- [x] `SqlEventRepository`.
- [x] `SqlSportTypeRepository`.
- [x] Блокировки, keyset-пагинация, геофильтр и подсчёт участников.

### 4. Presentation

- [x] Схемы запросов, ответов и query-параметров.
- [x] Роутеры событий и справочника.
- [x] DI-фабрики use cases.
- [x] Подключение роутеров в `main.py`.
- [x] Проверка OpenAPI и формата ошибок.

### 5. Тесты

- [x] CRUD и права доступа.
- [x] Валидация.
- [x] Фильтры, поиск, время, гео и пагинация.
- [x] Отклики, вместимость, завершение и список участников.
- [x] Гонка откликов.
- [x] Контракт ошибок и логирование.

### 6. Документация и проверка

- [x] Обновить ADR-002.
- [x] Обновить `specs/contracts/api-v2.md`.
- [x] Обновить `specs/contracts/error-catalog.md`.
- [x] Отметить FEAT-001 как реализуемую.
- [x] Пройти `pytest`, `ruff`, `mypy`, `alembic check`.

## Критерии готовности

- Все задачи плана закрыты.
- Новые тесты проходят.
- Старые тесты не сломаны.
- Схема БД создаётся миграцией и совпадает с ORM.
- Ответы и ошибки соответствуют контрактам.
- Логи не содержат запрещённых данных.
