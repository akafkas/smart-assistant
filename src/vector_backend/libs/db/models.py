from datetime import datetime, timezone
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field

from vector_backend.config import settings

EMBEDDING_MODEL = settings.embedding_model

# Stored until a chunk is embedded. LanceDB cannot read a batch that was saved
# without the vector column once only some of its rows have been embedded.
PLACEHOLDER_VECTOR = [0.0] * settings.embedding_size


# Text with at least one visible character; anything else is rejected with a 422.
NonBlankText = Annotated[str, Field(pattern=r"\S")]


def utc_now() -> datetime:
    """Current UTC time without tzinfo, as stored in the LanceDB table."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Chunk(BaseModel):
    """One piece of a document, as stored in LanceDB."""

    chunk_id: str
    doc_id: str
    chunk_idx: int
    text: str
    vector: Optional[List[float]] = None
    embedded: bool
    source_type: Literal["text", "pdf", "md", "json"]
    source_uri: str
    page: Optional[int] = None
    model_ver: Optional[str] = EMBEDDING_MODEL
    updated_at: Optional[datetime] = Field(default_factory=utc_now)
    is_active: Optional[bool] = True

class PanelTextCreate(BaseModel):
    """Request body with the text of a new or edited chunk."""

    text: NonBlankText
