from pydantic import BaseModel

class EmbeddingRequest(BaseModel):
    """Kafka message asking the embedding worker to embed one stored chunk."""

    chunk_id: str
