# RFC-001/RFC-012/INV-G10: инфраструктурные проверки логирования и секретов.

from pathlib import Path

from opentelemetry.sdk.trace import TracerProvider
from pydantic import SecretStr

from app.infrastructure.logging import _add_trace_context, _drop_reserved_keys
from app.infrastructure.security.jwt import JwtTokenIssuer


def test_drop_reserved_keys_cannot_be_overridden_from_outside() -> None:
    event_dict = {
        "event": "app.startup",
        "trace_id": "spoofed",
        "span_id": "spoofed",
        "service": "spoofed",
        "custom": 1,
    }

    cleaned = _drop_reserved_keys(None, "info", event_dict)  # type: ignore[arg-type]

    assert cleaned == {"event": "app.startup", "custom": 1}


def test_add_trace_context_uses_active_span() -> None:
    provider = TracerProvider()
    tracer = provider.get_tracer("test.logging")
    try:
        with tracer.start_as_current_span("test.span"):
            event_dict = _add_trace_context(None, "info", {"event": "test"})  # type: ignore[arg-type]
    finally:
        provider.shutdown()

    assert len(str(event_dict["trace_id"])) == 32
    assert len(str(event_dict["span_id"])) == 16


def test_jwt_issuer_wraps_private_key_in_secret_str(tmp_path: Path) -> None:
    private_key_path = tmp_path / "jwt_private.pem"
    public_key_path = tmp_path / "jwt_public.pem"
    private_key_path.write_text("PRIVATE-KEY-MATERIAL", encoding="utf-8")
    public_key_path.write_text("PUBLIC-KEY-MATERIAL", encoding="utf-8")

    issuer = JwtTokenIssuer.from_files(private_key_path, public_key_path, 15, 24)

    # INV-G10: приватный ключ хранится как SecretStr и не раскрывается в repr/str.
    assert isinstance(issuer._private_key, SecretStr)  # noqa: SLF001
    assert issuer._private_key.get_secret_value() == "PRIVATE-KEY-MATERIAL"  # noqa: SLF001
    assert "PRIVATE-KEY-MATERIAL" not in repr(issuer._private_key)
    assert "PRIVATE-KEY-MATERIAL" not in str(issuer._private_key)
