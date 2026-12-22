# Production fail-fast: без JWT-ключей приложение не стартует.

import pytest

from app.core.exceptions import InfraError
from app.presentation.main import create_app
from tests.conftest import build_test_settings


async def test_production_requires_jwt_keys(database_url: str, tmp_path) -> None:
    key_paths = (tmp_path / "jwt_private.pem", tmp_path / "jwt_public.pem")
    settings = build_test_settings(database_url, key_paths, environment="production")
    with pytest.raises(InfraError) as exc_info:
        create_app(settings)
    assert exc_info.value.error_code == "JWT_KEYS_MISSING"
