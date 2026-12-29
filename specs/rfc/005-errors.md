# RFC-005: Стандартизированная обработка ошибок FastAPI

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Зависимости:** RFC-001 (Логирование), RFC-002 (Трассировка), RFC-003 (FastAPI)

## 1. Контракт ответа (JSON)
Любая ошибка возвращается строго в этом формате. Поле `details` опционально.
```json
{
  "error_code": "USER_NOT_FOUND",
  "message": "Пользователь с таким ID не найден",
  "details": {"user_id": "123"},
  "trace_id": "0af7651916cd43dd8448eb211c80319c"
}
```

## 2. Иерархия исключений (`app/core/exceptions.py`)
Используй только эти классы. Не используй базовый `Exception` или `ValueError` в бизнес-логике.

```python
class AppError(Exception):
    """Базовое исключение приложения."""
    def __init__(
        self,
        error_code: str,
        message: str,
        status_code: int,
        details: object | None = None,
    ) -> None:
        self.error_code = error_code
        self.message = message
        self.status_code = status_code
        self.details = details
        super().__init__(message)

class DomainError(AppError):
    """Ошибки бизнес-логики (4xx)."""
    pass

class InfraError(AppError):
    """Ошибки инфраструктуры (5xx)."""
    def __init__(self, error_code: str = "INFRA_ERROR", details: object | None = None) -> None:
        super().__init__(error_code, "Внутренняя ошибка системы", 500, details)
```

## 3. Глобальные обработчики (`app/presentation/api/exception_handlers.py`)
Обработчики: `RequestValidationError`, `StarletteHTTPException`, `AppError`,
`Exception`. Порядок регистрации важен: от частного к общему.

```python
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppError
from app.infrastructure.logging import get_logger
from app.presentation.api.error_payload import error_payload

logger = get_logger(__name__)

_HTTP_ERROR_CODES = {
    400: "BAD_REQUEST",
    401: "NOT_AUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    429: "RATE_LIMIT_EXCEEDED",
}

# 1. Валидация Pydantic (422)
async def validation_handler(request: Request, exc: RequestValidationError):
    details = [{"loc": err["loc"], "msg": err["msg"]} for err in exc.errors()]
    logger.warning("validation.failed", path=request.url.path, details=details)
    return JSONResponse(
        status_code=422,
        content=error_payload("VALIDATION_ERROR", "Ошибка валидации данных", {"errors": details}),
    )

# 2. HTTPException фреймворка (404/405 и т.п.)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    logger.warning("http.error", path=request.url.path, status_code=exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        content=error_payload(_HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR"), str(exc.detail)),
        headers=exc.headers,
    )

# 3. Бизнес-ошибки (AppError: 4xx — warning, 5xx — error)
async def app_error_handler(request: Request, exc: AppError):
    if exc.status_code >= 500:
        logger.error(
            "app_error",
            error_code=exc.error_code,
            status_code=exc.status_code,
            path=request.url.path,
            exc_info=True,
        )
    else:
        logger.warning(
            "app_error",
            error_code=exc.error_code,
            status_code=exc.status_code,
            path=request.url.path,
        )
    return JSONResponse(
        status_code=exc.status_code,
        content=error_payload(exc.error_code, exc.message, exc.details),
    )

# 4. Глобальный перехват (5xx) - Fallback
async def unhandled_error_handler(request: Request, exc: Exception):
    # ВАЖНО: exc_info=True пишет полный stack trace в лог для SRE
    logger.error("unhandled_error", path=request.url.path, exc_info=True)
    return JSONResponse(
        status_code=500,
        content=error_payload("INTERNAL_ERROR", "Внутренняя ошибка системы"),
    )
```

Имена событий соответствуют [error-catalog.md](../contracts/error-catalog.md):
`validation.failed`, `http.error`, `app_error`, `unhandled_error`.

## 4. Регистрация (`app/presentation/main.py`)
```python
from app.presentation.api.exception_handlers import register_exception_handlers

# create_app(): регистрация всех обработчиков в одном месте.
register_exception_handlers(app)
```

## 5. Инварианты (Жесткие правила для агента)
- **INV-05-01:** Запрещено выбрасывать `Exception`, `ValueError`, `KeyError` в сервисах. Только наследники `AppError`.
- **INV-05-02:** Глобальный обработчик (`unhandled_error_handler`) ОБЯЗАН использовать `exc_info=True` при логировании.
- **INV-05-03:** Клиент НИКОГДА не получает stack trace или сырые SQL-ошибки в поле `details` или `message`.
- **INV-05-04:** В `details` ошибок валидации не должно быть PII (пароли, токены).

## 6. Пример правильного использования
```python
# app/application/use_cases/get_current_user.py
from uuid import UUID

from app.application.dtos import CurrentUserDTO
from app.core.exceptions import DomainError

async def _execute(self, user_id: UUID) -> CurrentUserDTO:
    user = await self._users.get_by_id(user_id)
    if not user:
        # Правильно: агент знает, что это перехватится и вернет 404 с trace_id
        raise DomainError("USER_NOT_FOUND", "Пользователь не найден", 404)
    
    # Неправильно: raise ValueError("No user") 
    return user
```

## Уточнение от 2026-12-15
Единый контракт распространяется также на:
- `StarletteHTTPException` (404/405 и т.п.) — `error_code` по статусу (`NOT_FOUND`,
  `METHOD_NOT_ALLOWED`, ...), тело с `trace_id`;
- ошибки middleware идемпотентности (RFC-010) — те же поля `error_code/message/details/trace_id`.
Детали валидации содержат только `loc` и `msg`; `input`/`ctx` не возвращаются и не логируются
(INV-05-04 — защита паролей и токенов).
