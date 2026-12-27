"""Fills in the vectors of stored chunks.

Kafka delivers requests as chunks are added. LanceDB's `embedded` column is what
counts, though: a chunk whose request was lost, or whose embedding failed, stays
marked as not embedded and is retried until it succeeds.
"""
import asyncio
import itertools
import json

from aiokafka import AIOKafkaConsumer

from vector_backend.libs.db.models import utc_now
from vector_backend.libs.kafka.producer import EMBEDDING_TOPIC
from vector_backend.libs.kafka.schemas import EmbeddingRequest
from vector_backend.libs.logging.logger import logger
from vector_backend.libs.websockets.manager import manager
from vector_backend.rag.embeddings import get_embedding

MAX_RECONNECT_DELAY = 30        # seconds
STOP_TIMEOUT = 3                # seconds
RETRY_INTERVAL = 60             # seconds between checks for chunks that were missed
MAX_RETRY_ROUNDS = 10           # longest wait of a failing chunk, in intervals


def _pending_text(table, chunk_id: str) -> str | None:
    """Helper: text of a chunk that still needs a vector, or None."""
    escaped_id = chunk_id.replace("'", "''")
    rows = (table.search().where(f"chunk_id = '{escaped_id}' AND embedded = false")
            .select(["text"]).limit(1).to_list())
    return rows[0]["text"] if rows else None


async def embed_chunk(app, chunk_id: str) -> bool:
    """Embed one chunk if it needs it. Returns False if that failed."""
    # One at a time, so the consumer and the retry task never embed the same chunk.
    async with app.state.embedding_lock:
        try:
            table = app.state.db.open_table("chunks")
            text = _pending_text(table, chunk_id)
            if text is None:
                return True

            vector = await asyncio.to_thread(get_embedding, text)

            table = app.state.db.open_table("chunks")
            if _pending_text(table, chunk_id) != text:
                return True             # edited or deleted meanwhile; an edit has its own request
            table.update(
                where=f"chunk_id = '{chunk_id}'",
                values={"vector": vector, "embedded": True, "updated_at": utc_now()},
            )
        except Exception as e:
            logger.error("chunk_embedding_failed", chunk_id=chunk_id, error=str(e))
            return False

    logger.info("chunk_embedded", chunk_id=chunk_id)
    await manager.broadcast(json.dumps({"event": "item_embedded", "chunk_id": chunk_id}))
    return True


async def consume_embeddings(app):
    """Embed chunks as their requests arrive. Reconnects whenever Kafka goes away."""
    delay = 1
    while True:
        consumer = AIOKafkaConsumer(
            EMBEDDING_TOPIC,
            bootstrap_servers="localhost:9092",
            group_id="embedder-group",
            enable_auto_commit=True,
            auto_offset_reset="earliest"
        )
        try:
            await consumer.start()
            logger.info("embedding_worker_connected")
            delay = 1
            async for msg in consumer:
                try:
                    request = EmbeddingRequest.model_validate_json(msg.value)
                except ValueError:
                    logger.error("embedding_request_invalid", offset=msg.offset)
                    continue
                await embed_chunk(app, request.chunk_id)
        except Exception as e:
            logger.warning("embedding_worker_disconnected", error=str(e), retry_in=delay)
        finally:
            try:
                # Leaving the group waits for the broker, which may be gone.
                await asyncio.wait_for(consumer.stop(), STOP_TIMEOUT)
            except asyncio.TimeoutError:
                logger.warning("embedding_worker_stop_timeout")
        await asyncio.sleep(delay)
        delay = min(delay * 2, MAX_RECONNECT_DELAY)


async def retry_pending_embeddings(app):
    """Embed chunks that have no vector yet: at startup, then once per interval.

    A chunk that fails is retried less and less often. The others are not
    affected, so one that OpenAI always rejects does not hold them up.
    """
    waits = {}    # chunk_id -> (round of the next attempt, rounds waited before it)
    for current_round in itertools.count():
        try:
            table = app.state.db.open_table("chunks")
            rows = (table.search().where("embedded = false").select(["chunk_id"])
                    .limit(table.count_rows() + 1).to_list())
            pending = [row["chunk_id"] for row in rows]
        except Exception as e:
            logger.error("pending_embeddings_check_failed", error=str(e))
            pending = []

        waits = {chunk_id: waits[chunk_id] for chunk_id in pending if chunk_id in waits}
        for chunk_id in pending:
            next_attempt, waited = waits.get(chunk_id, (0, 0))
            if current_round < next_attempt:
                continue
            if await embed_chunk(app, chunk_id):
                waits.pop(chunk_id, None)
            else:
                wait = min(max(1, waited * 2), MAX_RETRY_ROUNDS)
                waits[chunk_id] = (current_round + wait, wait)

        if waits:
            logger.warning("embeddings_pending", chunks=len(waits))
        await asyncio.sleep(RETRY_INTERVAL)
