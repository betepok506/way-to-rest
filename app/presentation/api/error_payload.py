# RFC-005: единый контракт тела ошибки для всех обработчиков и middleware.

from app.infrastructure.tracing import current_trace_id


def error_payload(
    error_code: str, message: str, details: object | None = None
) -> dict[str, object]:
    return {
        "error_code": error_code,
        "message": message,
        "details": details,
        "trace_id": current_trace_id(),
    }
