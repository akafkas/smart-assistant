"""Shared fixtures, and the check that required services are running.

A test whose service is missing fails, so that a green run means everything
was tested. To skip instead, name the services:
pytest --allow-missing=whisper,internet
"""
import asyncio
import json
import os
import shutil
import socket
from functools import lru_cache
from types import SimpleNamespace
from urllib.parse import urlsplit

os.environ.setdefault("OPENAI_API_KEY", "test-key")     # clients are built at import time
# The tests expect the defaults, whatever .env says.
os.environ["EMBEDDING_MODEL"] = "text-embedding-ada-002"
os.environ["EMBEDDING_SIZE"] = "1536"
os.environ["CORS_ORIGINS"] = '["http://localhost:3000", "http://localhost:5173"]'

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from vector_backend.libs.kafka import producer as kafka_producer
from vector_backend.main import app
from vector_backend.utils.lancedb_client import ensure_table_exists, get_lancedb_connection
from vector_backend.voice.stt_whispercpp import MODEL_PATH

# Matches smart-assistant-postgres-test in docker-compose.yml. PG_URL is never used.
TEST_PG_URL = os.getenv(
    "TEST_PG_URL", "postgresql+asyncpg://chat:test@127.0.0.1:55432/chatdb_test")

# Its own database number, so that tests never touch the configured history.
TEST_REDIS_URL = os.getenv("TEST_REDIS_URL", "redis://localhost:6379/15")


def can_connect(host: str, port: int) -> bool:
    """Helper: whether something accepts TCP connections at this address."""
    try:
        socket.create_connection((host, port), timeout=2).close()
        return True
    except OSError:
        return False


CHECKS = {
    "postgres": lambda: can_connect(make_url(TEST_PG_URL).host, make_url(TEST_PG_URL).port or 5432),
    "redis": lambda: can_connect(urlsplit(TEST_REDIS_URL).hostname,
                                 urlsplit(TEST_REDIS_URL).port or 6379),
    "kafka": lambda: can_connect("localhost", 9092),
    "internet": lambda: can_connect("translate.google.com", 443),
    "ffmpeg": lambda: bool(shutil.which("ffmpeg")),
    "whisper": lambda: bool(shutil.which("whisper-cli")) and MODEL_PATH.exists(),
}


@lru_cache
def is_available(service: str) -> bool:
    """Helper: whether a service from CHECKS can be used. Each is checked once per run."""
    return CHECKS[service]()


def require_service(config, service: str) -> None:
    """Fail the test if a service is missing, or skip it if --allow-missing names the service."""
    if is_available(service):
        return
    if service in config.getoption("--allow-missing").split(","):
        pytest.skip(f"{service} is not available")
    pytest.fail(f"{service} is not available. Start it (see Tests in README.md), or skip "
                f"these tests with --allow-missing={service}", pytrace=False)


def pytest_addoption(parser):
    """Pytest hook: add the --allow-missing option."""
    parser.addoption("--allow-missing", default="", metavar="SERVICES",
                     help=f"comma-separated services whose tests may be skipped: {', '.join(CHECKS)}")


def pytest_configure(config):
    """Pytest hook: reject unknown service names in --allow-missing."""
    unknown = set(filter(None, config.getoption("--allow-missing").split(","))) - set(CHECKS)
    if unknown:
        raise pytest.UsageError(f"--allow-missing: unknown service {', '.join(sorted(unknown))}")


def pytest_runtest_setup(item):
    """Pytest hook: check the services named by a test's requires(...) marker."""
    for marker in item.iter_markers("requires"):
        for service in marker.args:
            require_service(item.config, service)


@pytest.fixture
def kafka_requests(monkeypatch):
    """Replaces the Kafka producer. Call it for the chunk IDs sent for embedding."""
    sent = []
    monkeypatch.setattr(kafka_producer, "producer", SimpleNamespace(
        produce=lambda topic, value, callback: sent.append((topic, json.loads(value))),
        flush=lambda timeout: 0))

    def chunk_ids():
        """Return the chunk IDs requested so far, in order."""
        assert all(topic == "embedding_requests" for topic, _ in sent)
        return [message["chunk_id"] for _, message in sent]
    return chunk_ids


@pytest.fixture
def lancedb_app(tmp_path):
    """The application with an empty LanceDB table. Startup tasks do not run."""
    app.state.db = get_lancedb_connection(str(tmp_path / "lancedb"))
    app.state.embedding_lock = asyncio.Lock()
    ensure_table_exists(app.state.db)
    return app


@pytest.fixture
def client(lancedb_app, kafka_requests):
    """HTTP client for the application, without a real Kafka or startup tasks."""
    # Unhandled errors become 500 responses, as they do for a real client.
    return TestClient(lancedb_app, raise_server_exceptions=False)
