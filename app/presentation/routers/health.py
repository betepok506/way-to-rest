# RFC-009: health checks — liveness (/health) и readiness (/ready) с реальной проверкой БД.
# INV-G02/INV-003-01/INV-06-03: роутер тонкий, SQL и таймаут — в use case и адаптере.

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.presentation.api.dependencies import CheckReadinessUseCaseDep

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness: процесс жив")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", summary="Readiness: БД доступна", response_model=None)
async def ready(
    use_case: CheckReadinessUseCaseDep,
) -> dict[str, str] | JSONResponse:
    result = await use_case.execute()
    if not result.ready:
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "error"})
    return {"status": "ok", "database": "up"}
