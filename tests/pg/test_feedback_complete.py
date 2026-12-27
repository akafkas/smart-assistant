"""From a question over WebSocket to stored ratings, with a scripted model."""
import asyncio
from uuid import UUID

import pytest
from agents import set_tracing_disabled
from fastapi import FastAPI, WebSocketDisconnect
from fastapi.testclient import TestClient
from structlog.testing import capture_logs

from vector_backend.agent import agent as agent_module
from vector_backend.main import app
from vector_backend.routes import feedback, websocket_chat
from vector_backend.storage import get_history_repo
from vector_backend.storage.history_repository import StorageUnavailableError

from tests.fake_model import FakeModel, answer, tool_call

set_tracing_disabled(True)


@pytest.fixture
def chat(monkeypatch, request):
    """client(repo, *model_turns) -> TestClient"""
    monkeypatch.setattr(agent_module, "get_embedding", lambda query: query)
    monkeypatch.setattr(agent_module, "search_documents", lambda query, top_k: [])

    def client(repo, *turns):
        """Start the chat with this repository and these scripted model turns."""
        test_app = FastAPI()
        test_app.include_router(websocket_chat.router)
        test_app.include_router(feedback.router)
        test_app.dependency_overrides[get_history_repo] = lambda: repo
        model = FakeModel(*turns)
        monkeypatch.setattr(websocket_chat, "assistant",
                            agent_module.assistant.clone(model=model))
        client = TestClient(test_app).__enter__()
        request.addfinalizer(lambda: client.__exit__(None, None, None))
        client.model = model
        return client
    return client


def ask(socket, question):
    """Send a question and collect the events up to the end of the answer."""
    socket.send_text(question)
    events = []
    while not events or events[-1].get("event") != "EOS":
        events.append(socket.receive_json())
    return events


def kinds(events):
    """Event names in order, with a run of tokens counted once."""
    names = [e.get("type") or e.get("event") or next(iter(e)) for e in events]
    return [name for i, name in enumerate(names) if name != "token" or names[i - 1:i] != ["token"]]


def streamed(events):
    """Helper: the pieces of answer text among the events."""
    return [e["token"] for e in events if "token" in e]


def find(events, kind):
    """Helper: the first event of the given type."""
    return next(e for e in events if e.get("type") == kind)


def test_chat_and_feedback(chat, tee_repo, redis_repo, fetch, ids):
    user, thread = ids
    client = chat(tee_repo,
                  [tool_call("document_search", query="report")], [answer("The answer")])
    run = client.portal.call

    with client.websocket_connect(f"/ws/chat/{user}/{thread}") as socket:
        session = socket.receive_json()
        assert "token" not in session                  # the UI would show it as an answer
        events = ask(socket, "What does the report say?")

    assert kinds(events) == ["tool_running", "tool_complete", "token", "message_id", "EOS"]
    assert len({e["response_id"] for e in events}) == 1
    message_id = find(events, "message_id")["message_id"]
    call_id = find(events, "tool_running")["tool_call_id"]
    headers = {"X-Session-Token": session["feedback_token"]}

    def rate(kind, value, **target):
        response = client.post(f"/api/feedback/{kind}", headers=headers, json={
            "message_id": message_id, "feedback_value": value, **target})
        assert response.status_code == 200, response.text

    async def rows():
        return [tuple(r) for r in await fetch("""
            SELECT c.user_id, m.id, m.role, m.content, m.token_count, m.feedback,
                   t.id, t.tool_name, t.args_json, t.feedback
            FROM conversations c JOIN messages m ON m.conversation_id = c.id
            LEFT JOIN tool_calls t ON t.message_id = m.id
            WHERE c.id = :id ORDER BY m.ts""", id=UUID(thread))]

    rate("message", 1)
    rate("tool", -1, tool_name="document_search", tool_call_id=call_id)
    question, reply = run(rows)
    assert question[2:4] == ("user", "What does the report say?")
    assert reply == (user, UUID(message_id), "assistant", "The answer", 9, 1,
                     UUID(call_id), "document_search", {"query": "report"}, -1)
    assert run(redis_repo.get_feedback, message_id) == {
        "message_id": message_id, "feedback": 1,
        "tool_calls": [{"id": call_id, "tool_name": "document_search", "feedback": -1}]}

    rate("message", -1)
    assert [r[5] for r in run(rows)] == [None, -1]
    assert run(redis_repo.get, user, thread)[1]["feedback"] == -1

    run(tee_repo.reset, user, thread)
    assert run(rows) == []
    assert run(fetch, "SELECT 1 FROM tool_calls WHERE id = '%s'" % UUID(call_id)) == []
    assert run(redis_repo.r.keys, "*") == []


def test_each_question_reaches_the_model_once(chat, redis_repo, ids):
    client = chat(redis_repo, *[[answer(f"reply {i}")] for i in range(12)])
    with client.websocket_connect(f"/ws/chat/{ids[0]}/{ids[1]}") as socket:
        socket.receive_json()
        for i in range(12):
            ask(socket, f"question <{i}>")
    [item] = client.model.inputs[-1]
    last_prompt = item["content"]
    assert last_prompt.count("question <11>") == 1
    assert last_prompt.endswith("user: question <11>")
    assert len(last_prompt.splitlines()) == 20


def test_storage_failure_is_reported_and_the_chat_continues(chat, redis_repo, ids, monkeypatch):
    client = chat(redis_repo, [answer("one")], [answer("two")])
    append = redis_repo.append

    async def fail_on_first_answer(user, thread, role, content, *args, **kwargs):
        if content == "one":
            raise StorageUnavailableError("internal detail")
        return await append(user, thread, role, content, *args, **kwargs)
    monkeypatch.setattr(redis_repo, "append", fail_on_first_answer)

    with client.websocket_connect(f"/ws/chat/{ids[0]}/{ids[1]}") as socket:
        socket.receive_json()
        failed = ask(socket, "first")
        assert kinds(failed) == ["token", "error", "EOS"]      # no ID: it cannot be rated
        assert "internal detail" not in str(failed)
        assert kinds(ask(socket, "second")) == ["token", "message_id", "EOS"]


def test_unsaved_tool_call_does_not_lose_the_answer(chat, redis_repo, ids, monkeypatch):
    client = chat(redis_repo, [tool_call("document_search", query="x")], [answer("The answer")])

    async def fail(*args, **kwargs):
        raise StorageUnavailableError("internal detail")
    monkeypatch.setattr(redis_repo, "record_tool_call", fail)

    with client.websocket_connect(f"/ws/chat/{ids[0]}/{ids[1]}") as socket, capture_logs() as logs:
        headers = {"X-Session-Token": socket.receive_json()["feedback_token"]}
        events = ask(socket, "question")

    assert kinds(events) == ["tool_running", "tool_complete", "token", "message_id", "EOS"]
    [entry] = [e for e in logs if e["event"] == "tool_call_not_saved"]
    message_id = find(events, "message_id")["message_id"]
    call_id = find(events, "tool_running")["tool_call_id"]
    assert (entry["log_level"], entry["message_id"], entry["tool_call_id"]) == (
        "error", message_id, call_id)
    rating = {"message_id": message_id, "feedback_value": 1}
    tool = {**rating, "tool_name": "document_search", "tool_call_id": call_id}
    assert client.post("/api/feedback/message", headers=headers, json=rating).status_code == 200
    assert client.post("/api/feedback/tool", headers=headers, json=tool).status_code == 404


@pytest.mark.parametrize("text", [
    "Γειά σου!  Two spaces,\n\n- a list\n- `code`\n\n```py\nif x:\n    y()\n```\n",
    "\n leading and trailing \n",
])
def test_answer_is_streamed_and_stored_unchanged(chat, redis_repo, ids, text):
    client = chat(redis_repo, [answer(text)])
    with client.websocket_connect(f"/ws/chat/{ids[0]}/{ids[1]}") as socket:
        socket.receive_json()
        events = ask(socket, "question")
    assert len(streamed(events)) > 2
    assert "".join(streamed(events)) == text
    assert client.portal.call(redis_repo.get, *ids)[1]["content"] == text


def test_text_before_a_tool_call_is_part_of_the_stored_answer(chat, redis_repo, ids):
    client = chat(redis_repo, [answer("Let me check."), tool_call("document_search", query="x")],
                  [answer("Found it.")])
    with client.websocket_connect(f"/ws/chat/{ids[0]}/{ids[1]}") as socket:
        socket.receive_json()
        events = ask(socket, "question")
    stored = client.portal.call(redis_repo.get, *ids)[1]["content"]
    assert stored == "".join(streamed(events)) == "Let me check.\n\nFound it."


def test_tool_events_describe_only_searches(chat, redis_repo, ids):
    client = chat(redis_repo, [
        tool_call("document_search", query=" annual\n report "),
        tool_call("document_search", query="key sk-abcdefghijklmnopqrstuvwx " + "long " * 50),
        tool_call("send_email", recipient="private@example.com", subject="Private", body="Private"),
    ], [answer("Done")])
    with client.websocket_connect(f"/ws/chat/{ids[0]}/{ids[1]}") as socket:
        socket.receive_json()
        events = ask(socket, "question")
    first, second, email = [e for e in events if e.get("type") == "tool_running"]
    assert first["query"] == "annual report"
    assert second["query"].startswith("key [REDACTED] long")
    assert len(second["query"]) <= 121 and second["query"].endswith("…")
    assert "query" not in email
    assert "rivate" not in str(events)


def test_failure_in_the_middle_of_an_answer(chat, redis_repo, ids):
    client = chat(redis_repo, [answer("The first half"), RuntimeError("internal detail")])
    with client.websocket_connect(f"/ws/chat/{ids[0]}/{ids[1]}") as socket:
        socket.receive_json()
        socket.send_text("question")
        events = [socket.receive_json()]
        while "error" not in events[-1] or "type" in events[-1]:
            events.append(socket.receive_json())
    assert "internal detail" not in str(events)
    assert [m["role"] for m in client.portal.call(redis_repo.get, *ids)] == ["user"]


@pytest.mark.asyncio
async def test_run_stops_when_the_browser_leaves(monkeypatch):
    class EndlessModel(FakeModel):
        async def stream_response(self, *args, **kwargs):
            async for event in super().stream_response(*args, **kwargs):
                yield event
                await asyncio.Event().wait()           # the rest never comes

    class ClosedSocket:
        async def send_json(self, event):
            raise WebSocketDisconnect

    model = EndlessModel([answer("one two three")])
    monkeypatch.setattr(websocket_chat, "assistant", agent_module.assistant.clone(model=model))
    before = asyncio.all_tasks()
    with pytest.raises(WebSocketDisconnect):
        await websocket_chat.ask_agent_with_notifications("question", ClosedSocket(), "id")
    await asyncio.sleep(0.05)
    assert asyncio.all_tasks() == before


def test_agent_failure_is_reported(chat, redis_repo, ids):
    client = chat(redis_repo, RuntimeError("internal detail"))
    with client.websocket_connect(f"/ws/chat/{ids[0]}/{ids[1]}") as socket:
        socket.receive_json()
        socket.send_text("question")
        events = [socket.receive_json(), socket.receive_json()]
    assert kinds(events) == ["tool_error", "error"]
    assert "internal detail" not in str(events)
    assert [m["role"] for m in client.portal.call(redis_repo.get, *ids)] == ["user"]


def test_application_registers_the_routes():
    paths = {route.path for route in app.routes}
    assert {"/ws/chat/{user_id}/{thread_id}", "/api/feedback/message", "/api/feedback/tool",
            "/api/feedback/debug/{message_id}"} <= paths
