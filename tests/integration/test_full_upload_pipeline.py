"""From a stored chunk to a searchable one, with the application fully started."""
import asyncio
from time import monotonic, sleep
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from vector_backend import main
from vector_backend.config import Settings
from vector_backend.libs.kafka import embedding_worker, producer
from vector_backend.routes import query
from vector_backend.utils.chunk_utils import split_text_to_chunks
from vector_backend.utils.lancedb_client import get_table


@pytest.fixture(autouse=True)
def isolated_app(tmp_path, monkeypatch):
    """Own data folder, own Kafka topic, and no OpenAI."""
    monkeypatch.chdir(tmp_path)                       # LanceDB lives in ./data
    monkeypatch.setattr(main, "settings", Settings(_env_file=None, dual_write_pg=False,
                                                   read_source="redis"))
    topic = f"test_embedding_requests_{uuid4().hex}"
    monkeypatch.setattr(producer, "EMBEDDING_TOPIC", topic)
    monkeypatch.setattr(embedding_worker, "EMBEDDING_TOPIC", topic)
    for module in (embedding_worker, query):
        monkeypatch.setattr(module, "get_embedding", lambda text: [0.5] * 1536)


async def do_nothing(app):
    """Stands in for a background task that a test leaves out."""


def wait_until_embedded(client) -> dict:
    """Helper: wait until the first chunk is embedded, and return it."""
    deadline = monotonic() + 30
    while not (chunk := client.get("/chunks").json()[0])["embedded"]:
        assert monotonic() < deadline, "chunk was not embedded in time"
        sleep(0.1)
    assert chunk["vector"][0] == pytest.approx(0.5)
    return chunk


@pytest.mark.requires("kafka")
def test_uploaded_document_is_embedded_and_found(monkeypatch):
    # The retry task would embed the chunk too. This test is about Kafka.
    monkeypatch.setattr(main, "retry_pending_embeddings", do_nothing)

    with TestClient(main.app) as client:
        content = b"# Dummy File\n\nThis is a dummy markdown file for testing.\n" * 10
        response = client.post("/upload", files={"file": ("test.md", content, "text/markdown")})
        assert response.status_code == 200
        assert response.json()["chunks_sent"] == 1

        chunk = wait_until_embedded(client)
        [match] = client.post("/query", json={"question": "dummy?"}).json()["matches"]
        assert match["chunk_id"] == chunk["chunk_id"]


@pytest.mark.requires("kafka")
@pytest.mark.asyncio
async def test_each_request_is_handled_once_across_restarts(monkeypatch):
    """Requests sent while the worker is down wait for it; finished ones do not return."""
    handled = []

    async def embed_chunk(app, chunk_id):
        handled.append(chunk_id)
    monkeypatch.setattr(embedding_worker, "embed_chunk", embed_chunk)

    for chunk_id in ("a", "b", "c"):                   # each sent before the worker starts
        await producer.request_embeddings([chunk_id])
        worker = asyncio.create_task(embedding_worker.consume_embeddings(None))
        deadline = monotonic() + 15
        while chunk_id not in handled:
            assert monotonic() < deadline, f"{chunk_id} was never handled"
            await asyncio.sleep(0.05)
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
    assert handled == ["a", "b", "c"]


def test_older_partly_embedded_upload_is_repaired_at_startup(monkeypatch):
    for task in ("consume_embeddings", "retry_pending_embeddings"):
        monkeypatch.setattr(main, task, do_nothing)
    chunks = split_text_to_chunks("word " * 1000, "doc", "text")
    table = get_table()
    table.add([chunk.model_dump(exclude={"vector"}) for chunk in chunks])
    table.update(where=f"chunk_id = '{chunks[0].chunk_id}'",
                 values={"vector": [1.0] * 1536, "embedded": True})

    with TestClient(main.app) as client:
        stored = {c["chunk_id"]: (c["embedded"], c["vector"][0]) for c in client.get("/chunks").json()}
    assert stored == {c.chunk_id: (False, 0.0) for c in chunks} | {chunks[0].chunk_id: (True, 1.0)}


def test_chunk_whose_request_was_lost_is_embedded_after_a_restart(monkeypatch):
    monkeypatch.setattr(main, "consume_embeddings", do_nothing)
    [chunk] = split_text_to_chunks("lost", "doc", "text")
    get_table().add([{**chunk.model_dump(), "vector": [0.0] * 1536}])

    with TestClient(main.app) as client:
        assert wait_until_embedded(client)["text"] == "lost"
