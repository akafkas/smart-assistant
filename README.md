# Smart Assistant

An AI agent with a chat interface, built on the [OpenAI Agents SDK](https://github.com/openai/openai-agents-python). The agent decides when to use its tools: one searches your documents (retrieval-augmented generation, or RAG), and one sends email. [Add your own](#add-a-tool) with a Python function and a few labels.

Add text or files in one window and ask about them in another, seconds later. Smart Assistant runs on your machine, with a model from OpenAI or a local one through Ollama.

![A fact is added in the vector panel, and the chat then answers a question about it](docs/images/panel-to-chat.gif)

- **Agent** with document search, email, and any tool you add.
- **Chat** with answers that appear as they are written, the assistant's search steps, and voice input and output in English and Greek.
- **Vector panel** for adding, uploading, editing, searching, and deleting the text the assistant can use.
- **Ratings** for each answer and for each tool call, stored for analysis.
- **History** in Redis, PostgreSQL, or both.

## Philosophy and design

Five principles shape the code.

**Show what is really happening.** "Searching for…" appears when a search starts and changes when it ends. Tool steps are never simulated. The answer that is stored is exactly the text that was shown.

**Failures are visible or repaired, never silent.** If an answer cannot be saved, the chat says so. If Kafka or the embedding model is down, a new chunk is still saved, stays marked as not embedded, and is retried until it succeeds. A rating that cannot be saved goes back to what it was.

**Each store has one job.** LanceDB finds similar text, Kafka moves work to the background, Redis serves recent history, and PostgreSQL, which is optional, keeps the permanent record.

**Simple to read, simple to extend.** One Python backend, two frontends, and the agent SDK used directly. A tool is an ordinary function. Once registered, its calls are timed, shown in the chat, stored, and ready to be rated.

**Feedback is data.** Every rating is stored with the answer or tool call it belongs to, ready for analysis. The assistant's behavior changes only when you change it.

## How it works

```mermaid
flowchart LR
    Panel[Vector panel<br/>Next.js] -- text and files --> API
    Chat[Chat<br/>React] -- questions, ratings --> API
    API[Backend<br/>FastAPI] -- live updates --> Panel
    API -- answer, word by word --> Chat
    API --> Agent[Agent]
    Agent --> Model[OpenAI or Ollama]
    Agent -- search --> Lance[(LanceDB<br/>text and vectors)]
    API -- chunks --> Lance
    API -- embedding requests --> Kafka[Redpanda<br/>Kafka API]
    Kafka --> Worker[Embedding worker<br/>part of the backend]
    Worker -- vectors --> Lance
    API -- history, ratings --> Redis[(Redis)]
    API -- history, ratings --> PG[(PostgreSQL<br/>optional)]
```

**Adding a document.** The backend splits it into chunks of 500 words that overlap by 50 and saves them at once. The embedding worker then adds a vector to each chunk. Every open panel updates live over a WebSocket: new rows appear, ⏳ turns into ✅, and edits and deletions show up at once.

![Two panel windows: uploads, edits, and deletions in one appear in the other](docs/images/panel-live-sync.gif)

**Asking a question.** The agent receives the last 20 messages of the conversation and chooses its next step: answer, or call a tool first. `document_search` returns the five closest chunks of your documents, and `send_email` sends a message through your SMTP server. Text and tool steps stream to the chat. Once the answer is stored, the chat receives its ID and the rating buttons become active.

![An answer with its search step and rating buttons](docs/images/chat.png)

[docs/FEEDBACK_SYSTEM_IMPLEMENTATION.md](docs/FEEDBACK_SYSTEM_IMPLEMENTATION.md) covers the database schema, WebSocket events, feedback API, failure handling, and example queries.

## Add a tool

1. Write a function in [`agent.py`](src/vector_backend/agent/agent.py). The agent reads its name, type hints, and docstring to decide when to use it:

   ```python
   @function_tool(failure_error_function=report_tool_failure)
   def count_words(text: str) -> int:
       """Count the words in *text*."""
       return len(text.split())
   ```

2. Add it to the agent at the bottom of the same file:

   ```python
   tools=[tracked(document_search), tracked(send_email), tracked(count_words)],
   ```

3. Give it an icon and labels, such as "Counting words", in [`toolDisplay.js`](ui/chatbot/src/utils/toolDisplay.js). Without them the chat shows a general label, and `npm test` in `ui/chatbot` reminds you.

Arguments with names like `password` or `token` are removed before a call is stored. If your tool receives other private data, list those arguments in [`redaction.py`](src/vector_backend/storage/redaction.py).

## Run it

You need:

- Python 3.10 to 3.13 and [Poetry](https://python-poetry.org)
- Node.js 20.9 or newer
- Docker with Docker Compose
- An OpenAI API key, or [Ollama](https://ollama.com)

### 1. Choose a model

```bash
cp .env.example .env
```

**OpenAI:** set `OPENAI_API_KEY` in `.env`.

**Ollama:** download a chat model and an embedding model:

```bash
ollama pull granite4:3b
ollama pull qwen3-embedding:0.6b
```

In `.env`, remove the OpenAI block at the top, uncomment the Ollama block below it, and set `OPENAI_AGENTS_DISABLE_TRACING=1`. You can use other chat models that support tools: `granite4:3b` is small, fast, and best for English, and `gemma4:12b` handles both English and Greek. Tested with Ollama 0.40.

Each `data` folder belongs to one embedding model. To switch models, start with a new folder: rename or delete `data`, then add your documents again.

### 2. Start the backend

```bash
poetry install
docker compose up -d --wait redis redpanda
poetry run uvicorn vector_backend.main:app
```

### 3. Start the frontends

Each in its own terminal:

```bash
cd ui/vector-panel
npm ci
npm run dev
```

```bash
cd ui/chatbot
npm ci
npm run dev
```

Open the panel at <http://localhost:3000> and add some text or a file. When it shows ✅, open the chat at <http://localhost:5173> and ask about it.

### Stop

Press Ctrl+C in the terminals, then run `docker compose stop`. PostgreSQL data is kept. Redis stores history in memory and starts empty the next time.

### If a port is taken

| Port | Used by | To change it |
|---|---|---|
| 3000 | Vector panel | `npm run dev -- --port 3002`, and add the address to `CORS_ORIGINS` in `.env` |
| 5173 | Chat | `npm run dev -- --port 5174`, and add the address to `CORS_ORIGINS` in `.env` |
| 5432 | PostgreSQL | `POSTGRES_PORT` and the port in `PG_URL`, both in `.env` |
| 6379, 8000, 9092, 9644 | Redis, backend, Redpanda | Fixed |

## Options

All settings are described in [.env.example](.env.example). Restart the backend after changing them.

### Keep history in PostgreSQL

| `DUAL_WRITE_PG` | `READ_SOURCE` | Writes to | Reads from |
|---|---|---|---|
| `false` | `redis` | Redis | Redis (default) |
| `false` | `pg` | PostgreSQL | PostgreSQL |
| `true` | `redis` | Both | Redis |
| `true` | `pg` | Both | PostgreSQL |

Choose a mode in `.env`, set `POSTGRES_PASSWORD`, and use the same password in `PG_URL`. Then start the database and restart the backend, which creates the tables:

```bash
docker compose up -d --wait smart-assistant-postgres
```

To query the data:

```bash
docker exec -it smart-assistant-postgres psql -U chat -d chatdb
```

Or use pgAdmin at <http://localhost:5050>. Log in with the `PGADMIN_*` values from `.env`, and add a server with the host `smart-assistant-postgres` and port `5432`:

```bash
docker compose --profile admin up -d smart-assistant-pgadmin
```

The database keeps the password it was created with; later changes in `.env` do not affect it. To run migrations yourself, set `PG_AUTO_MIGRATE=false` and use `poetry run alembic upgrade head`.

### Voice

Voice output uses Google's text-to-speech service. Voice input runs locally and needs `ffmpeg`, `whisper-cli` from [whisper.cpp](https://github.com/ggml-org/whisper.cpp), and a model at `~/.whispercpp/ggml-base-q8_0.bin`.

### Email

Set the `SMTP_*` values and `FROM_ADDR` to enable the email tool. The assistant sends messages directly, without a confirmation step.

## What leaves your machine

- **With OpenAI:** your questions, recent messages, and the document text that is embedded or found by a search. The Agents SDK also sends a trace of each answer to OpenAI, unless you set `OPENAI_AGENTS_DISABLE_TRACING=1`.
- **With Ollama** and tracing disabled: nothing. Questions, documents, and answers stay on your machine.
- **With voice output on:** the text of each answer goes to Google's text-to-speech service.
- **With `LOGFIRE_TOKEN` set:** logs go to Logfire, including search queries and email recipients.

## Deployment

Smart Assistant runs locally out of the box. The addresses of Redis, PostgreSQL, the model, and the frontends are settings, and the supporting services already run in containers. To host it on a server:

- **Authentication:** add a login in front of the API and the WebSockets.
- **Kafka address:** move `localhost:9092` from `producer.py` and `embedding_worker.py` into the settings.
- **Packaging:** add a Dockerfile for the backend, and serve everything over HTTPS.
- **Routing:** forward the chat's `/api` requests to the backend, as the Vite server does in development.
- **Storage:** keep the `data` folder on a persistent volume, and run one backend process, which owns LanceDB and the live updates.

## Limitations

- **Single user:** there is no login, and the browser creates the user ID. Keep the app on your own machine until you add authentication.
- **Browser access:** the chat needs `localhost` or HTTPS.
- **Conversations:** every page load starts a new one. Earlier ones stay in storage and are not shown.
- **Concurrency:** a document search pauses other requests while it runs.
- **Formatting:** tables in answers appear as plain text.
- **Models:** answer quality depends on the model. Small local ones sometimes skip the search or invent facts.

## Tests

```bash
docker compose --profile test up -d --wait redis redpanda smart-assistant-postgres-test
poetry run pytest
```

The tests never call a model provider or touch your data. PostgreSQL tests use a disposable database; set `TEST_PG_URL` to use another one, whose name must end in `_test`. The Redis test uses database 15, or `TEST_REDIS_URL`.

A passing run means everything was tested: a missing service fails its tests. To skip them instead, name the services:

```bash
poetry run pytest --allow-missing=whisper,ffmpeg,internet,postgres,redis,kafka
```

For the frontends, `npm test` in `ui/chatbot` checks how the chat handles events, and `npm test` in `ui/vector-panel` checks live updates in a real browser. The second one needs `npx playwright install chromium` once, and starts its own backend with temporary data. Stop the panel's `npm run dev` first.

The workflow in `.github/workflows/tests.yml` runs all of this on GitHub, except the two tests that need Whisper.

## Repository layout

| Folder | Contents |
|---|---|
| `src/vector_backend` | Backend: `routes`, `agent`, `rag` (embedding and search), `storage` (history), `libs` (Kafka, Redis, logging), `voice`, `alembic` (migrations) |
| `ui/chatbot` | Chat, built with React and Vite |
| `ui/vector-panel` | Vector panel, built with Next.js |
| `tests` | Backend tests |
| `docs` | Storage and feedback in detail |

## License

MIT. See [LICENSE](LICENSE).
