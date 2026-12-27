from typing import List, Optional
from hashlib import sha1
from vector_backend.libs.db.models import EMBEDDING_MODEL, Chunk, utc_now


def split_text_to_chunks(
    text: str,
    doc_id: str,
    source_type: str,
    window: int = 500,
    overlap: int = 50,
    source_uri: str = "manual",
    page: Optional[int] = None
) -> List[Chunk]:
    """Split text into overlapping chunks that are ready to store.

    Args:
        doc_id, source_type, source_uri, page: Stored with every chunk.
        window: Words per chunk.
        overlap: Words that each chunk repeats from the one before it.

    Returns:
        The chunks in order, without vectors. Empty if the text is blank.
    """
    words = text.split()
    chunks = []
    idx = 0

    for start in range(0, len(words), window - overlap):
        end = min(start + window, len(words))
        chunk_text = " ".join(words[start:end])

        chunk_id = sha1(f"{doc_id}-{idx}-{chunk_text}".encode()).hexdigest()

        chunk = Chunk(
            chunk_id=chunk_id,
            doc_id=doc_id,
            chunk_idx=idx,
            text=chunk_text,
            vector=None,
            embedded=False,
            source_type=source_type,
            source_uri=source_uri,
            page=page,
            model_ver=EMBEDDING_MODEL,
            updated_at=utc_now(),
            is_active=True
        )

        chunks.append(chunk)
        idx += 1

    return chunks
