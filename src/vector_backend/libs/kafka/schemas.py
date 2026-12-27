from pydantic import BaseModel

class EmbeddingRequest(BaseModel):
    chunk_id: str
