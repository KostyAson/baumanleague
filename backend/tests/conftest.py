import os
from collections.abc import AsyncIterator
from dataclasses import dataclass

# Тестовые настройки задаются до импорта приложения (settings читаются при импорте)
os.environ.setdefault("JWT_SECRET", "test-secret-key-that-is-long-enough-for-hs256-0123456789")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.db import get_session  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture(scope="session")
async def engine() -> AsyncIterator[AsyncEngine]:
    """Схема тестовой БД пересоздаётся один раз за прогон из метаданных моделей."""
    test_engine = create_async_engine(settings.test_database_url, poolclass=NullPool)
    async with test_engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield test_engine
    await test_engine.dispose()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Сессия внутри внешней транзакции, которая откатывается после теста.

    Сервисы вызывают flush, а commit делает вызывающий код (эндпоинт), поэтому в тестах
    commit превращается в release savepoint и тоже откатывается.
    """
    async with engine.connect() as conn:
        outer = await conn.begin()
        async with AsyncSession(
            bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ) as s:
            yield s
        await outer.rollback()


@pytest.fixture
async def client(session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """HTTP-клиент к приложению на сессии текущего теста.

    `get_session` приложения переопределяется на сессию теста, поэтому: 1) API видит данные,
    созданные фабриками (они делают flush, но не commit), и 2) изменения откатываются после теста.
    `session.commit()` внутри эндпоинта в тесте превращается в release savepoint и тоже откатывается.
    """

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = override_get_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_session, None)


@dataclass
class Api:
    """Клиент и сессия теста: чтобы готовить данные и сразу обращаться к API."""

    client: AsyncClient
    session: AsyncSession


@pytest.fixture
async def api(client: AsyncClient, session: AsyncSession) -> Api:
    return Api(client=client, session=session)
