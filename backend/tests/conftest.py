import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from backend.core.config import get_settings
from backend.core.models import User

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]

try:
    BASE_DATABASE_URL = make_url(get_settings().database_url)
except Exception:
    pytest.exit("Unable to read DATABASE_URL for tests.", returncode=4)

BASE_DATABASE_NAME = BASE_DATABASE_URL.database
if not BASE_DATABASE_NAME:
    pytest.exit("DATABASE_URL must include a database name for tests.", returncode=4)

TEST_DATABASE_NAME = f"{BASE_DATABASE_NAME}_test"


def _require_test_database(database_name: str) -> None:
    if not database_name.endswith("_test"):
        pytest.exit("Safety check failed: test database name must end with '_test'.", returncode=4)


_require_test_database(TEST_DATABASE_NAME)

TEST_DATABASE_URL = BASE_DATABASE_URL.set(database=TEST_DATABASE_NAME)


def _set_alembic_url(config: Config, url: URL) -> None:
    serialized_url = url.render_as_string(hide_password=False).replace("%", "%%")
    config.set_main_option("sqlalchemy.url", serialized_url)


async def _create_test_database_if_missing() -> None:
    _require_test_database(TEST_DATABASE_NAME)

    admin_url = TEST_DATABASE_URL.set(database="postgres")
    admin_engine = create_async_engine(
        admin_url,
        isolation_level="AUTOCOMMIT",
        poolclass=NullPool,
    )
    try:
        async with admin_engine.connect() as connection:
            exists = await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :database_name"),
                {"database_name": TEST_DATABASE_NAME},
            )
            if not exists:
                quoted_name = connection.dialect.identifier_preparer.quote(TEST_DATABASE_NAME)
                await connection.execute(text(f"CREATE DATABASE {quoted_name}"))
    finally:
        await admin_engine.dispose()


@pytest_asyncio.fixture(scope="session")
async def test_engine() -> AsyncIterator[AsyncEngine]:
    await _create_test_database_if_missing()

    alembic_config = Config(str(REPOSITORY_ROOT / "backend" / "alembic.ini"))
    _set_alembic_url(alembic_config, TEST_DATABASE_URL)
    await asyncio.to_thread(command.upgrade, alembic_config, "head")

    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def session(test_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with test_engine.connect() as connection:
        outer_transaction = await connection.begin()
        test_session = AsyncSession(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        try:
            yield test_session
        finally:
            await test_session.close()
            await outer_transaction.rollback()


@pytest.fixture
def make_user(session: AsyncSession) -> Callable[..., Awaitable[User]]:
    next_tg_id = 1

    async def create_user(**values: Any) -> User:
        nonlocal next_tg_id
        next_tg_id += 1
        user = User(tg_id=next_tg_id, **values)
        session.add(user)
        await session.flush()
        return user

    return create_user
