# RFC-005: Стандартизированная обработка ошибок.
# В сервисах запрещено выбрасывать Exception/ValueError — только AppError-наследники.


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


class InfraError(AppError):
    """Ошибки инфраструктуры (5xx)."""

    def __init__(
        self,
        error_code: str = "INFRA_ERROR",
        details: object | None = None,
    ) -> None:
        super().__init__(error_code, "Внутренняя ошибка системы", 500, details)
