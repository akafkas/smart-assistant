"""The worker against a real LanceDB table, with Kafka and OpenAI replaced."""
import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import numpy as np
import pytest
from aiokafka.errors import KafkaConnectionError
from structlog.testing import capture_logs

from vector_backend.libs.kafka import embedding_worker
from vector_backend.utils.chunk_utils import split_text_to_chunks

pytestmark = pytest.mark.asyncio


@pytest.fixture
def table(lancedb_app):
    """Three chunks without vectors: a, b and c."""
    table = lancedb_app.state.db.open_table("chunks")
    [chunk] = split_text_to_chunks("text", "doc", "text")
    table.add([{**chunk.model_dump(), "chunk_id": i, "text": f"text {i}", "vector": [0.0] * 1536}
               for i in "abc"])
    return table


@pytest.fixture
def embedding(monkeypatch):
    """Embeds "text a" as all 1s, and so on. Texts in .failing raise instead."""
    def get_embedding(text):
        """Record the text, then return its vector or raise."""
        calls.append(text)
        if text in fake.failing:
            raise RuntimeError("OpenAI is down")
        return [float("abc".index(text[-1]) + 1)] * 1536
    calls = []
    fake = SimpleNamespace(calls=calls, failing=set())
    monkeypatch.setattr(embedding_worker, "get_embedding", get_embedding)
    return fake


@pytest.fixture
def sleeps(monkeypatch):
    """Skips waiting, records the delays, and ends the endless task after .limit of them."""
    delays = SimpleNamespace(seen=[], limit=1, before_next=lambda: None)

    async def sleep(seconds):
        """Record the delay instead of waiting, and cancel the task at the limit."""
        delays.seen.append(seconds)
        if len(delays.seen) >= delays.limit:
            raise asyncio.CancelledError
        delays.before_next()
    monkeypatch.setattr(embedding_worker.asyncio, "sleep", sleep)
    return delays


def vectors(table):
    """First vector value of every embedded chunk."""
    table.checkout_latest()
    rows = table.to_arrow().to_pylist()
    for row in rows:
        assert np.allclose(row["vector"], row["vector"][0])
        assert row["embedded"] == (row["vector"][0] != 0)
    return {row["chunk_id"]: row["vector"][0] for row in rows if row["embedded"]}


def use_consumer(monkeypatch, *connections):
    """Each connection is an error to raise on start, or the messages it delivers."""
    remaining = list(connections)

    class FakeConsumer:
        """Kafka consumer that plays back one of the connections."""

        def __init__(self, *args, **kwargs):
            """Take the next connection."""
            self.outcome = remaining.pop(0)

        async def start(self):
            """Connect, or raise the error of this connection."""
            if isinstance(self.outcome, Exception):
                raise self.outcome

        async def stop(self):
            """Nothing to close."""

        async def __aiter__(self):
            """Deliver the messages of this connection, then end."""
            for offset, value in enumerate(self.outcome):
                yield SimpleNamespace(value=value, offset=offset)
    monkeypatch.setattr(embedding_worker, "AIOKafkaConsumer", FakeConsumer)


async def run(task):
    """Helper: run a task until it is cancelled, and return the names of its log events."""
    with capture_logs() as logs, pytest.raises(asyncio.CancelledError):
        await task
    return [entry["event"] for entry in logs]


async def test_only_the_requested_chunk_changes(lancedb_app, table, embedding, sleeps, monkeypatch):
    use_consumer(monkeypatch, [b'{"chunk_id": "b"}', b'{"chunk_id": "b"}'])
    await run(embedding_worker.consume_embeddings(lancedb_app))
    assert vectors(table) == {"b": 2.0}
    assert embedding.calls == ["text b"]               # the repeated request costs nothing


async def test_bad_messages_are_reported_and_skipped(
        lancedb_app, table, embedding, sleeps, monkeypatch):
    use_consumer(monkeypatch, [b"not json", b'{"other": 1}', b'{"chunk_id": "x\' OR true"}',
                               b'{"chunk_id": "a"}'])
    events = await run(embedding_worker.consume_embeddings(lancedb_app))
    assert events.count("embedding_request_invalid") == 2
    assert vectors(table) == {"a": 1.0}


async def test_worker_reconnects_when_kafka_is_down(
        lancedb_app, table, embedding, sleeps, monkeypatch):
    sleeps.limit = 4
    down = KafkaConnectionError("down")
    use_consumer(monkeypatch, down, down, [b'{"chunk_id": "a"}'], down)
    events = await run(embedding_worker.consume_embeddings(lancedb_app))
    assert events.count("embedding_worker_disconnected") == 3
    assert sleeps.seen == [1, 2, 1, 2]                 # connecting resets the delay
    assert vectors(table) == {"a": 1.0}


async def test_shutdown_does_not_wait_for_an_unreachable_broker(lancedb_app, monkeypatch):
    class StuckConsumer:
        def __init__(self, *args, **kwargs): ...

        async def start(self):
            started.set()
            await asyncio.Event().wait()

        async def stop(self):
            await asyncio.Event().wait()
    started = asyncio.Event()
    monkeypatch.setattr(embedding_worker, "AIOKafkaConsumer", StuckConsumer)
    monkeypatch.setattr(embedding_worker, "STOP_TIMEOUT", 0.1)
    task = asyncio.create_task(embedding_worker.consume_embeddings(lancedb_app))
    await started.wait()
    task.cancel()
    done, _ = await asyncio.wait({task}, timeout=5)
    assert done and task.cancelled()


async def test_a_failing_chunk_waits_longer_each_time_without_delaying_others(
        lancedb_app, table, embedding, sleeps):
    embedding.failing = {"text b"}
    attempts = []                                      # rounds in which b was tried

    def next_round():
        attempts.append(embedding.calls.count("text b"))
        if len(sleeps.seen) == 5:                      # a was edited in the meantime
            table.checkout_latest()
            table.update(where="chunk_id = 'a'", values={"embedded": False, "text": "new a"})
        if len(sleeps.seen) == 6:
            attempts.append(("a tried again", embedding.calls.count("new a")))
    sleeps.before_next = next_round
    sleeps.limit = 40
    await run(embedding_worker.retry_pending_embeddings(lancedb_app))

    a_retried = attempts.pop(6)
    tried_in = [n for n, count in enumerate(attempts) if n == 0 or count > attempts[n - 1]]
    assert tried_in == [0, 1, 3, 7, 15, 25, 35]        # 1, 2, 4, 8, then 10 rounds apart
    assert a_retried == ("a tried again", 1)
    assert set(sleeps.seen) == {embedding_worker.RETRY_INTERVAL}
    assert vectors(table) == {"a": 1.0, "c": 3.0}


async def test_failed_embedding_succeeds_later(lancedb_app, table, embedding, sleeps, monkeypatch):
    embedding.failing = {"text b"}
    use_consumer(monkeypatch, [b'{"chunk_id": "b"}'])
    assert "chunk_embedding_failed" in await run(embedding_worker.consume_embeddings(lancedb_app))
    assert vectors(table) == {}

    sleeps.seen.clear()
    sleeps.limit = 3
    sleeps.before_next = embedding.failing.clear
    events = await run(embedding_worker.retry_pending_embeddings(lancedb_app))
    assert vectors(table) == {"a": 1.0, "b": 2.0, "c": 3.0}
    assert events.count("embeddings_pending") == 1


async def test_every_pending_chunk_is_retried(lancedb_app, table, embedding, sleeps):
    row = table.to_arrow().to_pylist()[0]
    table.add([{**row, "chunk_id": f"more-{n}"} for n in range(150)])
    await run(embedding_worker.retry_pending_embeddings(lancedb_app))
    assert len(vectors(table)) == 153


async def test_panels_are_told_when_a_chunk_is_embedded(lancedb_app, table, embedding, monkeypatch):
    broadcast = AsyncMock()
    monkeypatch.setattr(embedding_worker.manager, "broadcast", broadcast)
    embedding.failing = {"text b"}
    for chunk_id in "ab":
        await embedding_worker.embed_chunk(lancedb_app, chunk_id)
    [call] = broadcast.call_args_list                  # not for b, which failed
    assert json.loads(call.args[0]) == {"event": "item_embedded", "chunk_id": "a"}


async def test_simultaneous_requests_embed_a_chunk_once(lancedb_app, table, embedding):
    results = await asyncio.gather(
        *(embedding_worker.embed_chunk(lancedb_app, "a") for _ in range(5)))
    assert results == [True] * 5
    assert embedding.calls == ["text a"]


async def test_chunk_edited_while_embedding_keeps_waiting(lancedb_app, table, monkeypatch):
    def edit_then_embed(text):
        table.update(where="chunk_id = 'a'", values={"text": "new text"})
        return [9.0] * 1536
    monkeypatch.setattr(embedding_worker, "get_embedding", edit_then_embed)
    await embedding_worker.embed_chunk(lancedb_app, "a")
    assert vectors(table) == {}                        # a vector of the old text would be wrong


async def test_embedding_does_not_block_the_server(lancedb_app, table, monkeypatch):
    monkeypatch.setattr(embedding_worker, "get_embedding",
                        lambda text: time.sleep(0.3) or [1.0] * 1536)
    task = asyncio.create_task(embedding_worker.embed_chunk(lancedb_app, "a"))
    ticks = 0
    while not task.done():
        await asyncio.sleep(0.01)
        ticks += 1
    assert ticks > 10
