"""The same contract, checked against every repository."""
from uuid import UUID, uuid4

import msgpack
import pytest

from vector_backend.config import Settings
from vector_backend.storage.history_repository import (
    AmbiguousTargetError,
    ConflictError,
    InvalidIdentifierError,
    OwnershipError,
    TargetNotFoundError,
)
from vector_backend.storage.tee_repository import TeeRepository

pytestmark = pytest.mark.asyncio


@pytest.fixture(params=["redis", "pg", "tee_reading_redis", "tee_reading_pg"])
def repo(request):
    """Every repository in turn, including dual writes in both directions."""
    if request.param == "redis":
        return request.getfixturevalue("redis_repo")
    pg = request.getfixturevalue("pg_repo")
    if request.param == "pg":
        return pg
    redis = request.getfixturevalue("redis_repo")
    return TeeRepository(redis, pg) if request.param == "tee_reading_redis" else TeeRepository(pg, redis)


async def test_append_and_get(repo, ids):
    assert await repo.get(*ids) == []

    question_id = await repo.append(*ids, "user", "Ποιο είναι το ερώτημα;")
    explicit_id = str(uuid4())
    assert await repo.append(*ids, "assistant", "An answer", message_id=explicit_id) == explicit_id

    messages = await repo.get(*ids)
    assert UUID(question_id)
    assert [m["id"] for m in messages] == [question_id, explicit_id]
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "Ποιο είναι το ερώτημα;"
    assert set(messages[0]) == {"id", "ts", "role", "content", "meta", "feedback"}
    assert messages[1]["feedback"] is None


async def test_limit_returns_newest_messages_oldest_first(repo, ids):
    for i in range(5):
        await repo.append(*ids, "user", str(i))
    assert [m["content"] for m in await repo.get(*ids, limit=2)] == ["3", "4"]
    assert [m["content"] for m in await repo.get(*ids, limit=50)] == list("01234")
    assert await repo.get(*ids, limit=0) == []


async def test_repeated_append_is_stored_once(repo, ids):
    message_id = str(uuid4())
    for _ in range(2):
        await repo.append(*ids, "user", "hi", message_id=message_id)
    assert len(await repo.get(*ids)) == 1
    with pytest.raises(ConflictError):
        await repo.append(*ids, "user", "something else", message_id=message_id)
    with pytest.raises(ConflictError):
        await repo.append(ids[0], str(uuid4()), "user", "hi", message_id=message_id)


async def test_threads_and_users_are_isolated(repo, ids):
    user, thread = ids
    other_thread, other_user = str(uuid4()), f"user-{uuid4()}"
    await repo.append(user, thread, "user", "first")
    await repo.append(user, other_thread, "user", "second")
    await repo.append(other_user, str(uuid4()), "user", "third")

    assert set(await repo.list_threads(user)) == {thread, other_thread}
    assert [m["content"] for m in await repo.get(user, thread)] == ["first"]
    assert await repo.get(other_user, thread) == []


async def test_reset_removes_only_that_thread(repo, ids):
    user, thread = ids
    other_thread = str(uuid4())
    message_id = await repo.append(user, thread, "assistant", "one")
    await repo.append(user, other_thread, "user", "two")
    await repo.record_tool_call(message_id, "document_search", {"query": "x"})
    await repo.record_feedback(message_id, "message", 1)

    await repo.reset(f"user-{uuid4()}", thread)        # not the owner: no effect
    assert len(await repo.get(user, thread)) == 1

    await repo.reset(user, thread)
    assert await repo.get(user, thread) == []
    assert await repo.list_threads(user) == [other_thread]
    with pytest.raises(TargetNotFoundError):
        await repo.get_feedback(message_id)


async def test_message_and_tool_feedback_are_independent(repo, ids):
    message_id = await repo.append(*ids, "assistant", "answer")
    call_id = await repo.record_tool_call(message_id, "document_search", {"query": "x"}, 12)

    await repo.record_feedback(message_id, "message", 1)
    await repo.record_feedback(message_id, "tool", -1, "document_search")
    assert await repo.get_feedback(message_id) == {
        "message_id": message_id,
        "feedback": 1,
        "tool_calls": [{"id": call_id, "tool_name": "document_search", "feedback": -1}],
    }

    for _ in range(2):                                 # change it, then repeat it
        await repo.record_feedback(message_id, "message", -1)
    assert (await repo.get(*ids))[0]["feedback"] == -1
    assert (await repo.get_feedback(message_id))["tool_calls"][0]["feedback"] == -1


async def test_repeated_tool_needs_a_call_id(repo, ids):
    message_id = await repo.append(*ids, "assistant", "answer")
    first = await repo.record_tool_call(message_id, "document_search", {"query": "a"})
    second = await repo.record_tool_call(message_id, "document_search", {"query": "b"})
    assert await repo.record_tool_call(
        message_id, "document_search", {"query": "b"}, tool_call_id=second) == second

    with pytest.raises(AmbiguousTargetError):
        await repo.record_feedback(message_id, "tool", 1, "document_search")
    await repo.record_feedback(message_id, "tool", 1, "document_search", tool_call_id=second)

    calls = (await repo.get_feedback(message_id))["tool_calls"]
    assert {c["id"]: c["feedback"] for c in calls} == {first: None, second: 1}


async def test_feedback_rejects_wrong_targets(repo, ids):
    user, thread = ids
    question_id = await repo.append(user, thread, "user", "question")
    answer_id = await repo.append(user, thread, "assistant", "answer")
    other_answer_id = await repo.append(user, thread, "assistant", "other answer")
    call_id = await repo.record_tool_call(answer_id, "document_search", {})

    not_found = [
        dict(target_id=str(uuid4()), target_type="message"),
        dict(target_id=question_id, target_type="message"),
        dict(target_id=answer_id, target_type="message", user_id="someone-else"),
        dict(target_id=answer_id, target_type="message", user_id=user, thread_id=str(uuid4())),
        dict(target_id=answer_id, target_type="tool", tool_name="send_email"),
        dict(target_id=other_answer_id, target_type="tool", tool_name="document_search",
             tool_call_id=call_id),
    ]
    for target in not_found:
        with pytest.raises(TargetNotFoundError):
            await repo.record_feedback(feedback_value=1, **target)
    for value in (0, 2, True, None):
        with pytest.raises(ValueError):
            await repo.record_feedback(answer_id, "message", value)
    with pytest.raises(TargetNotFoundError):
        await repo.record_tool_call(question_id, "document_search", {})


# ── Behavior specific to one store ──────────────────────────────────────────

async def test_pg_refuses_another_users_conversation(pg_repo, ids):
    await pg_repo.append(*ids, "user", "mine")
    with pytest.raises(OwnershipError):
        await pg_repo.append("someone-else", ids[1], "user", "not mine")
    assert len(await pg_repo.get(*ids)) == 1


async def test_pg_requires_uuid_threads(pg_repo):
    with pytest.raises(InvalidIdentifierError):
        await pg_repo.append("user", "not-a-uuid", "user", "hi")


async def test_pg_lists_newest_thread_first(pg_repo, ids):
    threads = [str(uuid4()) for _ in range(3)]
    for thread in threads:
        await pg_repo.append(ids[0], thread, "user", "hi")
    assert await pg_repo.list_threads(ids[0]) == threads[::-1]


async def test_pg_stores_title_and_token_count(pg_repo, fetch, ids):
    await pg_repo.append(*ids, "assistant", "hi", {"token_count": 7})
    [row] = await fetch(
        "SELECT c.title, m.token_count FROM conversations c JOIN messages m "
        "ON m.conversation_id = c.id WHERE c.id = :id", id=UUID(ids[1]))
    assert tuple(row) == (f"Chat {ids[1][:8]}", 7)


async def test_redis_limits_length_and_sets_expiry(redis_repo, ids):
    redis_repo.max_len = 3
    for i in range(5):
        message_id = await redis_repo.append(*ids, "assistant", str(i))
    await redis_repo.record_tool_call(message_id, "document_search", {})
    await redis_repo.record_feedback(message_id, "message", 1)
    assert [m["content"] for m in await redis_repo.get(*ids)] == ["2", "3", "4"]
    for key in await redis_repo.r.keys("*"):
        assert 0 < await redis_repo.r.ttl(key) <= redis_repo.ttl


async def test_redis_reads_messages_stored_before_ids_existed(redis_repo, ids):
    old = {"ts": 1.0, "role": "user", "content": "old", "meta": {}}
    await redis_repo.r.lpush(f"chat:{ids[0]}:{ids[1]}", msgpack.dumps(old))
    assert await redis_repo.get(*ids) == [{**old, "id": None, "feedback": None}]


async def test_redis_thread_listing_treats_user_id_literally(redis_repo):
    await redis_repo.append("a", "t1", "user", "hi")
    await redis_repo.append("ab", "t2", "user", "hi")
    await redis_repo.append("a:b", "t3", "user", "hi")
    assert await redis_repo.list_threads("a") == ["t1"]
    assert await redis_repo.list_threads("*") == []


# ── Configuration ───────────────────────────────────────────────────────────

PG = "postgresql+asyncpg://u:hunter2@localhost/db"


@pytest.mark.parametrize("dual_write, source, expected", [
    (False, "redis", "RedisHistoryRepository"),
    (False, "pg", "PostgresHistoryRepository"),
    (True, "redis", ("RedisHistoryRepository", "PostgresHistoryRepository")),
    (True, "pg", ("PostgresHistoryRepository", "RedisHistoryRepository")),
])
async def test_factory(monkeypatch, dual_write, source, expected):
    from vector_backend import storage
    from vector_backend.storage import pg
    settings = Settings(_env_file=None, dual_write_pg=dual_write, read_source=source, pg_url=PG)
    monkeypatch.setattr(storage, "settings", settings)
    monkeypatch.setattr(pg, "settings", settings)
    storage.get_history_repo.cache_clear()
    try:
        repo = storage.get_history_repo()
        assert storage.get_history_repo() is repo
        names = (type(repo.primary).__name__, type(repo.secondary).__name__) \
            if isinstance(repo, TeeRepository) else type(repo).__name__
        assert names == expected
    finally:
        storage.get_history_repo.cache_clear()
        await pg.dispose_engine()


async def test_settings_validation(monkeypatch):
    for name in ("PG_URL", "DUAL_WRITE_PG", "READ_SOURCE"):
        monkeypatch.delenv(name, raising=False)
    assert not Settings(_env_file=None).uses_postgres
    for bad in (dict(read_source="mysql"), dict(read_source="pg"), dict(dual_write_pg=True),
                dict(dual_write_pg=True, pg_url="mysql://u:hunter2@localhost/db")):
        with pytest.raises(ValueError) as error:
            Settings(_env_file=None, **bad)
        assert "hunter2" not in str(error.value)
