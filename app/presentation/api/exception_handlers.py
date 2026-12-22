# RFC-005: глобальные обработчики ошибок.
# INV-G19: клиент никогда не получает stack trace; INV-G20: ошибки логируются с trace_id.

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppError
from app.infrastructure.logging import get_logger
from app.presentation.api.error_payload import error_payload

logger = get_logger(__name__)


def _validation_details(exc: RequestValidationError) -> list[dict[str, object]]:
    """RFC-005/INV-05-04: только loc и msg — без input/ctx (там могут быть пароли)."""
    return [{"loc": list(err["loc"]), "msg": err["msg"]} for err in exc.errors()]


_HTTP_ERROR_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "NOT_AUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    429: "RATE_LIMIT_EXCEEDED",
}


def register_exception_handlers(app: FastAPI) -> None:
    # RFC-005: порядок регистрации — от частного к общему.
    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = _validation_details(exc)
        logger.warning(
            "validation.failed",
            path=request.url.path,
            details=details,
        )
        return JSONResponse(
            status_code=422,
            content=error_payload(
                "VALIDATION_ERROR",
                "Ошибка валидации данных",
                {"errors": details},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        error_code = _HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR")
        logger.warning(
            "http.error",
            path=request.url.path,
            status_code=exc.status_code,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(error_code, str(exc.detail)),
            headers=exc.headers,
        )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        # INV-G20: trace_id добавляется логгером. 4xx — ожидаемые ошибки (warning),
        # 5xx — с полным стеком (error + exc_info).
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

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled_error",
            path=request.url.path,
            exc_info=True,
        )
        return JSONResponse(
            status_code=500,
            content=error_payload("INTERNAL_ERROR", "Внутренняя ошибка системы"),
        )
