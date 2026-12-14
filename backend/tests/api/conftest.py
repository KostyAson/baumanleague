"""Общие фикстуры тестов API."""

import pytest

from app.core.rate_limit import login_rate_limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Ограничитель частоты входа — общий на процесс: между тестами его надо очищать."""
    login_rate_limiter.clear()
    yield
    login_rate_limiter.clear()
