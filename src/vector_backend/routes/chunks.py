import hashlib
import json
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request

from vector_backend.libs.db.models import (
    EMBEDDING_MODEL,
    PLACEHOLDER_VECTOR,
    Chunk,
    PanelTextCreate,
    utc_now,
)
from vector_backend.libs.kafka.producer import request_embeddings
from vector_backend.libs.websockets.manager import manager

router = APIRouter(prefix="/chunks")


def find_chunk(table, chunk_id: str) -> dict:
    """Helper: return the chunk with this ID as a dict, or answer with a 404."""
    for chunk in table.to_arrow().to_pylist():
        if chunk["chunk_id"] == chunk_id:
            return chunk
    raise HTTPException(status_code=404, detail="Chunk not found")


async def broadcast_chunk(event: str, chunk: dict) -> None:
    """Helper: send a chunk to all open panels under the given event name."""
    item = {**chunk, "updated_at": chunk["updated_at"].isoformat()}
    await manager.broadcast(json.dumps({"event": event, "item": item}))


@router.get("")
async def read_chunks(request: Request):
    """List all chunks, including their vectors."""
    table = request.app.state.db.open_table("chunks")
    return table.to_arrow().to_pylist()


@router.get("/{chunk_id}", response_model=Chunk)
async def get_chunk(chunk_id: str, request: Request):
    """Return one chunk, or a 404 if it does not exist."""
    return find_chunk(request.app.state.db.open_table("chunks"), chunk_id)


@router.post("/text", response_model=Chunk)
async def create_text_chunk(input: PanelTextCreate, request: Request):
    """Store a text as a new chunk, show it in all panels, and request its embedding."""
    table = request.app.state.db.open_table("chunks")

    doc_id = str(uuid4())
    chunk_idx = 0
    chunk_id = hashlib.sha1(f"{doc_id}-{chunk_idx}-{input.text}".encode()).hexdigest()

    new_chunk = {
        "chunk_id": chunk_id,
        "doc_id": doc_id,
        "chunk_idx": chunk_idx,
        "text": input.text,
        "vector": PLACEHOLDER_VECTOR,
        "embedded": False,
        "source_type": "text",
        "source_uri": "manual",
        "page": None,
        "model_ver": EMBEDDING_MODEL,
        "updated_at": utc_now(),
        "is_active": True
    }
    table.add([new_chunk])
    await broadcast_chunk("item_created", new_chunk)
    await request_embeddings([chunk_id])
    return new_chunk


@router.put("/{chunk_id}", response_model=Chunk)
async def update_chunk(chunk_id: str, input: PanelTextCreate, request: Request):
    """Replace the text of a chunk and request a new embedding. 404 if it does not exist."""
    table = request.app.state.db.open_table("chunks")
    changes = {"text": input.text, "embedded": False, "updated_at": utc_now()}
    updated_chunk = {**find_chunk(table, chunk_id), **changes}

    # A single write: if it fails, the chunk keeps its previous text.
    table.update(where=f"chunk_id = '{chunk_id}'", values=changes)
    await broadcast_chunk("item_updated", updated_chunk)
    await request_embeddings([chunk_id])
    return updated_chunk


@router.delete("/{chunk_id}")
async def delete_chunk(chunk_id: str, request: Request):
    """Delete a chunk and remove it from all panels. 404 if it does not exist."""
    table = request.app.state.db.open_table("chunks")
    find_chunk(table, chunk_id)
    table.delete(f"chunk_id == '{chunk_id}'")

    await manager.broadcast(json.dumps({
        "event": "item_deleted",
        "id": chunk_id,
        "chunk_id": chunk_id
    }))
    return {"message": "Chunk deleted"}
