"""Shared PostgreSQL engine and migrations. Nothing connects until first use."""
import asyncio
from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from vector_backend.config import settings
from vector_backend.libs.logging.logger import logger

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "alembic"


def make_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Return a factory for database sessions that use the given engine."""
    return async_sessionmaker(engine, expire_on_commit=False)


@lru_cache
def get_engine() -> AsyncEngine:
    """Return the shared database engine, created on first use from PG_URL."""
    if settings.pg_url is None:
        raise RuntimeError("PG_URL is not configured")
    logger.info("pg_engine_created", storage_backend="postgres")
    return create_async_engine(
        str(settings.pg_url),
        pool_size=10,
        max_overflow=5,
        pool_pre_ping=True,
        hide_parameters=True,  # keep message text out of SQL error messages
    )


async def dispose_engine() -> None:
    """Close pooled connections, if an engine was ever created."""
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
        get_engine.cache_clear()


def sync_pg_url(async_url: str) -> str:
    """Convert the runtime asyncpg URL into the psycopg2 URL used by Alembic."""
    url = make_url(async_url).set(drivername="postgresql+psycopg2")
    return url.render_as_string(hide_password=False)


def alembic_config(async_url: str | None = None) -> Config:
    """Alembic config that does not depend on the current working directory."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR).replace("%", "%%"))
    if async_url:
        config.attributes["pg_url"] = async_url
    return config


async def run_database_migrations(async_url: str | None = None) -> None:
    """Upgrade the schema to head.

    Safe to repeat and to run from several processes at once, but not from
    several threads: Alembic keeps its context in module globals.
    """
    try:
        # Alembic is synchronous, so keep it off the event loop.
        await asyncio.to_thread(command.upgrade, alembic_config(async_url), "head")
    except Exception as exc:
        logger.error("pg_migrations_failed", error_type=type(exc).__name__)
        raise RuntimeError(
            "Could not initialize the PostgreSQL schema. Check that "
            "smart-assistant-postgres is running and PG_URL is correct, or run "
            "'poetry run alembic upgrade head' to see the underlying error."
        ) from exc
    logger.info("pg_migrations_complete", storage_backend="postgres")
