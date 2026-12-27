"""Tool tracking through the real agent SDK, and redaction of stored arguments."""
import time
from uuid import UUID

import msgpack
import pytest
from agents import Runner, set_tracing_disabled

from vector_backend.agent import agent as agent_module
from vector_backend.agent.tool_tracking import ToolCallTracker
from vector_backend.storage.history_repository import ConflictError
from vector_backend.storage.redaction import REDACTED, redact_tool_args

from tests.fake_model import FakeModel, answer, tool_call

set_tracing_disabled(True)


async def run_agent(monkeypatch, *turns, search=lambda query: []):
    """Helper: run the real agent with scripted model turns.

    Returns:
        The SDK's result, the recorded tool calls, and the events that were sent.
    """
    monkeypatch.setattr(agent_module, "get_embedding", lambda query: query)
    monkeypatch.setattr(agent_module, "search_documents", lambda query, top_k: search(query))
    events = []

    async def notify(event):
        """Collect the events."""
        events.append(event)
    tracker = ToolCallTracker(notify)
    agent = agent_module.assistant.clone(model=FakeModel(*turns))
    result = await Runner.run(agent, "question", context=tracker)
    return result, tracker.calls, events


@pytest.mark.asyncio
async def test_parallel_calls_of_one_tool_stay_separate(monkeypatch):
    def search(query):
        time.sleep(0.02)
        return []
    _, calls, events = await run_agent(
        monkeypatch,
        [tool_call("document_search", query="a"), tool_call("document_search", query="b")],
        [tool_call("document_search", query="c")],
        [answer("done")],
        search=search)

    assert [c["args"] for c in calls] == [{"query": "a"}, {"query": "b"}, {"query": "c"}]
    assert len({UUID(c["id"]) for c in calls}) == 3
    assert all(c["duration_ms"] >= 20 for c in calls)
    for call in calls:
        assert [e["type"] for e in events if e["tool_call_id"] == call["id"]] == [
            "tool_running", "tool_complete"]


@pytest.mark.asyncio
async def test_failed_tool_is_reported_without_details(monkeypatch):
    def search(query):
        raise RuntimeError("secret detail")
    result, calls, events = await run_agent(
        monkeypatch, [tool_call("document_search", query="a")], [answer("sorry")], search=search)

    assert result.final_output == "sorry"              # the run itself continues
    assert [e["type"] for e in events] == ["tool_running", "tool_error"]
    assert "secret detail" not in str(events)
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_no_tools_means_no_records(monkeypatch):
    _, calls, events = await run_agent(monkeypatch, [answer("hi")])
    assert calls == events == []


@pytest.mark.parametrize("name", [
    "password", "passwd", "db_password", "Passphrase", "client_secret", "apiKey", "API-KEY",
    "Authorization", "credentials", "private_key", "Cookie", "token", "Access-Token"])
def test_sensitive_names_are_redacted(name):
    assert redact_tool_args("any", {name: "value"}) == {name: REDACTED}
    assert redact_tool_args("any", {"nested": [{name: {"deep": 1}}]}) == {"nested": [{name: REDACTED}]}


@pytest.mark.parametrize("name", ["max_tokens", "query", "path", "author"])
def test_ordinary_names_are_kept(name):
    assert redact_tool_args("any", {name: "value"}) == {name: "value"}


def test_redaction():
    args = {"query": "a sk-abcdefghijklmnopqrstuvwx b", "api_key": "k", "max_tokens": 5,
            "nested": [{"Access-Token": "t", "note": "Bearer abc.def"}]}
    assert redact_tool_args("document_search", args) == {
        "query": f"a {REDACTED} b", "api_key": REDACTED, "max_tokens": 5,
        "nested": [{"Access-Token": REDACTED, "note": REDACTED}]}
    assert redact_tool_args("send_email", {"recipient": "a@example.com", "subject": "s", "body": "b"}) \
        == {"recipient": REDACTED, "subject": "s", "body": REDACTED}


@pytest.mark.asyncio
async def test_arguments_and_duration_are_stored(tee_repo, redis_repo, fetch, ids):
    message_id = await tee_repo.append(*ids, "assistant", "sent")
    await tee_repo.record_tool_call(message_id, "send_email",
                                    {"recipient": "a@example.com", "subject": "s"}, 42)
    expected = {"recipient": REDACTED, "subject": "s"}
    [row] = await fetch("SELECT args_json, duration_ms FROM tool_calls WHERE message_id = :id",
                        id=UUID(message_id))
    [raw] = await redis_repo.r.hvals(f"tool_call:{message_id}:send_email")
    assert (row.args_json, row.duration_ms) == (expected, 42)
    assert msgpack.loads(raw)["args"] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["message", "tool"])
async def test_tool_call_id_cannot_be_reused_for_another_call(pg_repo, fetch, ids, change):
    first = await pg_repo.append(*ids, "assistant", "first")
    second = await pg_repo.append(*ids, "assistant", "second")
    call_id = await pg_repo.record_tool_call(first, "document_search", {"query": "x"}, 5)
    reused = (second, "document_search") if change == "message" else (first, "send_email")

    with pytest.raises(ConflictError):
        await pg_repo.record_tool_call(*reused, {}, tool_call_id=call_id)
    [row] = await fetch("SELECT message_id, tool_name, duration_ms FROM tool_calls WHERE id = :id",
                        id=UUID(call_id))
    assert tuple(row) == (UUID(first), "document_search", 5)
