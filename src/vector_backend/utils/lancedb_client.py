import lancedb
from pathlib import Path

from vector_backend.libs.db.models import EMBEDDING_MODEL, PLACEHOLDER_VECTOR, utc_now

def get_lancedb_connection(db_path: str = "./data/lancedb"):
    """Connect to LanceDB and return the connection."""
    path = Path(db_path)
    path.mkdir(parents=True, exist_ok=True)
    return lancedb.connect(str(path))

def ensure_table_exists(db, table_name: str = "chunks"):
    """Ensure the table exists in the database, create it if it doesn't."""
    if table_name in db.table_names():
        return db.open_table(table_name)

    # The schema is inferred from a row that is deleted right away.
    dummy_chunk = {
        "chunk_id": "dummy",
        "doc_id": "dummy_doc",
        "chunk_idx": 0,
        "text": "",
        "vector": PLACEHOLDER_VECTOR,
        "embedded": False,
        "source_type": "text",
        "source_uri": "dummy.txt",
        "page": 1,
        "model_ver": EMBEDDING_MODEL,
        "updated_at": utc_now(),
        "is_active": True
    }
    table = db.create_table(table_name, data=[dummy_chunk], mode="overwrite")
    table.delete(where="chunk_id == 'dummy'")
    return table

def fill_missing_vectors(table) -> None:
    """Give chunks that wait for an embedding the placeholder vector.

    Earlier versions saved uploads without a vector, and the table cannot be
    read once only some of those are embedded.
    """
    if table.count_rows("embedded = false"):
        table.update(where="embedded = false", values={"vector": PLACEHOLDER_VECTOR})

def get_table(table_name: str = "chunks", db_path: str = "./data/lancedb"):
    """Get or create a LanceDB table with the specified name."""
    db = get_lancedb_connection(db_path)
    return ensure_table_exists(db, table_name)
