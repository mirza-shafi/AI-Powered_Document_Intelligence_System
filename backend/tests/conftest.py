import pytest

from app.core.config import get_settings


@pytest.fixture(autouse=True)
def _fresh_settings():
    """Settings are cached; clear between tests so monkeypatched env vars apply."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
