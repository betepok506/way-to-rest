# RFC-003/RFC-009: фабрика FastAPI-приложения — сборка всех адаптеров и DI.

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.infrastructure.config import Settings, get_settings
from app.infrastructure.geocoding.nominatim import NominatimReverseGeocoder
from app.infrastructure.logging import configure_logging, get_logger
from app.infrastructure.persistence.database import build_engine, build_sessionmaker
from app.infrastructure.security.api_keys import SecureApiKeyGenerator, Sha256ApiKeyHasher
from app.infrastructure.security.jwt import JwtTokenIssuer, ensure_key_pair
from app.infrastructure.security.password import BcryptPasswordHasher
from app.infrastructure.tracing import configure_tracing, shutdown_tracing
from app.presentation.api.body_limit import BodyLimitMiddleware
from app.presentation.api.exception_handlers import register_exception_handlers
from app.presentation.api.idempotency import (
    IdempotencyMiddleware,
    purge_expired_idempotency_keys,
)
from app.presentation.api.middleware import RequestContextMiddleware
from app.presentation.api.rate_limit import RateLimitMiddleware
from app.presentation.routers import (
    admin,
    auth,
    communities,
    events,
    geocoding,
    health,
    notifications,
    rankings,
    ratings,
    sport_types,
    token,
    user,
    users,
    workouts,
)

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    logger.info("app.startup")
    cleanup_task = asyncio.create_task(purge_expired_idempotency_keys(app.state.sessionmaker))
    try:
        yield
    finally:
        logger.info("app.shutdown")
        cleanup_task.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup_task
        await app.state.reverse_geocoder.close()
        await app.state.engine.dispose()
        shutdown_tracing()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Фабрика приложения; параметры через аргумент — тестируемость (RFC-003)."""
    cfg = settings or get_settings()
    configure_logging(
        environment=cfg.environment,
        level=cfg.log_level,
        log_format=cfg.log_format,
    )
    configure_tracing(
        service_name=cfg.app_name,
        environment=cfg.environment,
        otlp_endpoint=cfg.tracing_otlp_endpoint,
    )

    ensure_key_pair(
        cfg.jwt_private_key_path,
        cfg.jwt_public_key_path,
        allow_generate=cfg.environment != "production",
    )
    token_issuer = JwtTokenIssuer.from_files(
        cfg.jwt_private_key_path,
        cfg.jwt_public_key_path,
        cfg.jwt_access_token_minutes,
        cfg.jwt_refresh_token_hours,
    )

    engine = build_engine(cfg.database_url_plain, pool_size=cfg.db_pool_size)
    sessionmaker = build_sessionmaker(engine)

    app = FastAPI(
        title="WayToRest API",
        version="0.1.0",
        description="Платформа популяризации спорта: аутентификация, профили, API-ключи.",
        lifespan=lifespan,
        docs_url="/docs" if cfg.api_docs_enabled else None,
        redoc_url="/redoc" if cfg.api_docs_enabled else None,
        openapi_url="/openapi.json" if cfg.api_docs_enabled else None,
    )

    # Состояние приложения — единая точка DI для адаптеров (RFC-003).
    app.state.settings = cfg
    app.state.engine = engine
    app.state.sessionmaker = sessionmaker
    app.state.token_issuer = token_issuer
    app.state.password_hasher = BcryptPasswordHasher()
    app.state.api_key_generator = SecureApiKeyGenerator()
    app.state.api_key_hasher = Sha256ApiKeyHasher()
    app.state.reverse_geocoder = NominatimReverseGeocoder(
        base_url=cfg.geocoder_base_url,
        proxy=cfg.geocoder_proxy,
        user_agent=cfg.geocoder_user_agent,
        timeout_seconds=cfg.geocoder_timeout_seconds,
        min_interval_seconds=cfg.geocoder_min_interval_seconds,
        cache_ttl_seconds=cfg.geocoder_cache_ttl_seconds,
    )

    # Middleware: порядок важен. Starlette вставляет каждый add_middleware в начало
    # списка, поэтому последний добавленный — самый внешний.
    # RFC-013/INV-001-03: сначала контекст запроса (request_id в логах 429),
    # затем CORS, rate limit, idempotency. CORS снаружи limiter'а — 429 получает
    # CORS-заголовки, а preflight обрабатывается без расходования лимита.
    # RFC-010: idempotency внутри rate limit, чтобы повторы тоже считались лимитом.
    app.add_middleware(
        IdempotencyMiddleware,
        ttl_hours=cfg.idempotency_ttl_hours,
        required_operations=frozenset(cfg.idempotency_required_paths),
    )
    app.add_middleware(
        BodyLimitMiddleware,
        limit_bytes=cfg.max_body_size_bytes,
        path_limits={"/api/v2/workouts/import": cfg.workout_import_max_bytes},
    )
    app.add_middleware(
        RateLimitMiddleware,
        default_limit=cfg.rate_limit_per_minute,
        auth_limit=cfg.auth_rate_limit_per_minute,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Request-ID",
        ],
    )
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(token.router)
    app.include_router(user.router)
    app.include_router(events.router)
    app.include_router(geocoding.router)
    app.include_router(communities.router)
    app.include_router(workouts.router)
    app.include_router(ratings.router)
    app.include_router(rankings.router)
    app.include_router(admin.router)
    app.include_router(notifications.router)
    app.include_router(sport_types.router)
    app.include_router(users.router)

    return app
