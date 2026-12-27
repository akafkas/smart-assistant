import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncIterator
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from .history_repository import (
    AbstractHistoryRepository,
    AmbiguousTargetError,
    ConflictError,
    InvalidIdentifierError,
    OwnershipError,
    StorageUnavailableError,
    TargetNotFoundError,
    validate_feedback,
)
from .pg import get_engine, make_session_factory
from .redaction import redact_tool_args


def _uuid(value: str | UUID, name: str) -> UUID:
    """Helper: parse a UUID, or raise InvalidIdentifierError naming the wrong argument."""
    try:
        return UUID(str(value))
    except ValueError as exc:
        raise InvalidIdentifierError(f"{name} must be a UUID") from exc


class PostgresHistoryRepository(AbstractHistoryRepository):
    """Permanent chat history in PostgreSQL. Conversation and message IDs must be UUIDs."""

    durable = True

    def __init__(self, async_engine: AsyncEngine | None = None):
        """Use the given engine, for example in tests, or the shared one."""
        self._session_factory = make_session_factory(async_engine or get_engine())

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[AsyncSession]:
        """Helper: one transaction. Commits on success, rolls back on any error."""
        try:
            async with self._session_factory.begin() as session:
                yield session
        except (SQLAlchemyError, OSError) as exc:
            raise StorageUnavailableError("PostgreSQL operation failed") from exc

    async def _ensure_conversation_exists(self, session, user_id: str, thread_id: UUID) -> None:
        """Helper: create the conversation on its first message.

        Raises:
            OwnershipError: It already belongs to a different user.
        """
        await session.execute(
            text("""
                INSERT INTO conversations (id, user_id, created_at, title)
                VALUES (:id, :user_id, :created_at, :title)
                ON CONFLICT (id) DO NOTHING
            """),
            {"id": thread_id, "user_id": user_id, "created_at": datetime.now(timezone.utc),
             "title": f"Chat {str(thread_id)[:8]}"},
        )
        owner = await session.scalar(
            text("SELECT user_id FROM conversations WHERE id = :id"), {"id": thread_id})
        if owner != user_id:
            raise OwnershipError("Conversation belongs to a different user")

    async def _require_assistant_message(self, session, message_id: UUID,
                                         user_id: str | None, thread_id: str | None) -> None:
        """Helper: check that an answer exists and belongs to the given user and thread.

        Raises:
            TargetNotFoundError: It does not. An owner that is None is not checked.
        """
        row = (await session.execute(
            text("""
                SELECT m.role, c.id AS thread_id, c.user_id
                FROM messages m JOIN conversations c ON c.id = m.conversation_id
                WHERE m.id = :id
            """),
            {"id": message_id},
        )).one_or_none()
        if (
            row is None
            or row.role != "assistant"
            or (user_id is not None and row.user_id != user_id)
            or (thread_id is not None and row.thread_id != _uuid(thread_id, "thread_id"))
        ):
            raise TargetNotFoundError("Assistant message not found")

    async def append(self, user_id, thread_id, role, content, metadata=None, *,
                     message_id=None):
        """Only metadata["token_count"] is stored; other metadata has no column."""
        thread_uuid = _uuid(thread_id, "thread_id")
        message_uuid = _uuid(message_id, "message_id") if message_id else uuid4()

        async with self._transaction() as session:
            await self._ensure_conversation_exists(session, user_id, thread_uuid)
            inserted = await session.scalar(
                text("""
                    INSERT INTO messages (id, conversation_id, role, content, ts, token_count)
                    VALUES (:id, :conversation_id, :role, :content, :ts, :token_count)
                    ON CONFLICT (id) DO NOTHING
                    RETURNING id
                """),
                {"id": message_uuid, "conversation_id": thread_uuid, "role": role,
                 "content": content, "ts": datetime.now(timezone.utc),
                 "token_count": (metadata or {}).get("token_count")},
            )
            if inserted is None:
                existing = (await session.execute(
                    text("SELECT conversation_id, role, content FROM messages WHERE id = :id"),
                    {"id": message_uuid},
                )).one()
                if tuple(existing) != (thread_uuid, role, content):
                    raise ConflictError("Message ID is already used for a different message")
        return str(message_uuid)

    async def get(self, user_id, thread_id, limit=None):
        """See AbstractHistoryRepository. Of the metadata, only the token count is returned."""
        if limit is not None and limit <= 0:
            return []
        async with self._transaction() as session:
            rows = (await session.execute(
                # Newest first so LIMIT keeps recent messages; reversed below.
                # A NULL limit means no limit.
                text("""
                    SELECT m.id, m.ts, m.role, m.content, m.token_count, m.feedback
                    FROM messages m JOIN conversations c ON c.id = m.conversation_id
                    WHERE c.id = :thread_id AND c.user_id = :user_id
                    ORDER BY m.ts DESC, m.id DESC
                    LIMIT CAST(:limit AS BIGINT)
                """),
                {"thread_id": _uuid(thread_id, "thread_id"), "user_id": user_id, "limit": limit},
            )).all()
        return [
            {
                "id": str(row.id),
                "ts": row.ts.timestamp(),
                "role": row.role,
                "content": row.content,
                "meta": {} if row.token_count is None else {"token_count": row.token_count},
                "feedback": row.feedback,
            }
            for row in reversed(rows)
        ]

    async def reset(self, user_id, thread_id):
        """See AbstractHistoryRepository. Messages and tool calls are removed by cascade."""
        async with self._transaction() as session:
            # Messages and tool calls are removed by ON DELETE CASCADE.
            await session.execute(
                text("DELETE FROM conversations WHERE id = :id AND user_id = :user_id"),
                {"id": _uuid(thread_id, "thread_id"), "user_id": user_id},
            )

    async def list_threads(self, user_id):
        """See AbstractHistoryRepository. The newest conversation comes first."""
        async with self._transaction() as session:
            ids = await session.scalars(
                text("""
                    SELECT id FROM conversations WHERE user_id = :user_id
                    ORDER BY created_at DESC, id DESC
                """),
                {"user_id": user_id},
            )
            return [str(i) for i in ids]

    async def record_tool_call(self, message_id, tool_name, args_json, duration_ms=None, *,
                               tool_call_id=None, user_id=None, thread_id=None):
        """See AbstractHistoryRepository. Sensitive arguments are redacted first.

        Raises:
            ConflictError: tool_call_id is already used for a different call.
        """
        message_uuid = _uuid(message_id, "message_id")
        call_uuid = _uuid(tool_call_id, "tool_call_id") if tool_call_id else uuid4()

        async with self._transaction() as session:
            await self._require_assistant_message(session, message_uuid, user_id, thread_id)
            inserted = await session.scalar(
                text("""
                    INSERT INTO tool_calls (id, message_id, tool_name, args_json, duration_ms)
                    VALUES (:id, :message_id, :tool_name, CAST(:args_json AS JSON), :duration_ms)
                    ON CONFLICT (id) DO NOTHING
                    RETURNING id
                """),
                {"id": call_uuid, "message_id": message_uuid, "tool_name": tool_name,
                 "args_json": json.dumps(redact_tool_args(tool_name, args_json)),
                 "duration_ms": duration_ms},
            )
            if inserted is None:
                existing = (await session.execute(
                    text("SELECT message_id, tool_name FROM tool_calls WHERE id = :id"),
                    {"id": call_uuid},
                )).one()
                if tuple(existing) != (message_uuid, tool_name):
                    raise ConflictError("Tool call ID is already used for a different call")
        return str(call_uuid)

    async def record_feedback(self, target_id, target_type, feedback_value, tool_name=None, *,
                              tool_call_id=None, user_id=None, thread_id=None):
        """See AbstractHistoryRepository. Sets the feedback column of the rated row."""
        validate_feedback(target_type, feedback_value, tool_name)
        message_uuid = _uuid(target_id, "message_id")

        async with self._transaction() as session:
            await self._require_assistant_message(session, message_uuid, user_id, thread_id)
            if target_type == "message":
                statement = "UPDATE messages SET feedback = :feedback WHERE id = :id"
                row_id = message_uuid
            else:
                statement = "UPDATE tool_calls SET feedback = :feedback WHERE id = :id"
                row_id = await self._find_tool_call(session, message_uuid, tool_name, tool_call_id)
            result = await session.execute(
                text(statement), {"feedback": feedback_value, "id": row_id})
            if result.rowcount != 1:
                raise TargetNotFoundError("Feedback target not found")

    async def _find_tool_call(self, session, message_id: UUID, tool_name: str,
                              tool_call_id: str | None) -> UUID:
        """Helper: return the ID of the tool call that a rating refers to.

        Raises:
            TargetNotFoundError: The answer has no matching call.
            AmbiguousTargetError: Several match, and tool_call_id was not given.
        """
        ids = (await session.scalars(
            text("SELECT id FROM tool_calls WHERE message_id = :message_id AND tool_name = :name"),
            {"message_id": message_id, "name": tool_name},
        )).all()
        if tool_call_id:
            wanted = _uuid(tool_call_id, "tool_call_id")
            ids = [i for i in ids if i == wanted]
        if not ids:
            raise TargetNotFoundError("Tool call not found")
        if len(ids) > 1:
            raise AmbiguousTargetError("Several calls match; tool_call_id is required")
        return ids[0]

    async def get_feedback(self, message_id, *, user_id=None, thread_id=None):
        """See AbstractHistoryRepository. Tool calls are sorted by name, then ID."""
        message_uuid = _uuid(message_id, "message_id")
        async with self._transaction() as session:
            await self._require_assistant_message(session, message_uuid, user_id, thread_id)
            rating = await session.scalar(
                text("SELECT feedback FROM messages WHERE id = :id"), {"id": message_uuid})
            calls = (await session.execute(
                text("""
                    SELECT id, tool_name, feedback FROM tool_calls
                    WHERE message_id = :id ORDER BY tool_name, id
                """),
                {"id": message_uuid},
            )).all()
        return {
            "message_id": str(message_uuid),
            "feedback": rating,
            "tool_calls": [
                {"id": str(c.id), "tool_name": c.tool_name, "feedback": c.feedback}
                for c in calls
            ],
        }
