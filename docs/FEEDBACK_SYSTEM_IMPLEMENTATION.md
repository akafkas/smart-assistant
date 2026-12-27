# Chat persistence and feedback

How conversations, tool calls and ratings are stored, and how a rating in the chat UI reaches the database.

```mermaid
flowchart LR
    UI[React chat] -- questions, answers --> WS[WebSocket route]
    UI -- ratings --> REST[Feedback route]
    WS --> Agent[Agent and tools]
    WS --> Repo[History repository]
    REST --> Repo
    Repo --> Redis[(Redis)]
    Repo --> PG[(PostgreSQL)]
```

LanceDB still stores document vectors and Kafka still carries embedding requests. Neither is involved in chat history.

## Schema

```mermaid
erDiagram
    conversations ||--o{ messages : contains
    messages ||--o{ tool_calls : "answer used"
    conversations {
        uuid id PK "the chat thread ID"
        varchar user_id
        timestamptz created_at
        text title
    }
    messages {
        uuid id PK
        uuid conversation_id FK
        varchar role
        text content
        timestamptz ts
        int token_count "null if unknown"
        int feedback "1, -1 or null"
    }
    tool_calls {
        uuid id PK
        uuid message_id FK
        varchar tool_name
        json args_json
        int duration_ms "null if not measured"
        int feedback "1, -1 or null"
    }
```

Deleting a conversation deletes its messages and tool calls. A tool call belongs to the assistant message it helped produce, and each invocation has its own row, even when a tool runs twice for one answer.

`feedback` is `1` for positive, `-1` for negative and `NULL` for not rated. A new rating replaces the old one. Rating an answer does not affect the ratings of its tools, or the reverse.

## Migrations

| Revision | Change |
|---|---|
| `ac8bbbe6d3cc` | Creates the three tables without feedback |
| `b1f2e3d4c5a6` | Adds a separate `feedback` table |
| `c6d7e8f9a0b1` | Moves ratings into `messages.feedback` and `tool_calls.feedback`, then drops the `feedback` table |

The last revision checks that every rating was copied before it drops the table; if not, the whole migration rolls back. Downgrading restores the table and all rating values, but not the original row IDs or rating times, because the columns do not store them.

When PostgreSQL is enabled, the backend upgrades the schema at startup. A PostgreSQL advisory lock makes several processes starting together take turns. Set `PG_AUTO_MIGRATE=false` to run `alembic upgrade head` yourself instead. The backend never downgrades or recreates a database.

## Repositories

Routes only use `AbstractHistoryRepository` (`storage/history_repository.py`). `get_history_repo()` picks the implementation from `DUAL_WRITE_PG` and `READ_SOURCE`:

- `RedisHistoryRepository` keeps the newest 200 messages of a thread for 7 days. Both limits are configurable.
- `PostgresHistoryRepository` keeps everything until the thread is reset. It requires thread IDs to be UUIDs and refuses to add messages to another user's conversation. Of the message metadata, it stores only the token count.
- `TeeRepository` writes to both and reads from one.

Tool arguments are redacted before they are stored: values with names such as `password`, `token` or `api_key`, strings that look like API keys, and the recipient and body of `send_email`. This is pattern matching, so an unusual secret inside free text can still get through.

### Dual writes

The two writes are not one atomic transaction. PostgreSQL is always written first, whichever store is used for reading.

| What fails | Result |
|---|---|
| PostgreSQL | Two retries, then the operation fails. Redis is not written. |
| Redis only | Two retries, then the operation succeeds and `partial_write_failure` is logged. That thread is read from PostgreSQL from then on. |

The list of threads to read from PostgreSQL is kept in memory. After a backend restart, a thread that missed a Redis write is read from Redis again, with the missing messages absent, until it expires or is reset. If that matters, use `READ_SOURCE=pg`. Turning on dual writes does not copy existing Redis history to PostgreSQL.

## IDs

The backend creates each message and tool-call UUID once and uses it everywhere: Redis, PostgreSQL, WebSocket events, the UI and feedback requests. Retrying a write with the same ID and data has no effect. Reusing an ID for different data is an error.

## Life of a message

All events of one answer carry the same `response_id`.

| Step | WebSocket event |
|---|---|
| The connection opens | `{"type": "session", "feedback_token": "..."}` |
| The user message is stored and the last 20 messages go to the agent | |
| A tool starts | `{"type": "tool_running", "name": "...", "tool_call_id": "...", "query": "..."}` |
| A tool ends | `{"type": "tool_complete", ...}` or `{"type": "tool_error", ...}` |
| The answer is written, piece by piece | `{"token": "..."}` |
| The answer and its tool calls are stored | `{"type": "message_id", "message_id": "..."}` |
| The turn is over | `{"event": "EOS"}` |

The answer is streamed as the model writes it, and the pieces together are exactly the text that is stored. `document_search` also sends a short, redacted `query` when it starts. The UI enables the rating buttons when `message_id` arrives. If the answer cannot be stored, the UI gets an `error` event instead and that answer cannot be rated.

Tool durations are measured around the actual call (`agent/tool_tracking.py`).

## Feedback API

Every request needs the `X-Session-Token` header with the `feedback_token` from the WebSocket.

```
POST /api/feedback/message
{"message_id": "<uuid>", "feedback_value": 1}

POST /api/feedback/tool
{"message_id": "<uuid>", "tool_name": "document_search", "feedback_value": -1, "tool_call_id": "<uuid>"}

GET /api/feedback/debug/<message_id>
```

`tool_call_id` may be left out when the answer used that tool only once. The debug route returns the stored ratings, without any content, and exists only when `ENVIRONMENT=development`.

| Status | Meaning |
|---|---|
| 200 | Rating stored |
| 401 | Session token missing or invalid |
| 404 | No such assistant message or tool call in this conversation |
| 409 | Several calls match; send `tool_call_id` |
| 422 | Invalid UUID or rating |
| 503 | Storage unavailable |

## Queries for evaluation

These are read-only. Run them with `docker compose exec smart-assistant-postgres psql -U chat -d chatdb`.

```sql
-- 1. Conversations
SELECT count(*) FROM conversations;

-- 2. Messages by role
SELECT role, count(*) FROM messages GROUP BY role;

-- 3. Rated assistant messages
SELECT count(feedback) AS rated FROM messages WHERE role = 'assistant';

-- 4. Positive, negative and unrated answers
SELECT count(*) FILTER (WHERE feedback = 1)     AS positive,
       count(*) FILTER (WHERE feedback = -1)    AS negative,
       count(*) FILTER (WHERE feedback IS NULL) AS unrated
FROM messages WHERE role = 'assistant';

-- 5. Coverage: share of answers that were rated
SELECT round(count(feedback)::numeric / nullif(count(*), 0), 3) AS coverage
FROM messages WHERE role = 'assistant';

-- 6. Share of positive ratings among rated answers
SELECT round(avg((feedback = 1)::int), 3) AS positive_share
FROM messages WHERE role = 'assistant' AND feedback IS NOT NULL;

-- 7. Calls per tool
SELECT tool_name, count(*) AS calls FROM tool_calls GROUP BY tool_name ORDER BY calls DESC;

-- 8. Average duration per tool, over measured calls only
SELECT tool_name, round(avg(duration_ms)) AS avg_ms, count(duration_ms) AS measured
FROM tool_calls GROUP BY tool_name;

-- 9. Ratings per tool
SELECT tool_name,
       count(*) FILTER (WHERE feedback = 1)     AS positive,
       count(*) FILTER (WHERE feedback = -1)    AS negative,
       count(*) FILTER (WHERE feedback IS NULL) AS unrated
FROM tool_calls GROUP BY tool_name;

-- 10. Answer ratings by tool used. DISTINCT counts an answer once per tool,
--     however often it called that tool. An answer that used two tools appears
--     under both, so the rows do not add up to the number of answers.
SELECT coalesce(u.tool_name, '(no tool)') AS tool,
       count(*)                                AS answers,
       count(*) FILTER (WHERE m.feedback = 1)  AS positive,
       count(*) FILTER (WHERE m.feedback = -1) AS negative
FROM messages m
LEFT JOIN (SELECT DISTINCT message_id, tool_name FROM tool_calls) u ON u.message_id = m.id
WHERE m.role = 'assistant'
GROUP BY 1 ORDER BY 1;
```

Ratings are voluntary, so they may not represent all answers: people tend to rate very good or very bad ones. A link between a tool and better ratings does not show that the tool caused them. The ratings are only stored; nothing in the application trains on them or changes its behavior because of them.

## Limitations

- There is no login. The browser generates the user ID, and anyone who knows both a user ID and a thread ID can open that conversation. The session token only prevents rating messages of a conversation the caller has not opened.
- Without `SESSION_SECRET`, tokens become invalid when the backend restarts. Set it when running more than one backend process.
- The UI starts a new thread on every page load and does not show earlier conversations or their ratings.
- In Redis-only mode, messages and ratings expire together with the history.
- If storing a tool call fails after its answer was stored, the failure is logged and rating that tool returns 404.
