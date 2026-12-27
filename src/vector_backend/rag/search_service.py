from vector_backend.utils.lancedb_client import get_table
from vector_backend.libs.db.models import Chunk
import pandas as pd
import numpy as np

def search_documents(query_vector: list[float], top_k: int = 5) -> list[Chunk]:
    """Find the stored chunks closest in meaning to a query.

    Args:
        query_vector: Embedding of the query, from the same model as the chunks.
        top_k: Maximum number of chunks.

    Returns:
        Embedded chunks, closest first. Chunks still waiting for a vector are left out.
    """
    table = get_table("chunks")
    df: pd.DataFrame = (
        table.search(query_vector)
        .where("embedded = true", prefilter=True)     # others only have a placeholder vector
        .limit(top_k)
        .to_pandas()
    )

    df = df.replace({np.nan: None})

    return [
        Chunk(**row) for _, row in df.iterrows()
        if "chunk_id" in row and "text" in row  # basic sanity
    ]
