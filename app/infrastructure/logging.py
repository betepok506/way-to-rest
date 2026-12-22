# RFC-001: логирование через structlog + trace_id из OpenTelemetry.
# INV-G06: print() запрещён; INV-G07: trace_id в каждом логе; INV-G01-03: contextvars чистятся.

import logging
import sys
from collections.abc import Callable, Iterator, MutableMapping
from contextlib import contextmanager
from typing import Any

import structlog
from opentelemetry import trace

_RESERVED_KEYS: frozenset[str] = frozenset({"service", "environment", "trace_id", "span_id"})

_configured = False


def _drop_reserved_keys(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> dict[str, Any]:
    """RFC-001: ключи trace_id/span_id не могут быть перезаписаны извне."""
    for key in _RESERVED_KEYS:
        event_dict.pop(key, None)
    return dict(event_dict)


def _add_trace_context(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> dict[str, Any]:
    """RFC-001/INV-G07: добавляет trace_id/span_id из текущего спана OTEL."""
    span_context = trace.get_current_span().get_span_context()
    if span_context.is_valid:
        event_dict["trace_id"] = format(span_context.trace_id, "032x")
        event_dict["span_id"] = format(span_context.span_id, "016x")
    return dict(event_dict)


def _renderer(environment: str, log_format: str) -> Callable[..., Any]:
    if log_format == "json" or environment == "production":
        return structlog.processors.JSONRenderer()
    return structlog.dev.ConsoleRenderer(colors=sys.stdout.isatty())


def configure_logging(
    *, environment: str, level: str = "INFO", log_format: str = "console"
) -> None:
    """Вызывается один раз при старте приложения (RFC-001)."""
    global _configured
    if _configured:
        return
    _configured = True

    renderer = _renderer(environment, log_format)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            _drop_reserved_keys,
            _add_trace_context,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level.upper())),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )

    # Логи stdlib-библиотек (uvicorn и др.) — через тот же конвейер.
    stdlib_handler = logging.StreamHandler(sys.stdout)
    stdlib_handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            # RFC-001: тот же формат, что и у structlog-логов (JSON в production).
            processors=[renderer],
            foreign_pre_chain=[
                structlog.contextvars.merge_contextvars,
                _drop_reserved_keys,
                _add_trace_context,
                structlog.processors.add_log_level,
            ],
        )
    )
    root = logging.getLogger()
    if not any(isinstance(h, structlog.stdlib.ProcessorFormatter) for h in root.handlers):
        root.addHandler(stdlib_handler)
        root.setLevel(level.upper())


def get_logger(name: str) -> structlog.typing.FilteringBoundLogger:
    """Точка входа логирования: get_logger(__name__) (INV-G06)."""
    logger: structlog.typing.FilteringBoundLogger = structlog.get_logger(name)
    return logger


@contextmanager
def request_context(**context: str) -> Iterator[None]:
    """RFC-001/INV-001-03: контекст запроса через contextvars, очистка в finally."""
    structlog.contextvars.bind_contextvars(**context)
    try:
        yield
    finally:
        structlog.contextvars.clear_contextvars()
