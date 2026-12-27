from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from vector_backend.libs.logging.logger import logger
from vector_backend.rag.embeddings import get_embedding
from vector_backend.rag.search_service import search_documents

router = APIRouter()

class QueryRequest(BaseModel):
    """Request body of a document search."""

    question: str
    top_k: int = 5

class ChunkMatch(BaseModel):
    """One chunk found by a search."""

    chunk_id: str
    text: str
    doc_id: str | None = None
    embedded: bool = True

class QueryResponse(BaseModel):
    """The chunks found by a search, closest first."""

    matches: list[ChunkMatch]

@router.post("/query", response_model=QueryResponse)
async def query_route(req: QueryRequest):
    """Search the documents directly, without the agent. 503 if embedding the question fails."""
    try:
        vector = get_embedding(req.question)
    except Exception as e:
        logger.error("query_embedding_failed", error=str(e))
        raise HTTPException(status_code=503, detail="Search is unavailable")

    chunks = search_documents(vector, top_k=req.top_k)

    return QueryResponse(
        matches=[ChunkMatch(**c.model_dump()) for c in chunks]
    )
