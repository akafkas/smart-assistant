"""The backend for the vector panel's browser test, started by playwright.config.ts.

Runs the real application on port 8001 with a temporary data folder and fake
embeddings, so the test cannot reach your chunks, chat history or OpenAI key.
"""
import os
import tempfile
from uuid import uuid4

os.environ["OPENAI_API_KEY"] = "test-key"
os.environ["EMBEDDING_SIZE"] = "1536"              # whatever .env says

import uvicorn
from fastapi.middleware.cors import CORSMiddleware

from vector_backend import main
from vector_backend.config import Settings
from vector_backend.libs.kafka import embedding_worker, producer

PANEL_URL = "http://localhost:3100"


async def do_nothing():
    """Stands in for the Redis monitor, which this server does not need."""


if __name__ == "__main__":
    main.settings = Settings(_env_file=None, dual_write_pg=False, read_source="redis")
    main.redis_monitor_task = do_nothing
    producer.EMBEDDING_TOPIC = embedding_worker.EMBEDDING_TOPIC = f"test_panel_{uuid4().hex}"
    embedding_worker.get_embedding = lambda text: [0.5] * 1536
    embedding_worker.RETRY_INTERVAL = 1               # works without Kafka too
    main.app.add_middleware(CORSMiddleware, allow_origins=[PANEL_URL], allow_methods=["*"],
                            allow_headers=["*"])
    with tempfile.TemporaryDirectory() as folder:
        os.chdir(folder)                              # LanceDB lives in ./data
        uvicorn.run(main.app, host="127.0.0.1", port=8001, log_level="warning")
