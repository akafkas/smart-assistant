# Smart Assistant

An AI agent with a chat interface, built on the [OpenAI Agents SDK](https://github.com/openai/openai-agents-python). It decides for itself when to use its tools. It comes with two: one searches your own documents (retrieval-augmented generation, or RAG), and one sends email. [Adding your own](#add-a-tool) takes a Python function and a few labels.

You add text or files in one window, and a moment later you can ask about them in another. The app runs on your machine, and the model can be one from OpenAI or a local one through Ollama.

![A fact is added in the vector panel, and the chat then answers a question about it](docs/images/panel-to-chat.gif)

- **Agent** with document search and email, open to more tools.
- **Chat** with answers that appear as they are written, the assistant's search steps, and voice input and output in English and Greek.
- **Vector panel** for adding, uploading, editing, searching, and deleting the text the assistant can use.
- **Ratings** for each answer and for each tool call, stored so that they can be analyzed later.
- **History** in Redis, PostgreSQL, or both.

## Philosophy and design

A few ideas shaped most decisions in this code.

**Show what is really happening.** "Searching for…" appears when a search starts and changes when it ends. Tool steps are never simulated. The answer that is stored is exactly the text that was shown.

**A failure should be visible or repaired, never silent.** If an answer cannot be saved, the chat says so. If Kafka or the embedding model is down, a new chunk is still saved, stays marked as not embedded, and is retried until it succeeds. A rating that cannot be saved goes back to what it was.

**Each store does the job it is good at.** LanceDB finds similar text, Kafka hands work to the background, Redis keeps recent history close, and PostgreSQL keeps what should last. By default PostgreSQL is not even needed.

**Keep it plain and easy to extend.** One Python backend, two frontends, and no framework on top of the agent SDK. A tool is an ordinary function. Once registered, its calls are timed, shown in the chat, stored, and open to ratings without further code.

**Collect feedback, do not act on it.** Ratings are kept as data. Nothing in the app trains on them or changes its behavior because of them.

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

**Adding a document.** The backend splits it into chunks of 500 words that overlap by 50 and saves them at once. The embedding worker then gives each chunk its vector. Every open panel follows along over a WebSocket: new rows appear, ⏳ turns into ✅, and edits and deletions show up without reloading.

![Two panel windows: uploads, edits, and deletions in one appear in the other](docs/images/panel-live-sync.gif)

**Asking a question.** The agent receives the last 20 messages of the conversation and chooses its next step: answer, or call a tool first. `document_search` returns the five closest chunks of your documents, and `send_email` sends a message if you have set that up. The agent's text and tool steps are streamed to the chat. When the answer is stored, the chat receives its ID and can offer the rating buttons.

![An answer with its search step and rating buttons](docs/images/chat.png)

[docs/FEEDBACK_SYSTEM_IMPLEMENTATION.md](docs/FEEDBACK_SYSTEM_IMPLEMENTATION.md) covers the database schema, the WebSocket events, the feedback API, and what happens when a store fails, with example queries.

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

In `.env`, remove the OpenAI block at the top, uncomment the Ollama block below it, and set `OPENAI_AGENTS_DISABLE_TRACING=1`. Any chat model that supports tools should work. `granite4:3b` is small and fast but weak in Greek; `gemma4:12b` handled both languages well. This was tested with Ollama 0.40.

Vectors from different embedding models cannot be mixed. If you change the embedding model later, rename or delete the `data` folder first and add your documents again.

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

Press Ctrl+C in the terminals, then run `docker compose stop`. PostgreSQL data is kept. Redis keeps history in memory only, so it is cleared.

### If a port is taken

| Port | Used by | To change it |
|---|---|---|
| 3000 | Vector panel | `npm run dev -- --port 3002`, and add the address to `CORS_ORIGINS` in `.env` |
| 5173 | Chat | `npm run dev -- --port 5174`, and add the address to `CORS_ORIGINS` in `.env` |
| 5432 | PostgreSQL | `POSTGRES_PORT` and the port in `PG_URL`, both in `.env` |
| 6379, 8000, 9092, 9644 | Redis, backend, Redpanda | These need to be free |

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

To look inside:

```bash
docker exec -it smart-assistant-postgres psql -U chat -d chatdb
```

Or use pgAdmin at <http://localhost:5050>. Log in with the `PGADMIN_*` values from `.env`, and add a server with the host `smart-assistant-postgres` and port `5432`:

```bash
docker compose --profile admin up -d smart-assistant-pgadmin
```

The database password is set when the database is first created. Changing it in `.env` later does not change it there. To run migrations yourself, set `PG_AUTO_MIGRATE=false` and use `poetry run alembic upgrade head`.

### Voice

Voice output needs internet access. Voice input runs locally and needs `ffmpeg`, `whisper-cli` from [whisper.cpp](https://github.com/ggml-org/whisper.cpp), and a model at `~/.whispercpp/ggml-base-q8_0.bin`.

### Email

Set the `SMTP_*` values and `FROM_ADDR` to let the assistant send email. It sends without asking for confirmation, so leave this off unless you want that.

## What leaves your machine

- **With OpenAI:** your questions, recent messages, and the document text that is embedded or found by a search. The Agents SDK also sends a trace of each answer to OpenAI, unless you set `OPENAI_AGENTS_DISABLE_TRACING=1`.
- **With Ollama** and tracing disabled: none of that.
- **With voice output on:** the text of each answer goes to Google's text-to-speech service.
- **With `LOGFIRE_TOKEN` set:** logs go to Logfire, including search queries and email recipients.

## Deployment

The app is developed to run locally and is not packaged for a server yet, but nothing about it is unusual: a FastAPI app, two web frontends, and services that run in containers. The addresses of Redis, PostgreSQL, the model, and the frontends are already settings. Before putting it on a server, you would need to:

- add a login, because anyone who can reach the app can use it and change its documents
- make the Kafka address a setting; it is `localhost:9092` in `producer.py` and `embedding_worker.py`
- write a Dockerfile for the backend, and serve everything over HTTPS
- send the chat's `/api` requests to the backend, which the development server does now
- keep the `data` folder on permanent storage, and run a single backend process, because live updates and LanceDB are local to it

## Limitations

- There is no login. The browser creates the user ID, so use this on your own machine and do not expose it to a network. The chat also works only on `localhost` or over HTTPS.
- Reloading the chat starts a new conversation. Earlier ones stay stored but are not shown.
- A document search briefly blocks the server, which other open chats can notice.
- Tables in answers are shown as plain text.
- Small local models sometimes answer without searching, or make things up.

## Tests

```bash
docker compose --profile test up -d --wait redis redpanda smart-assistant-postgres-test
poetry run pytest
```

The tests never call a model provider or touch your data. PostgreSQL tests use a disposable database; set `TEST_PG_URL` to use another one, whose name must end in `_test`. The Redis test uses database 15, or `TEST_REDIS_URL`.

A test fails when a service it needs is missing, so a passing run means that everything was tested. To skip those tests, name what you don't have:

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
