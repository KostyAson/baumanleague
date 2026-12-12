import os
from collections.abc import AsyncIterator

# Тестовые настройки задаются до импорта приложения (settings читаются при импорте)
os.environ.setdefault("JWT_SECRET", "test-secret-key-that-is-long-enough-for-hs256-0123456789")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
