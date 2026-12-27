"""Migrations as part of application startup."""
import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import NullPool

from vector_backend import config, main
from vector_backend.config import Settings
from vector_backend.storage.pg import sync_pg_url


@pytest.fixture
def start(monkeypatch, tmp_path):
    """Start and stop the application with the given settings, without its background tasks."""
    monkeypatch.chdir(tmp_path)
    for task in ("consume_embeddings", "retry_pending_embeddings"):
        monkeypatch.setattr(main, task, lambda app: asyncio.sleep(0))

    def run(**values):
        """Start the application with these settings, call it once, and stop it."""
        settings = Settings(_env_file=None, dual_write_pg=False, read_source="pg", **values)
        monkeypatch.setattr(main, "settings", settings)
        monkeypatch.setattr(config, "settings", settings)      # read by alembic/env.py
        with TestClient(main.app) as client:
            assert client.get("/ping").json() == {"ok": True}
    return run


def tables(url):
    """Helper: names of all tables in the database."""
    return set(inspect(create_engine(sync_pg_url(url), poolclass=NullPool)).get_table_names())


def test_startup_creates_the_schema(start, empty_database_url):
    start(pg_url=empty_database_url, pg_auto_migrate=False)
    assert tables(empty_database_url) == set()
    for _ in range(2):
        start(pg_url=empty_database_url, pg_auto_migrate=True)
        assert tables(empty_database_url) >= {"conversations", "messages", "tool_calls"}


def test_startup_fails_without_the_database(start):
    with pytest.raises(RuntimeError, match="Could not initialize the PostgreSQL schema"):
        start(pg_url="postgresql+asyncpg://u:p@127.0.0.1:1/x_test", pg_auto_migrate=True)
