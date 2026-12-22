# RFC-001/RFC-002/INV-003-02: порты наблюдаемости для use cases.
# Application-слой не зависит от infrastructure: logger и tracer внедряются через DI.

from contextlib import AbstractContextManager
from typing import Protocol


class Logger(Protocol):
    """Минимальный контракт логгера, достаточный use cases."""

    def info(self, event: str, **kwargs: object) -> object: ...

    def warning(self, event: str, **kwargs: object) -> object: ...

    def error(self, event: str, **kwargs: object) -> object: ...


class Span(Protocol):
    """Маркер бизнес-спана (атрибуты/статус use cases не используют)."""


class Tracer(Protocol):
    """Контракт трассировщика: только создание текущего бизнес-спана."""

    def start_as_current_span(self, name: str) -> AbstractContextManager[Span]: ...
