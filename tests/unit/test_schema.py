import pyarrow as pa


def test_chunks_table_schema(lancedb_app):
    schema = lancedb_app.state.db.open_table("chunks").schema
    assert dict(zip(schema.names, schema.types)) == {
        "chunk_id": pa.string(),
        "doc_id": pa.string(),
        "chunk_idx": pa.int64(),
        "text": pa.string(),
        "vector": pa.list_(pa.float32(), 1536),
        "embedded": pa.bool_(),
        "source_type": pa.string(),
        "source_uri": pa.string(),
        "page": pa.int64(),
        "model_ver": pa.string(),
        "updated_at": pa.timestamp("us"),
        "is_active": pa.bool_(),
    }
