"""RFC-009: use case проверки готовности приложения (readiness)."""

import asyncio
from dataclasses import dataclass

from app.application.observability import Logger
from app.application.ports import DatabaseProbe


@dataclass(frozen=True, slots=True)
class ReadinessResult:
    """Результат проверки готовности: БД доступна или нет."""

    ready: bool


class CheckReadinessUseCase:
    """RFC-009: пингует БД с таймаутом; ошибки логируются без деталей нарушения."""

    def __init__(
        self,
        probe: DatabaseProbe,
        logger: Logger,
        timeout_seconds: float,
    ) -> None:
        self._probe = probe
        self._logger = logger
        self._timeout_seconds = timeout_seconds

    async def execute(self) -> ReadinessResult:
        try:
            await asyncio.wait_for(self._probe.ping(), timeout=self._timeout_seconds)
        except Exception:
            # RFC-009/INV-05: клиент не получает стектрейс, только безопасный 503.
            self._logger.error("ready.db_check_failed", exc_info=True)
            return ReadinessResult(ready=False)
        return ReadinessResult(ready=True)
