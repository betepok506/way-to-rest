# RFC-002: трассировка (Tempo + Langfuse). Упрощённая версия: один контур экспорта.
# INV-G07: trace_id попадает в логи автоматически через processor в logging.py.

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import TraceIdRatioBased
from opentelemetry.trace import Tracer

from app.infrastructure.logging import get_logger

logger = get_logger(__name__)

_provider: TracerProvider | None = None
_tracer: Tracer | None = None


def configure_tracing(
    *,
    service_name: str,
    environment: str,
    sample_ratio: float = 1.0,
    otlp_endpoint: str | None = None,
) -> Tracer:
    """Инициализация провайдера трассировки; идемпотентно (RFC-002-01)."""
    global _provider, _tracer
    if _provider is not None:
        return _tracer if _tracer is not None else trace.get_tracer(service_name)

    resource = Resource.create(
        {"service.name": service_name, "deployment.environment": environment}
    )
    provider = TracerProvider(resource=resource, sampler=TraceIdRatioBased(sample_ratio))

    if otlp_endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint))
            )
            logger.info("tracing.otlp_exporter_enabled", endpoint=otlp_endpoint)
        except ImportError:
            logger.warning(
                "tracing.otlp_exporter_unavailable",
                hint="установите opentelemetry-exporter-otlp-proto-http",
            )

    trace.set_tracer_provider(provider)
    _provider = provider
    # RFC-002-03: scope "<service>.app" — фильтр в Langfuse/Tempo.
    _tracer = provider.get_tracer(f"{service_name}.app")
    logger.info("tracing.configured", service=service_name, environment=environment)
    return _tracer


def get_tracer() -> Tracer:
    """Трассер для бизнес-спанов; до configure_tracing() возвращает noop-прокси."""
    if _tracer is not None:
        return _tracer
    return trace.get_tracer("waytorest.app")


def current_trace_id() -> str | None:
    """RFC-005/RFC-013: trace_id текущей активности для тела ошибки; None, если спана нет."""
    span_context = trace.get_current_span().get_span_context()
    if not span_context.is_valid:
        return None
    return format(span_context.trace_id, "032x")


def shutdown_tracing() -> None:
    global _provider, _tracer
    if _provider is not None:
        _provider.shutdown()
        _provider = None
        _tracer = None
        logger.info("tracing.shutdown")
