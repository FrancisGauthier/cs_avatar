import os
from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from cs_avatar.persistence.models import Base


@pytest_asyncio.fixture
async def postgres_room_engine() -> AsyncIterator[AsyncEngine]:
    configured_url = os.environ.get("ROOM_TEST_DATABASE_URL")
    if not configured_url:
        pytest.skip("ROOM_TEST_DATABASE_URL is not configured")

    database_url = make_url(configured_url)
    if database_url.get_backend_name() != "postgresql" or database_url.drivername != (
        "postgresql+asyncpg"
    ):
        pytest.fail("ROOM_TEST_DATABASE_URL must use the postgresql+asyncpg driver")

    schema = f"room_test_{uuid4().hex}"
    quoted_schema = f'"{schema}"'
    admin_engine = create_async_engine(database_url, pool_pre_ping=True)
    schema_created = False
    test_engine: AsyncEngine | None = None
    try:
        async with admin_engine.begin() as connection:
            await connection.execute(text(f"CREATE SCHEMA {quoted_schema}"))
        schema_created = True

        test_engine = create_async_engine(
            database_url,
            pool_pre_ping=True,
            connect_args={"server_settings": {"search_path": schema}},
        )
        async with test_engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        yield test_engine
    finally:
        if test_engine is not None:
            await test_engine.dispose()
        if schema_created:
            async with admin_engine.begin() as connection:
                await connection.execute(text(f"DROP SCHEMA {quoted_schema} CASCADE"))
        await admin_engine.dispose()
