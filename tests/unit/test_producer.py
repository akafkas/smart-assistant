"""Requests for embedding while Kafka is unreachable."""
import asyncio
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from confluent_kafka import Producer
from structlog.testing import capture_logs

from vector_backend.libs.kafka import producer as kafka_producer


@pytest.fixture
def kafka_down(monkeypatch):
    """A real producer whose broker does not exist."""
    unreachable = Producer({"bootstrap.servers": "127.0.0.1:1", "logger": Mock()})
    monkeypatch.setattr(kafka_producer, "producer", unreachable)
    monkeypatch.setattr(kafka_producer, "FLUSH_TIMEOUT_SECONDS", 0.5)
    yield
    unreachable.purge()


@pytest.mark.asyncio
async def test_waiting_is_limited_and_does_not_block_the_server(kafka_down):
    task = asyncio.create_task(kafka_producer.request_embeddings(["a", "b"]))
    started, ticks = monotonic(), 0
    with capture_logs() as logs:
        while not task.done():
            await asyncio.sleep(0.01)
            ticks += 1
    assert monotonic() - started < 3
    assert ticks > 20
    assert [(e["event"], e["undelivered"]) for e in logs] == [("embedding_request_delayed", 2)]


def test_chunk_is_saved_and_stays_pending(client, kafka_down):
    response = client.post("/chunks/text", json={"text": "hello"})
    assert response.status_code == 200
    [chunk] = client.get("/chunks").json()
    assert (chunk["text"], chunk["embedded"]) == ("hello", False)


@pytest.mark.asyncio
async def test_full_queue_is_logged(monkeypatch):
    monkeypatch.setattr(kafka_producer, "producer",
                        SimpleNamespace(produce=Mock(side_effect=BufferError("queue full"))))
    with capture_logs() as logs:
        await kafka_producer.request_embeddings(["a"])
    assert [e["event"] for e in logs] == ["embedding_request_failed"]
