
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from lancedb.table import LanceTable

from vector_backend.routes import chunks, websocket


@pytest.fixture
def api(lancedb_app, kafka_requests):
    """Chunk and live-update routes on one event loop, as in production."""
    app = FastAPI()
    app.include_router(chunks.router)
    app.include_router(websocket.router)
    app.state.db = lancedb_app.state.db
    with TestClient(app) as client:
        yield client


def create(api, text="Sample chunk"):
    """Helper: create a chunk through the API and return it."""
    response = api.post("/chunks/text", json={"text": text})
    assert response.status_code == 200
    return response.json()


def test_create_and_read(api, kafka_requests):
    chunk = create(api)
    assert (chunk["text"], chunk["embedded"], chunk["page"]) == ("Sample chunk", False, None)
    assert [c["chunk_id"] for c in api.get("/chunks").json()] == [chunk["chunk_id"]]
    assert api.get(f"/chunks/{chunk['chunk_id']}").json() == chunk
    assert kafka_requests() == [chunk["chunk_id"]]


def test_update_changes_only_text_and_requests_a_new_embedding(api, lancedb_app, kafka_requests):
    before, other = create(api), create(api, "other")
    chunk_id = before["chunk_id"]
    lancedb_app.state.db.open_table("chunks").update(values={"embedded": True})

    after = api.put(f"/chunks/{chunk_id}", json={"text": "Updated"}).json()

    changed = {"text": "Updated", "embedded": False, "updated_at": after["updated_at"]}
    assert after == {**before, **changed}
    assert after["updated_at"] > before["updated_at"]
    assert api.get(f"/chunks/{chunk_id}").json() == after
    assert api.get(f"/chunks/{other['chunk_id']}").json()["embedded"] is True
    assert kafka_requests() == [chunk_id, other["chunk_id"], chunk_id]


@pytest.mark.parametrize("text", ["it's \"quoted\"", "back\\slash\nline -- ' OR 1=1", "Γειά 😀 %s {x}"])
def test_edited_text_is_stored_exactly(api, text):
    chunk_id = create(api)["chunk_id"]
    assert api.put(f"/chunks/{chunk_id}", json={"text": text}).json()["text"] == text
    assert [c["text"] for c in api.get("/chunks").json()] == [text]


@pytest.mark.parametrize("method", ["add", "update", "delete", "merge_insert"])
def test_failed_edit_keeps_the_chunk(client, monkeypatch, method):
    chunk = create(client)

    def fail(*args, **kwargs):
        raise RuntimeError("disk full")
    with monkeypatch.context() as broken:
        broken.setattr(LanceTable, method, fail)       # whichever write the edit uses
        client.put(f"/chunks/{chunk['chunk_id']}", json={"text": "Updated"})
    [stored] = client.get("/chunks").json()
    assert stored["text"] in ("Sample chunk", "Updated")


@pytest.mark.parametrize("text", ["", " \n\t "])
def test_blank_text_is_rejected(api, kafka_requests, text):
    chunk = create(api)
    assert api.post("/chunks/text", json={"text": text}).status_code == 422
    assert api.put(f"/chunks/{chunk['chunk_id']}", json={"text": text}).status_code == 422
    assert api.get("/chunks").json() == [chunk]
    assert kafka_requests() == [chunk["chunk_id"]]


def test_delete(api):
    keep, remove = create(api, "keep")["chunk_id"], create(api, "remove")["chunk_id"]
    assert api.delete(f"/chunks/{remove}").json() == {"message": "Chunk deleted"}
    assert [c["chunk_id"] for c in api.get("/chunks").json()] == [keep]


def test_unknown_chunk(api, kafka_requests):
    assert api.get("/chunks/missing").status_code == 404
    assert api.put("/chunks/missing", json={"text": "x"}).status_code == 404
    assert api.delete("/chunks/missing").status_code == 404
    assert kafka_requests() == []


def test_every_open_panel_receives_changes(api):
    with api.websocket_connect("/ws/updates") as first:
        with api.websocket_connect("/ws/updates") as second:
            chunk_id = create(api)["chunk_id"]
            api.put(f"/chunks/{chunk_id}", json={"text": "Updated"})
            for panel in (first, second):
                created, updated = panel.receive_json(), panel.receive_json()
                assert (created["event"], created["item"]["text"]) == ("item_created", "Sample chunk")
                assert (updated["event"], updated["item"]["text"]) == ("item_updated", "Updated")
                assert (updated["item"]["chunk_id"], updated["item"]["embedded"]) == (chunk_id, False)

        api.delete(f"/chunks/{chunk_id}")              # the second panel has left
        assert first.receive_json() == {
            "event": "item_deleted", "id": chunk_id, "chunk_id": chunk_id}
