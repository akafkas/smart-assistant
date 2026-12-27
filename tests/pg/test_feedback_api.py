from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vector_backend.config import settings
from vector_backend.routes import feedback
from vector_backend.storage import get_history_repo
from vector_backend.storage.history_repository import StorageUnavailableError
from vector_backend.utils.session_token import create_session_token


@pytest.fixture(params=["redis_repo", "pg_repo"])
def repo(request):
    """Each repository in turn: Redis, then PostgreSQL."""
    return request.getfixturevalue(request.param)


@pytest.fixture
def api(repo, ids):
    """Client for a session that has one answer, which used two tools."""
    app = FastAPI()
    app.include_router(feedback.router)
    app.dependency_overrides[get_history_repo] = lambda: repo
    with TestClient(app, headers={"X-Session-Token": create_session_token(*ids)}) as client:
        run = client.portal.call
        client.question_id = run(repo.append, *ids, "user", "question")
        client.message_id = run(repo.append, *ids, "assistant", "answer")
        client.call_id = run(repo.record_tool_call, client.message_id, "document_search", {})
        client.stored = lambda: run(repo.get_feedback, client.message_id)
        yield client


def rate_message(api, value=1, message_id=None, **kwargs):
    """Helper: rate the answer of the session, or the given message."""
    return api.post("/api/feedback/message", json={
        "message_id": message_id or api.message_id, "feedback_value": value}, **kwargs)


def rate_tool(api, value=1, tool_name="document_search", **body):
    """Helper: rate a tool call of the session's answer. Extra fields go into the request."""
    return api.post("/api/feedback/tool", json={
        "message_id": api.message_id, "tool_name": tool_name, "feedback_value": value, **body})


def test_message_feedback_can_be_set_changed_and_repeated(api):
    for value in (1, -1, -1):
        response = rate_message(api, value)
        assert response.status_code == 200
        assert response.json() == {"status": "success", "message": "Feedback recorded for message"}
        assert api.stored()["feedback"] == value
    assert api.stored()["tool_calls"][0]["feedback"] is None


def test_tool_feedback_is_independent(api):
    rate_message(api, -1)
    for value in (1, -1):
        response = rate_tool(api, value, target_type="tool")
        assert response.json() == {"status": "success", "message": "Tool feedback recorded"}
        assert api.stored()["tool_calls"][0]["feedback"] == value
    assert api.stored()["feedback"] == -1


def test_invalid_requests(api):
    for value in (0, 2, "1", None):
        assert rate_message(api, value).status_code == 422
        assert rate_tool(api, value).status_code == 422
    assert rate_message(api, message_id="not-a-uuid").status_code == 422
    assert rate_tool(api, tool_name="").status_code == 422
    assert api.stored()["feedback"] is None


def test_missing_targets(api, repo, ids):
    assert rate_message(api, message_id=str(uuid4())).status_code == 404
    assert rate_message(api, message_id=api.question_id).status_code == 404
    assert rate_tool(api, tool_name="send_email").status_code == 404
    assert rate_tool(api, tool_call_id=str(uuid4())).status_code == 404

    other_answer = api.portal.call(repo.append, *ids, "assistant", "another answer")
    assert rate_tool(api, message_id=other_answer, tool_call_id=api.call_id).status_code == 404
    assert api.stored()["feedback"] is None


def test_repeated_tool_is_ambiguous_without_call_id(api, repo):
    api.portal.call(repo.record_tool_call, api.message_id, "document_search", {})
    assert rate_tool(api).status_code == 409
    assert rate_tool(api, tool_call_id=api.call_id).status_code == 200
    rated = {c["id"]: c["feedback"] for c in api.stored()["tool_calls"]}
    assert rated.pop(api.call_id) == 1
    assert list(rated.values()) == [None]


def test_only_the_conversations_session_may_rate(api, ids):
    user, thread = ids
    for session in ((user, str(uuid4())), ("someone-else", thread)):
        headers = {"X-Session-Token": create_session_token(*session)}
        assert rate_message(api, headers=headers).status_code == 404
    valid = create_session_token(*ids)
    for token in ("", "garbage", "a.b", valid[:-1] + ("0" if valid[-1] != "0" else "1"), "é"):
        headers = {"X-Session-Token": token.encode()}
        assert rate_message(api, headers=headers).status_code == 401
    assert api.stored()["feedback"] is None


def test_storage_failure(api, repo, monkeypatch):
    async def fail(*args, **kwargs):
        raise StorageUnavailableError("SELECT secret") from OSError("detail")
    monkeypatch.setattr(repo, "record_feedback", fail)
    response = rate_message(api)
    assert response.status_code == 503
    assert response.json() == {"detail": "Feedback storage is unavailable"}


def test_debug_endpoint_exists_only_in_development(api, monkeypatch):
    url = f"/api/feedback/debug/{api.message_id}"
    rate_message(api)
    monkeypatch.setattr(settings, "environment", "development")
    assert api.get(url).json() == {
        "message_id": api.message_id, "feedback": 1,
        "tool_calls": [{"id": api.call_id, "tool_name": "document_search", "feedback": None}]}
    assert api.get(f"/api/feedback/debug/{uuid4()}").status_code == 404
    monkeypatch.setattr(settings, "environment", "production")
    assert api.get(url).status_code == 404
