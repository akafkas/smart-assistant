import hashlib, re, time, uuid, msgpack
from contextlib import contextmanager
from typing import List, Dict
from redis.exceptions import RedisError
from .redis_client import get_redis
from .history_repository import (
    AbstractHistoryRepository,
    AmbiguousTargetError,
    ConflictError,
    StorageUnavailableError,
    TargetNotFoundError,
    validate_feedback,
)
from .redaction import redact_tool_args
from vector_backend.config import settings


@contextmanager
def _redis_errors():
    """Helper: raise Redis and connection errors as StorageUnavailableError."""
    try:
        yield
    except (RedisError, OSError) as exc:
        raise StorageUnavailableError("Redis operation failed") from exc


class RedisHistoryRepository(AbstractHistoryRepository):
    """
    Keys, all expiring after the configured TTL:
      chat:{user}:{thread}                      list of messages, newest first
      message:{message_id}                      owner and role of a message
      tool_call:{message_id}:{tool_name}        hash of tool_call_id -> invocation
      feedback:message:{message_id}             message rating
      feedback:tool:{message_id}:{tool_name}:{tool_call_id}   tool rating
      chat_keys:{user}:{thread}                 every other key of the thread, for reset
    """

    def __init__(self, redis_client=None):
        """Use the given client, for example in tests, or the shared one."""
        self.r = redis_client or get_redis()
        self.ttl = settings.redis_history_ttl_seconds
        self.max_len = settings.max_messages_per_thread

    def _key(self, user: str, thread: str) -> str:
        """Helper: key of the message list of a thread."""
        return f"chat:{user}:{thread}"

    def _index_key(self, user: str, thread: str) -> str:
        """Helper: key of the set that lists a thread's other keys."""
        return f"chat_keys:{user}:{thread}"

    def _track(self, pipe, user: str, thread: str, key: str) -> None:
        """Helper: queue commands that expire *key* and register it for reset()."""
        index = self._index_key(user, thread)
        pipe.expire(key, self.ttl)
        pipe.sadd(index, key)
        pipe.expire(index, self.ttl)

    async def _assistant_message(self, message_id, user_id, thread_id) -> Dict:
        """Helper: return the owner record of an answer.

        Raises:
            TargetNotFoundError: The answer is missing or expired, or belongs to a
                different user or thread. An owner that is None is not checked.
        """
        raw = await self.r.get(f"message:{message_id}")
        owner = msgpack.loads(raw) if raw else None
        if (
            owner is None
            or owner["role"] != "assistant"
            or (user_id is not None and owner["user_id"] != user_id)
            or (thread_id is not None and owner["thread_id"] != thread_id)
        ):
            raise TargetNotFoundError("Assistant message not found")
        return owner

    async def append(self, user_id, thread_id, role, content, metadata=None, *,
                     message_id=None):
        """See AbstractHistoryRepository. Keeps only the newest messages and renews their expiry."""
        message_id = str(uuid.UUID(message_id)) if message_id else str(uuid.uuid4())
        item = {"id": message_id, "ts": time.time(), "role": role, "content": content,
                "meta": metadata or {}}
        owner = {"user_id": user_id, "thread_id": thread_id, "role": role,
                 "digest": hashlib.sha256(content.encode()).hexdigest()}
        k = self._key(user_id, thread_id)
        owner_key = f"message:{message_id}"

        async def write(pipe):
            """Helper: the transaction. Does nothing if the message is already stored."""
            existing = await pipe.get(owner_key)
            if existing and msgpack.loads(existing) != owner:
                raise ConflictError("Message ID is already used for a different message")
            pipe.multi()
            if existing:                      # retry of a completed write
                return
            pipe.lpush(k, msgpack.dumps(item))
            pipe.ltrim(k, 0, self.max_len - 1)
            pipe.expire(k, self.ttl)
            pipe.set(owner_key, msgpack.dumps(owner))
            self._track(pipe, user_id, thread_id, owner_key)

        with _redis_errors():
            await self.r.transaction(write, owner_key)
        return message_id

    async def get(self, user_id: str, thread_id: str,
                limit: int | None = None) -> List[Dict]:
        """See AbstractHistoryRepository. Messages stored before IDs existed have the ID None."""
        if limit is not None and limit <= 0:
            return []
        key = self._key(user_id, thread_id)

        with _redis_errors():
            if limit is None:                     # full thread
                raw = await self.r.lrange(key, 0, -1)
            else:                                 # newest N messages
                # grab indices 0 … limit-1 (still newest→older)
                raw = await self.r.lrange(key, 0, limit - 1)

            # The list is newest→oldest; reverse so caller sees oldest→newest
            messages = [msgpack.loads(b) for b in reversed(raw)]
            if not messages:
                return []
            # Messages stored by earlier versions have no ID.
            ratings = await self.r.mget(
                [f"feedback:message:{m.get('id')}" for m in messages])

        for message, rating in zip(messages, ratings):
            message.setdefault("id", None)
            message["feedback"] = msgpack.loads(rating)["feedback_value"] if rating else None
        return messages


    async def reset(self, user_id, thread_id):
        """See AbstractHistoryRepository. Deletes every key listed for the thread."""
        index = self._index_key(user_id, thread_id)
        with _redis_errors():
            related = await self.r.smembers(index)
            await self.r.delete(self._key(user_id, thread_id), index, *related)

    async def list_threads(self, user_id):
        """See AbstractHistoryRepository. The order is not defined."""
        prefix = f"chat:{user_id}:"
        pattern = re.sub(r"([*?\[\]\\])", r"\\\1", prefix) + "*"
        threads = set()                       # SCAN may return a key twice
        with _redis_errors():
            async for key in self.r.scan_iter(match=pattern, count=100):
                thread = (key.decode() if isinstance(key, bytes) else key)[len(prefix):]
                if ":" not in thread:         # else: another user whose ID contains ":"
                    threads.add(thread)
        return list(threads)

    async def record_tool_call(self, message_id, tool_name, args_json, duration_ms=None, *,
                               tool_call_id=None, user_id=None, thread_id=None):
        """See AbstractHistoryRepository. Sensitive arguments are redacted first."""
        tool_call_id = str(uuid.UUID(tool_call_id)) if tool_call_id else str(uuid.uuid4())
        key = f"tool_call:{message_id}:{tool_name}"
        call = {"id": tool_call_id, "message_id": message_id, "tool_name": tool_name,
                "args": redact_tool_args(tool_name, args_json), "duration_ms": duration_ms,
                "ts": time.time()}
        with _redis_errors():
            owner = await self._assistant_message(message_id, user_id, thread_id)
            async with self.r.pipeline(transaction=True) as pipe:
                pipe.hsetnx(key, tool_call_id, msgpack.dumps(call))
                self._track(pipe, owner["user_id"], owner["thread_id"], key)
                await pipe.execute()
        return tool_call_id

    async def record_feedback(self, target_id, target_type, feedback_value, tool_name=None, *,
                              tool_call_id=None, user_id=None, thread_id=None):
        """See AbstractHistoryRepository. The rating expires like the messages."""
        validate_feedback(target_type, feedback_value, tool_name)
        with _redis_errors():
            owner = await self._assistant_message(target_id, user_id, thread_id)
            if target_type == "message":
                key = f"feedback:message:{target_id}"
            else:
                call_ids = [i.decode() if isinstance(i, bytes) else i for i in
                            await self.r.hkeys(f"tool_call:{target_id}:{tool_name}")]
                if tool_call_id:
                    call_ids = [i for i in call_ids if i == str(tool_call_id)]
                if not call_ids:
                    raise TargetNotFoundError("Tool call not found")
                if len(call_ids) > 1:
                    raise AmbiguousTargetError("Several calls match; tool_call_id is required")
                key = f"feedback:tool:{target_id}:{tool_name}:{call_ids[0]}"
                target_id = call_ids[0]
            entry = {"target_id": target_id, "target_type": target_type,
                     "feedback_value": feedback_value, "tool_name": tool_name,
                     "timestamp": time.time()}
            async with self.r.pipeline(transaction=True) as pipe:
                pipe.setex(key, self.ttl, msgpack.dumps(entry))
                self._track(pipe, owner["user_id"], owner["thread_id"], key)
                await pipe.execute()

    async def get_feedback(self, message_id, *, user_id=None, thread_id=None):
        """See AbstractHistoryRepository. Tool calls are sorted by name, then ID."""
        with _redis_errors():
            owner = await self._assistant_message(message_id, user_id, thread_id)
            keys = [k.decode() if isinstance(k, bytes) else k for k in
                    await self.r.smembers(self._index_key(owner["user_id"], owner["thread_id"]))]
            calls = []
            for key in keys:
                if key.startswith(f"tool_call:{message_id}:"):
                    calls += [msgpack.loads(v) for v in await self.r.hvals(key)]
            calls.sort(key=lambda c: (c["tool_name"], c["id"]))
            ratings = await self.r.mget(
                [f"feedback:message:{message_id}"]
                + [f"feedback:tool:{message_id}:{c['tool_name']}:{c['id']}" for c in calls])

        values = [msgpack.loads(r)["feedback_value"] if r else None for r in ratings]
        return {
            "message_id": message_id,
            "feedback": values[0],
            "tool_calls": [
                {"id": c["id"], "tool_name": c["tool_name"], "feedback": value}
                for c, value in zip(calls, values[1:])
            ],
        }
