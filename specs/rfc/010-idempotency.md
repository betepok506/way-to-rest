# RFC-010: Идемпотентность операций

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/presentation/api/idempotency.py`
- **Зависимости:** RFC-006 (БД), RFC-005 (Ошибки)

## 1. Когда применять
ОБЯЗАТЕЛЬНО для:
- Платежей и списаний
- Создания заказов/бронирований
- Отправки писем/уведомлений
- Любых POST/PUT, где повтор = дубликат

## 2. Механизм (Idempotency-Key)

Ниже — упрощённая схема; фактическая реализация — pure ASGI middleware в
`app/presentation/api/idempotency.py` с хранилищем `SqlIdempotencyStore`
(`app/infrastructure/persistence/repositories/idempotency_repository.py`).

```python
# app/presentation/api/idempotency.py
from app.infrastructure.persistence.repositories.idempotency_repository import (
    SqlIdempotencyStore,
)

class IdempotencyMiddleware:
    async def __call__(self, scope, receive, send):
        # Только POST/PUT/PATCH; для остальных методов — прозрачный проход.
        # header Idempotency-Key: 1..255 печатных ASCII-символов.
        # scope = "user:<id>" | "anon:<ip>", fingerprint = method+path+query+body.
        ...
        async with self._sessionmaker(scope)() as session:
            record = await SqlIdempotencyStore(session).get(identity, key)
        if record is not None:
            # fingerprint совпал -> сохранённый ответ; иначе 409 KEY_REUSED.
            ...
        # Резервация, выполнение запроса и сохранение ответа:
        # сохраняются только статусы < 500 и тело <= 1 МиБ.
```

## 3. Инварианты
- **INV-10-01 (уточнено 2026-12-15):** POST/PUT/PATCH для операций, явно отмеченных в feature-спеке как критичные, ТРЕБУЮТ заголовок `Idempotency-Key`. Для остальных операций заголовок поддерживается и применяется при наличии.
- **INV-10-02:** Ключ идемпотентности хранится в БД с TTL (например, 24 часа).
- **INV-10-03:** При повторном запросе с тем же ключом — возвращается СОХРАНЕННЫЙ ответ, а не выполняется операция заново.
- **INV-10-04:** Ключ идемпотентности привязывается к `user_id` (защита от подбора).

## Уточнение от 2026-12-15 (реализация и границы применения)
- **Область.** Middleware обрабатывает `POST`, `PUT`, `PATCH` при наличии корректного
  `Idempotency-Key` (1–255 печатных ASCII-символов). Если заголовка нет, запрос
  выполняется как обычно.
- **Почему не все методы обязательны.** Требовать ключ на каждом POST — ломающее
  изменение для существующих клиентов и не даёт пользы там, где повтор уже безопасен
  (например, регистрация защищена уникальными ограничениями БД и возвращает 409).
  Обязательность должна определяться риском побочного эффекта и отмечаться в feature-спеке
  конкретной операции; middleware — общий механизм для таких операций.
  Обязательные операции перечисляются в настройке `IDEMPOTENCY_REQUIRED_PATHS`;
  для них отсутствие заголовка — 400 `IDEMPOTENCY_KEY_REQUIRED`. По умолчанию
  обязательны `POST /api/v2/communities` и `POST /api/v2/workouts`;
  `POST /api/v2/user/api-key` включается настройкой.
- **Хранилище.** Таблица `idempotency_keys`: `scope` (`user:<id>` для аутентифицированных,
  `anon:<ip>` для анонимных), `key`, `request_hash` (SHA-256 от метода, пути, query и тела),
  `status_code`, `response_body`, `response_headers`, `expires_at`. Уникальность `(scope, key)`.
  TTL по умолчанию 24 часа; истёкшие записи удаляются фоновой задачей и при чтении.
- **Поведение.**
  - повтор с тем же ключом и тем же запросом → сохранённый ответ (`Idempotent-Replayed: true`);
  - тот же ключ, другой запрос → 409 `IDEMPOTENCY_KEY_REUSED`;
  - ключ зарезервирован, но ответ ещё не сохранён → 409 `IDEMPOTENCY_KEY_IN_PROGRESS`
    с `Retry-After: 1`;
  - ответы ≥500 и слишком большие (>1 МиБ) не сохраняются; резервация удаляется.
- **Обоснование привязки к scope.** Ключ не должен позволять одному пользователю
  прочитать/перехватить ответ другого; поэтому уникальность и поиск идут по паре
  `(scope, key)`, а не только по ключу.
