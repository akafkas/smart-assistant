import asyncio
from typing import Awaitable, Callable
from uuid import uuid4

from vector_backend.libs.logging.logger import logger

from .history_repository import AbstractHistoryRepository, HistoryError, StorageUnavailableError

RETRY_DELAYS = (0.1, 0.3)  # seconds; two retries after the first attempt


async def _with_retry(operation: Callable[[], Awaitable]):
    """Helper: run an operation, trying again up to twice while the store is unavailable."""
    for delay in RETRY_DELAYS:
        try:
            return await operation()
        except StorageUnavailableError:
            await asyncio.sleep(delay)
    return await operation()


class TeeRepository(AbstractHistoryRepository):
    """
    Writes to two repositories and reads from the primary one.

    The two writes are not atomic. The durable store is always written first,
    whichever store is primary: if it fails, the operation fails and the other
    store is left alone. If only the second write fails, the durable record
    stands, the failure is logged, and reads of that thread come from the
    durable store until the thread is reset or the process restarts.

    IDs are generated here, so both stores share them and retries are safe.
    """

    durable = True

    def __init__(self, primary: AbstractHistoryRepository, secondary: AbstractHistoryRepository):
        """Combine two stores.

        Args:
            primary: The store to read from.
            secondary: The other one. Which is written first depends on their
                *durable* attribute, not on this order.
        """
        self.primary = primary
        self.secondary = secondary
        self._durable, self._cache = (
            (primary, secondary) if primary.durable else (secondary, primary)
        )
        self._stale_threads: set[tuple[str, str]] = set()

    async def _write(self, method: str, thread: tuple[str | None, str | None],
                     *args, **kwargs) -> bool:
        """Helper: run one write on both stores; return whether the second also succeeded."""
        ids = {"conversation_id": thread[1]}
        ids.update({k: v for k, v in kwargs.items() if k in ("message_id", "tool_call_id") and v})
        try:
            await _with_retry(lambda: getattr(self._durable, method)(*args, **kwargs))
        except StorageUnavailableError:
            logger.error("durable_write_failed", operation=method, **ids)
            raise
        try:
            await _with_retry(lambda: getattr(self._cache, method)(*args, **kwargs))
        except HistoryError as exc:
            if None not in thread:
                self._stale_threads.add(thread)
            logger.warning("partial_write_failure", operation=method,
                           error_type=type(exc).__name__, **ids)
            return False
        logger.info("dual_write_complete", operation=method, **ids)
        return True

    def _reader(self, user_id: str | None, thread_id: str | None) -> AbstractHistoryRepository:
        """Helper: return the store to read a thread from."""
        return self._durable if (user_id, thread_id) in self._stale_threads else self.primary

    async def append(self, user_id, thread_id, role, content, metadata=None, *,
                     message_id=None):
        """See AbstractHistoryRepository. Both stores receive the same message ID."""
        message_id = str(message_id or uuid4())
        await self._write("append", (user_id, thread_id), user_id, thread_id, role, content,
                          metadata, message_id=message_id)
        return message_id

    async def get(self, user_id, thread_id, limit=None):
        """See AbstractHistoryRepository. Reads from one store and never mixes the two."""
        return await self._reader(user_id, thread_id).get(user_id, thread_id, limit)

    async def reset(self, user_id, thread_id):
        """See AbstractHistoryRepository. Afterwards the thread is read from the primary again."""
        if await self._write("reset", (user_id, thread_id), user_id, thread_id):
            self._stale_threads.discard((user_id, thread_id))

    async def list_threads(self, user_id):
        """See AbstractHistoryRepository. Uses the durable store if any thread of the user is stale."""
        stale = any(user == user_id for user, _ in self._stale_threads)
        return await (self._durable if stale else self.primary).list_threads(user_id)

    async def record_tool_call(self, message_id, tool_name, args_json, duration_ms=None, *,
                               tool_call_id=None, user_id=None, thread_id=None):
        """See AbstractHistoryRepository. Both stores receive the same tool call ID."""
        tool_call_id = str(tool_call_id or uuid4())
        await self._write("record_tool_call", (user_id, thread_id), message_id, tool_name,
                          args_json, duration_ms, tool_call_id=tool_call_id,
                          user_id=user_id, thread_id=thread_id)
        return tool_call_id

    async def record_feedback(self, target_id, target_type, feedback_value, tool_name=None, *,
                              tool_call_id=None, user_id=None, thread_id=None):
        """See AbstractHistoryRepository. The rating is written to both stores."""
        await self._write("record_feedback", (user_id, thread_id), target_id, target_type,
                          feedback_value, tool_name, tool_call_id=tool_call_id,
                          user_id=user_id, thread_id=thread_id)

    async def get_feedback(self, message_id, *, user_id=None, thread_id=None):
        """See AbstractHistoryRepository. Reads from one store, like get()."""
        return await self._reader(user_id, thread_id).get_feedback(
            message_id, user_id=user_id, thread_id=thread_id)
