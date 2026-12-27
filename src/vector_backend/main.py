import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from vector_backend.config import settings
from vector_backend.libs.kafka.embedding_worker import consume_embeddings, retry_pending_embeddings
from vector_backend.libs.logging.logger import logger
from vector_backend.libs.logging.middleware import RequestContextMiddleware
from vector_backend.libs.redis.monitoring import redis_monitor_task
from vector_backend.routes import (
    chunks,
    feedback,
    query,
    speak,
    transcribe,
    upload,
    websocket,
    websocket_chat,
)
from vector_backend.storage.pg import dispose_engine, run_database_migrations
from vector_backend.utils.lancedb_client import (
    ensure_table_exists,
    fill_missing_vectors,
    get_lancedb_connection,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Prepare the application at startup and clean up at shutdown.

    Startup migrates PostgreSQL if it is used, opens LanceDB, and starts the
    background tasks. Shutdown cancels the tasks and closes the database pool.
    """
    # ── PostgreSQL schema (only when PostgreSQL is enabled) ────
    if settings.uses_postgres:
        if settings.pg_auto_migrate:
            await run_database_migrations()
        else:
            logger.info("pg_migrations_skipped", reason="PG_AUTO_MIGRATE=false")

    # ── LanceDB ────
    app.state.db = get_lancedb_connection()
    fill_missing_vectors(ensure_table_exists(app.state.db))
    app.state.embedding_lock = asyncio.Lock()

    # ── Background tasks: embedding worker and Redis MONITOR ────
    tasks = [
        asyncio.create_task(consume_embeddings(app)),
        asyncio.create_task(retry_pending_embeddings(app)),
    ]
    if settings.uses_redis:
        tasks.append(asyncio.create_task(redis_monitor_task()))
    logger.info("startup_complete")

    yield

    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await dispose_engine()


app = FastAPI(lifespan=lifespan)

for module in (websocket, query, websocket_chat, speak, feedback, upload, transcribe, chunks):
    app.include_router(module.router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestContextMiddleware)


@app.get("/ping")
async def ping():
    """Health check: return {"ok": True} while the backend is running."""
    logger.info("ping_handler")          # extra breadcrumb
    return {"ok": True}
