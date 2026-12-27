"""The request to OpenAI, with only the network replaced."""
import json

import httpx
import pytest
from openai import AuthenticationError, OpenAI

from vector_backend.rag import embeddings


def answer_with(monkeypatch, status: int, body: dict) -> list[httpx.Request]:
    """Helper: make OpenAI answer with this response. Returns the list of requests it gets."""
    requests = []

    def respond(request):
        """Record the request and return the prepared response."""
        requests.append(request)
        return httpx.Response(status, json=body)
    monkeypatch.setattr(embeddings, "client", OpenAI(
        api_key="test-key", base_url="https://openai.test/v1", max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(respond))))
    return requests


def test_embedding_request(monkeypatch):
    requests = answer_with(monkeypatch, 200, {
        "object": "list", "model": "text-embedding-ada-002",
        "usage": {"prompt_tokens": 1, "total_tokens": 1},
        "data": [{"object": "embedding", "index": 0, "embedding": [0.25, -0.5]}]})

    assert embeddings.get_embedding("Γειά") == [0.25, -0.5]
    [request] = requests
    assert request.url == "https://openai.test/v1/embeddings"
    body = json.loads(request.content)
    assert (body["model"], body["input"]) == ("text-embedding-ada-002", "Γειά")


def test_errors_reach_the_caller(monkeypatch):
    answer_with(monkeypatch, 401, {"error": {"message": "bad key"}})
    with pytest.raises(AuthenticationError):
        embeddings.get_embedding("text")
