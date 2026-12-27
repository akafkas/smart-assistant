import asyncio

from confluent_kafka import KafkaException, Producer

from vector_backend.libs.kafka.schemas import EmbeddingRequest
from vector_backend.libs.logging.logger import logger

EMBEDDING_TOPIC = "embedding_requests"
FLUSH_TIMEOUT_SECONDS = 2

producer = Producer({"bootstrap.servers": "localhost:9092"})


def delivery_report(err, msg):
    """Callback of the Kafka producer: log whether a message was delivered.

    Args:
        err: The delivery error, or None on success.
        msg: The message, with its topic and partition.
    """
    if err is not None:
        logger.error("kafka_delivery_failed", error=str(err))
    else:
        logger.info("kafka_message_delivered", topic=msg.topic(), partition=msg.partition())


async def request_embeddings(chunk_ids: list[str]) -> None:
    """Ask the embedding worker to embed chunks that are already stored.

    A request that Kafka does not accept is only logged: the chunk stays marked
    as not embedded, and retry_pending_embeddings() picks it up.
    """
    try:
        for chunk_id in chunk_ids:
            producer.produce(
                EMBEDDING_TOPIC,
                value=EmbeddingRequest(chunk_id=chunk_id).model_dump_json().encode("utf-8"),
                callback=delivery_report,
            )
        # flush() blocks, so it must not run on the event loop.
        undelivered = await asyncio.to_thread(producer.flush, FLUSH_TIMEOUT_SECONDS)
    except (BufferError, KafkaException) as e:
        logger.error("embedding_request_failed", error=str(e))
    else:
        if undelivered:
            logger.warning("embedding_request_delayed", undelivered=undelivered)
