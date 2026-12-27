from fastapi import APIRouter, UploadFile, HTTPException, Request
from uuid import uuid4
import json

from vector_backend.utils.parsers import UnsupportedFileType, read_file_to_text
from vector_backend.utils.chunk_utils import split_text_to_chunks
from vector_backend.libs.db.models import PLACEHOLDER_VECTOR
from vector_backend.libs.kafka.producer import request_embeddings
from vector_backend.libs.logging.logger import logger
from vector_backend.libs.websockets.manager import manager

router = APIRouter()

@router.post("/upload")
async def upload_file(file: UploadFile, request: Request):
    """Split an uploaded file into chunks, store them, and request their embeddings.

    Returns:
        The new doc_id and the number of chunks. Errors: 415 for an unsupported
        file type, 422 for a file without readable text, 500 if saving fails.
    """
    # 1. Parse uploaded file
    try:
        raw_text, source_type = await read_file_to_text(file)
    except UnsupportedFileType as e:
        raise HTTPException(status_code=415, detail=str(e))
    except Exception as e:
        logger.warning("upload_unreadable", error_type=type(e).__name__)
        raise HTTPException(status_code=422, detail="The file could not be read")

    if not raw_text.strip():
        raise HTTPException(status_code=422, detail="The file contains no text")

    try:
        doc_id = str(uuid4())

        # 2. Chunk the text
        chunks = split_text_to_chunks(
            text=raw_text,
            doc_id=doc_id,
            source_type=source_type,
            window=500,
            overlap=50
        )

        # 3. Open LanceDB table and prepare records
        table = request.app.state.db.open_table("chunks")
        records = []
        for chunk in chunks:
            data = chunk.model_dump(exclude={"vector"})
            data["updated_at"] = data["updated_at"].isoformat()
            records.append(data)

        # 4. Add records to LanceDB
        table.add([{**record, "vector": PLACEHOLDER_VECTOR} for record in records])

        # 5. Broadcast items to frontend
        for record in records:
            await manager.broadcast(json.dumps({
                "event": "item_created",
                "item": record
            }))

        # 6. Ask the worker to embed the chunks
        await request_embeddings([record["chunk_id"] for record in records])
        logger.info("document_uploaded", doc_id=doc_id, chunks=len(records))

        return {"doc_id": doc_id, "chunks_sent": len(records)}

    except Exception:
        logger.exception("upload_failed")
        raise HTTPException(status_code=500, detail="The file could not be saved")
