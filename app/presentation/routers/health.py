# RFC-009: health checks — liveness (/health) и readiness (/ready) с реальной проверкой БД.

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness: процесс жив")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", summary="Readiness: БД доступна", response_model=None)
async def ready(request: Request) -> dict[str, str] | JSONResponse:
    sessionmaker = request.app.state.sessionmaker
    try:
        async with sessionmaker() as session:
            await asyncio.wait_for(
                session.execute(text("SELECT 1")),
                timeout=request.app.state.settings.readiness_check_timeout_seconds,
            )
    except Exception:
        logger.error("ready.db_check_failed", exc_info=True)
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "error"})
    return {"status": "ok", "database": "up"}
