
# RFC-009: Health checks и graceful shutdown

## Метаданные
- **Статус:** Active
- **Дата ревизии:** 2026-12-28
- **Слой реализации:** `app/presentation/routers/health.py`,
  `app/application/use_cases/health.py`,
  `app/infrastructure/persistence/repositories/health_repository.py`
- **Зависимости:** RFC-003 (FastAPI), RFC-006 (БД)

## 1. Endpoints

Роутер тонкий: `GET /ready` вызывает use case, use case проверяет порт
`DatabaseProbe`, адаптер `SqlDatabaseProbe` выполняет `SELECT 1` через репозиторий.
SQL и таймаут не находятся в роутере (INV-G02, INV-003-01, INV-06-03).

```python
# app/presentation/routers/health.py
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.presentation.api.dependencies import CheckReadinessUseCaseDep

router = APIRouter(tags=["health"])

@router.get("/health")
async def health() -> dict[str, str]:
    """Liveness probe. k8s убивает под, если этот endpoint не отвечает."""
    return {"status": "ok"}

@router.get("/ready", response_model=None)
async def ready(use_case: CheckReadinessUseCaseDep) -> dict[str, str] | JSONResponse:
    """Readiness probe. k8s не шлет трафик, пока этот endpoint не вернет 200."""
    result = await use_case.execute()
    if not result.ready:
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "error"})
    return {"status": "ok", "database": "up"}
```

```python
# app/application/use_cases/health.py (сокращённо)
class CheckReadinessUseCase:
    async def execute(self) -> ReadinessResult:
        try:
            await asyncio.wait_for(self._probe.ping(), timeout=self._timeout_seconds)
        except Exception:
            self._logger.error("ready.db_check_failed", exc_info=True)
            return ReadinessResult(ready=False)
        return ReadinessResult(ready=True)
```

Текущие ответы:

- `200 {"status":"ok","database":"up"}` — БД доступна;
- `503 {"status":"unavailable","database":"error"}` — БД недоступна или таймаут.
  Текст исключения, stack trace и SQLSTATE клиенту не возвращаются (INV-G19);
  событие `ready.db_check_failed` логируется с `exc_info=True`.

Фактическая реализация: `CheckReadinessUseCase` в
`app/application/use_cases/health.py`, порт `DatabaseProbe` (`ping`) в
`app/application/ports.py`, адаптер `SqlDatabaseProbe` в
`app/infrastructure/persistence/repositories/health_repository.py`, DI —
`get_check_readiness_use_case` в `app/presentation/api/dependencies.py`.
Таймаут — `settings.readiness_check_timeout_seconds`.

## 2. Graceful shutdown
```python
# app/presentation/main.py
import asyncio
from contextlib import asynccontextmanager
from contextlib import suppress

@asynccontextmanager
async def lifespan(app: FastAPI):
    cleanup_task = asyncio.create_task(purge_expired_idempotency_keys(app.state.sessionmaker))
    try:
        yield
    finally:
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup_task
        await app.state.reverse_geocoder.close()
        await app.state.engine.dispose()
        shutdown_tracing()

app = FastAPI(lifespan=lifespan)
```

## 3. Инварианты
- **INV-09-01:** `/health` и `/ready` ОБЯЗАТЕЛЬНЫ. Без них k8s не сможет деплоить.
- **INV-09-02:** `/ready` проверяет реальную доступность БД; Redis — если появится в
  инфраструктуре (сейчас в проекте его нет).
- **INV-09-03:** При shutdown закрываются: фоновая очистка idempotency-ключей,
  HTTP-клиенты (`NominatimReverseGeocoder.close`), engine и tracer provider
  (`shutdown_tracing`).
- **INV-09-04:** `lifespan` используется вместо `on_event("startup")` (deprecated).
