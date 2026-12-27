"""History in a real Redis, and what the command monitor logs about it."""
import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
import redis.asyncio as redis
from structlog.testing import capture_logs

from tests.conftest import TEST_REDIS_URL
from vector_backend.libs.redis import monitoring
from vector_backend.storage.redis_history_repository import RedisHistoryRepository


async def wait_for(condition):
    """Helper: wait up to five seconds until condition() is true."""
    async def poll():
        """Check the condition again and again."""
        while not condition():
            await asyncio.sleep(0.02)
    await asyncio.wait_for(poll(), timeout=5)


@pytest.mark.requires("redis")
@pytest.mark.asyncio
async def test_commands_are_logged_without_message_content(monkeypatch):
    monkeypatch.setattr(monitoring, "settings", SimpleNamespace(redis_url=TEST_REDIS_URL))
    client = redis.from_url(TEST_REDIS_URL)
    repo = RedisHistoryRepository(redis_client=client)
    user, thread = f"test-{uuid4()}", str(uuid4())
    key = f"chat:{user}:{thread}"

    with capture_logs() as logs:
        monitor = asyncio.create_task(monitoring.redis_monitor_task())
        await wait_for(lambda: any(e["event"] == "redis_monitor_connected" for e in logs))
        message_id = await repo.append(user, thread, "assistant", "private-content")
        await repo.record_tool_call(message_id, "document_search", {"query": "private-argument"})
        assert [m["content"] for m in await repo.get(user, thread)] == ["private-content"]
        await repo.reset(user, thread)
        await wait_for(lambda: any(e.get("command") == f"DEL {key}" for e in logs))
        monitor.cancel()
        await asyncio.gather(monitor, return_exceptions=True)

    assert f"LPUSH {key}" in [e.get("command") for e in logs]
    assert "private" not in str(logs)
    assert await repo.get(user, thread) == []
    await client.aclose()
