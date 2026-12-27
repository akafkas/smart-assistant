"""Fixtures for the storage and feedback tests."""
from uuid import uuid4

import fakeredis
import pytest
import pytest_asyncio
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.conftest import TEST_PG_URL, require_service
from vector_backend.storage.pg import alembic_config, sync_pg_url
from vector_backend.storage.postgres_history_repository import PostgresHistoryRepository
from vector_backend.storage.redis_history_repository import RedisHistoryRepository
from vector_backend.storage.tee_repository import TeeRepository


def require_test_url(config) -> str:
    """Helper: return the test database URL, or stop if its name does not end in _test."""
    require_service(config, "postgres")
    if not (make_url(TEST_PG_URL).database or "").endswith("_test"):
        pytest.exit("TEST_PG_URL must name a database ending in _test", returncode=2)
    return TEST_PG_URL


@pytest.fixture(scope="session")
def pg_url(pytestconfig) -> str:
    """URL of the test database, migrated to the latest schema."""
    url = require_test_url(pytestconfig)
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
def empty_database_url(pytestconfig):
    """A new, empty database that is dropped after the test."""
    url = make_url(require_test_url(pytestconfig))
    name = f"migrations_{uuid4().hex[:12]}_test"
    admin = create_engine(sync_pg_url(url.render_as_string(hide_password=False)),
                          isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    yield url.set(database=name).render_as_string(hide_password=False)
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def pg_engine(pg_url):
    """Database engine for one test."""
    # NullPool: tests use more than one event loop, and asyncpg connections
    # cannot move between loops.
    return create_async_engine(pg_url, poolclass=NullPool, hide_parameters=True)


@pytest.fixture
def pg_repo(pg_engine):
    """PostgreSQL repository on the test database."""
    return PostgresHistoryRepository(pg_engine)


@pytest.fixture
def redis_repo():
    """Redis repository on an empty in-memory Redis."""
    return RedisHistoryRepository(redis_client=fakeredis.FakeAsyncRedis())


@pytest.fixture(params=["redis", "pg"])
def tee_repo(request, redis_repo, pg_repo):
    """Dual writes, once with each store as the read source."""
    if request.param == "redis":
        return TeeRepository(primary=redis_repo, secondary=pg_repo)
    return TeeRepository(primary=pg_repo, secondary=redis_repo)


@pytest.fixture
def ids() -> tuple[str, str]:
    """A user and thread that no other test uses."""
    return f"user-{uuid4()}", str(uuid4())


@pytest_asyncio.fixture
async def fetch(pg_engine):
    """Run a query directly against PostgreSQL."""
    async def run(sql: str, **params):
        """Run one query and return all rows."""
        async with pg_engine.connect() as connection:
            return (await connection.execute(text(sql), params)).all()
    return run
