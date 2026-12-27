from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import msgpack
import pytest

from vector_backend.storage import tee_repository
from vector_backend.storage.history_repository import StorageUnavailableError
from vector_backend.storage.tee_repository import TeeRepository

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch):
    """Make the retries of TeeRepository immediate."""
    monkeypatch.setattr(tee_repository, "RETRY_DELAYS", (0, 0))


def fail(monkeypatch, repo, method, times=None):
    """Make *method* fail: always, or only for the first *times* calls."""
    original, count = getattr(repo, method), 0

    async def failing(*args, **kwargs):
        """Raise or call the original method, depending on the number of calls."""
        nonlocal count
        count += 1
        if times is None or count <= times:
            raise StorageUnavailableError("down")
        return await original(*args, **kwargs)
    monkeypatch.setattr(repo, method, failing)


async def test_every_write_reaches_both_stores(tee_repo, redis_repo, pg_repo, ids):
    message_id = await tee_repo.append(*ids, "assistant", "answer")
    await tee_repo.record_tool_call(message_id, "document_search", {"query": "x"}, 5)
    await tee_repo.record_feedback(message_id, "message", 1)
    await tee_repo.record_feedback(message_id, "tool", -1, "document_search")

    for repo in (redis_repo, pg_repo):
        [message] = await repo.get(*ids)
        assert (message["content"], message["feedback"]) == ("answer", 1)
    assert await redis_repo.get_feedback(message_id) == await pg_repo.get_feedback(message_id)

    await tee_repo.reset(*ids)
    assert await redis_repo.get(*ids) == await pg_repo.get(*ids) == []


@pytest.mark.parametrize("supply_id", [False, True])
async def test_ids_match_everywhere(tee_repo, redis_repo, fetch, ids, supply_id):
    supplied = str(uuid4()) if supply_id else None
    message_id = await tee_repo.append(*ids, "assistant", "answer", message_id=supplied)
    call_id = await tee_repo.record_tool_call(message_id, "document_search", {"query": "x"})
    if supplied:
        assert message_id == supplied

    [row] = await fetch(
        "SELECT m.id, m.content, t.id AS call_id FROM messages m "
        "JOIN tool_calls t ON t.message_id = m.id WHERE m.conversation_id = :id",
        id=UUID(ids[1]))
    [raw] = await redis_repo.r.lrange(f"chat:{ids[0]}:{ids[1]}", 0, -1)
    stored = msgpack.loads(raw)
    [redis_call] = await redis_repo.r.hkeys(f"tool_call:{message_id}:document_search")

    assert message_id == str(row.id) == stored["id"]
    assert row.content == stored["content"] == "answer"
    assert call_id == str(row.call_id) == redis_call.decode()


async def test_reads_come_from_the_primary_only(redis_repo, pg_repo, ids):
    await redis_repo.append(*ids, "user", "only in redis")
    await pg_repo.append(*ids, "user", "only in pg")
    reading_redis = TeeRepository(primary=redis_repo, secondary=pg_repo)
    reading_pg = TeeRepository(primary=pg_repo, secondary=redis_repo)
    assert [m["content"] for m in await reading_redis.get(*ids)] == ["only in redis"]
    assert [m["content"] for m in await reading_pg.get(*ids)] == ["only in pg"]


async def test_postgres_failure_is_reported_and_redis_is_left_alone(
        tee_repo, redis_repo, pg_repo, ids, monkeypatch):
    fail(monkeypatch, pg_repo, "append")
    with pytest.raises(StorageUnavailableError):
        await tee_repo.append(*ids, "user", "hi")
    assert await redis_repo.get(*ids) == []


async def test_redis_failure_keeps_the_record_and_avoids_stale_reads(
        tee_repo, redis_repo, pg_repo, ids, monkeypatch):
    await tee_repo.append(*ids, "user", "first")
    with monkeypatch.context() as broken:
        fail(broken, redis_repo, "append")
        await tee_repo.append(*ids, "assistant", "second")

    # Redis is back, but is missing a message.
    assert [m["content"] for m in await redis_repo.get(*ids)] == ["first"]
    assert [m["content"] for m in await tee_repo.get(*ids)] == ["first", "second"]
    assert await tee_repo.list_threads(ids[0]) == [ids[1]]

    await tee_repo.reset(*ids)
    await tee_repo.append(*ids, "user", "fresh")
    assert tee_repo._stale_threads == set()
    assert [m["content"] for m in await tee_repo.get(*ids)] == ["fresh"]


@pytest.mark.parametrize("store", ["redis_repo", "pg_repo"])
async def test_transient_failure_is_retried_without_duplicates(
        store, tee_repo, redis_repo, pg_repo, ids, monkeypatch):
    fail(monkeypatch, {"redis_repo": redis_repo, "pg_repo": pg_repo}[store], "append", times=2)
    await tee_repo.append(*ids, "user", "hi")
    assert len(await redis_repo.get(*ids)) == len(await pg_repo.get(*ids)) == 1


async def test_retrying_a_partly_completed_write_is_safe(
        tee_repo, redis_repo, pg_repo, ids, monkeypatch):
    message_id, call_id = str(uuid4()), str(uuid4())
    with monkeypatch.context() as broken:
        fail(broken, redis_repo, "append")
        await tee_repo.append(*ids, "assistant", "answer", message_id=message_id)
    for _ in range(2):
        await tee_repo.append(*ids, "assistant", "answer", message_id=message_id)
        await tee_repo.record_tool_call(message_id, "document_search", {}, tool_call_id=call_id)
    for repo in (redis_repo, pg_repo):
        assert [m["id"] for m in await repo.get(*ids)] == [message_id]
        assert [c["id"] for c in (await repo.get_feedback(message_id))["tool_calls"]] == [call_id]


async def test_feedback_survives_an_expired_redis_message(redis_repo, pg_repo, ids):
    repo = TeeRepository(primary=redis_repo, secondary=pg_repo)
    message_id = await repo.append(*ids, "assistant", "answer")
    await redis_repo.reset(*ids)                       # same effect as expiry
    await repo.record_feedback(message_id, "message", 1, user_id=ids[0], thread_id=ids[1])
    assert (await repo.get(*ids))[0]["feedback"] == 1


async def test_write_order_does_not_depend_on_read_source():
    for pg_is_primary in (True, False):
        order = []
        pg, redis = AsyncMock(durable=True), AsyncMock(durable=False)
        pg.append.side_effect = lambda *a, **k: order.append("pg")
        redis.append.side_effect = lambda *a, **k: order.append("redis")
        repo = TeeRepository(pg, redis) if pg_is_primary else TeeRepository(redis, pg)
        await repo.append("u", "t", "user", "hi")
        assert order == ["pg", "redis"]
