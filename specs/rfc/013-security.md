# RFC-013: Безопасность API

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/presentation/main.py`,
  `app/presentation/api/rate_limit.py`, `app/core/validation.py`
- **Зависимости:** RFC-003 (FastAPI), RFC-004 (Конфигурация), RFC-005 (Ошибки)

## 1. CORS
```python
# app/presentation/main.py (create_app)
from fastapi.middleware.cors import CORSMiddleware
from app.infrastructure.config import get_settings

cfg = settings or get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origins,  # Из .env, не "*"
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Idempotency-Key",
        "X-Request-ID",
    ],
)
```

## 2. Rate Limiting
Реализация — собственный in-memory sliding-window limiter (per-process), а не slowapi;
см. уточнение §5. Ключ лимита — client IP; фактический код находится в
`app/presentation/api/rate_limit.py`.

```python
# app/presentation/api/rate_limit.py
_EXEMPT_PATHS = frozenset({"/health", "/ready", "/docs", "/redoc", "/openapi.json"})

class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path
        if path in _EXEMPT_PATHS:
            return await call_next(request)
        limit = self._auth_limit if path.startswith(self._auth_prefixes) else self._default_limit
        allowed, retry_after = self._limiter.check(f"{scope}:{client_ip}", limit)
        if not allowed:
            return self._too_many_requests(retry_after)
        return await call_next(request)

# app/presentation/main.py
app.add_middleware(
    RateLimitMiddleware,
    default_limit=cfg.rate_limit_per_minute,
    auth_limit=cfg.auth_rate_limit_per_minute,
)
```

## 3. Input Sanitization
```python
# app/core/validation.py
import re

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]")

def sanitize_string(value: str, max_length: int = 1000) -> str:
    """Удаляет control-символы, обрезает пробелы и ограничивает длину."""
    return _CONTROL_CHARS.sub("", value).strip()[:max_length]
```

## 4. Инварианты
- **INV-13-01:** CORS `allow_origins` НЕ может быть `["*"]` в production.
- **INV-13-02:** Все публичные endpoints защищены rate limiting, кроме намеренно
  исключённых `/health`, `/ready`, `/docs`, `/redoc`, `/openapi.json` (health-пробы
  и документация). Исключения заданы `_EXEMPT_PATHS` в
  `app/presentation/api/rate_limit.py` и продублированы в `api-v2` §5.
- **INV-13-03:** Все строки от пользователя санитизируются перед сохранением в БД.
- **INV-13-04:** Пароли хешируются через `bcrypt` или `argon2`, не хранятся в plain-text.
- **INV-13-05:** JWT-токены имеют срок жизни не более 24 часов.
- **INV-13-06:** Секреты не передаются в URL (только в заголовках).

## 5. Уточнение от 2026-12-15 (production)
### Rate limiting
- **Базовый уровень.** Реализованный rate limiter — per-process in-memory sliding window
  (вместо slowapi, см. §2: без внешних зависимостей и проще для тестов).
  Он защищает один процесс/воркер; `/health`, `/ready`, `/docs`, `/redoc`,
  `/openapi.json` намеренно исключены (INV-13-02).
- **Multi-instance.** Для нескольких инстансов приложения лимиты обязаны быть общими:
  либо на API Gateway/Ingress, либо через shared-store (Redis) адаптер. Per-process лимитер
  не является распределённым и не может быть единственной защитой в кластере.
- **Retry-After** отдаётся целым числом секунд (RFC 9110).
- **PII.** Сырой IP клиента в логи не пишется; логируется усечённый SHA-256 хеш IP.
  При работе за прокси реальный IP определяется доверенной конфигурацией uvicorn/ingress
  (`forwarded_allow_ips`); приложение не доверяет произвольному `X-Forwarded-For`.
### Прочее
- В production JWT-ключи не генерируются при старте: отсутствие/неполная пара — fail-fast
  (`JWT_KEYS_MISSING` / `JWT_KEY_PAIR_INCOMPLETE`). Ключи должны приходить из секрет-хранилища.
- CORS-методы перечислены явно; `allow_origins=["*"]` в production по-прежнему запрещён (INV-G11).
- Токены доступа короткоживущие; отзыв refresh-токенов при logout не отзывает уже выданные
  access-токены до истечения их срока (компромисс stateless JWT, контролируется TTL access).
