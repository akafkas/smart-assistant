import json
from unittest.mock import AsyncMock

import pytest

from vector_backend.libs.kafka import embedding_worker
from vector_backend.routes import upload


def test_upload_stores_announces_and_requests_every_chunk(client, kafka_requests, monkeypatch):
    broadcast = AsyncMock()
    monkeypatch.setattr(upload.manager, "broadcast", broadcast)
    words = [f"w{i}" for i in range(750)]              # two chunks of 500, overlapping by 50

    response = client.post("/upload", files={"file": ("sample.txt", " ".join(words).encode())})

    assert response.status_code == 200
    doc_id = response.json()["doc_id"]
    assert response.json() == {"doc_id": doc_id, "chunks_sent": 2}

    stored = client.get("/chunks").json()
    assert [c["text"].split() for c in stored] == [words[:500], words[450:]]
    assert {(c["doc_id"], c["source_type"], c["embedded"]) for c in stored} == {(doc_id, "text", False)}

    ids = [c["chunk_id"] for c in stored]
    events = [json.loads(call.args[0]) for call in broadcast.call_args_list]
    assert [(e["event"], e["item"]["chunk_id"]) for e in events] == [("item_created", i) for i in ids]
    assert kafka_requests() == ids


@pytest.mark.asyncio
async def test_partly_embedded_upload_can_be_read(client, lancedb_app, kafka_requests, monkeypatch):
    monkeypatch.setattr(embedding_worker, "get_embedding", lambda text: [1.0] * 1536)
    client.post("/upload", files={"file": ("sample.txt", b"word " * 1500)})
    first, *others = kafka_requests()
    assert others
    await embedding_worker.embed_chunk(lancedb_app, first)

    chunks = client.get("/chunks").json()
    assert {c["chunk_id"]: c["embedded"] for c in chunks} == {
        first: True, **dict.fromkeys(others, False)}


@pytest.mark.parametrize("filename, content, status", [
    ("sample.exe", b"x", 415),
    ("broken.pdf", b"not a pdf", 422),
    ("broken.json", b"{", 422),
    ("latin1.txt", "é".encode("latin-1"), 422),
    ("blank.txt", b" \n ", 422),
])
def test_unusable_files_are_rejected(client, kafka_requests, filename, content, status):
    assert client.post("/upload", files={"file": (filename, content)}).status_code == status
    assert client.get("/chunks").json() == []
    assert kafka_requests() == []


def test_internal_errors_are_reported_without_details(client, monkeypatch):
    def fail(**kwargs):
        raise RuntimeError("internal detail")
    monkeypatch.setattr(upload, "split_text_to_chunks", fail)
    response = client.post("/upload", files={"file": ("sample.txt", b"text")})
    assert response.status_code == 500
    assert response.json() == {"detail": "The file could not be saved"}
