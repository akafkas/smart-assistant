"""Document search from the stored vectors to the text the model receives."""
import pytest
from agents import Runner, set_tracing_disabled
from fastapi.testclient import TestClient

from tests.fake_model import FakeModel, answer, tool_call
from vector_backend.agent import agent as agent_module
from vector_backend.main import app
from vector_backend.rag.search_service import search_documents
from vector_backend.routes import query
from vector_backend.utils.chunk_utils import split_text_to_chunks
from vector_backend.utils.lancedb_client import get_table

set_tracing_disabled(True)


def embed(text: str) -> list[float]:
    """A stand-in for OpenAI: one dimension per topic."""
    topics = ["cats", "dogs", "ships"]
    return [float(topic in text) for topic in topics] + [0.0] * (1536 - len(topics))


@pytest.fixture(autouse=True)
def documents(tmp_path, monkeypatch):
    """Use an empty LanceDB and fake embeddings. Call it to add documents."""
    monkeypatch.chdir(tmp_path)                       # search reads ./data/lancedb
    monkeypatch.setattr(agent_module, "get_embedding", embed)
    monkeypatch.setattr(query, "get_embedding", embed)
    table = get_table()

    def add(*texts):
        """Store each text as an embedded chunk."""
        for text in texts:
            [chunk] = split_text_to_chunks(text, "doc", "text")
            table.add([{**chunk.model_dump(), "vector": embed(text), "embedded": True}])
    return add


def test_nearest_documents_come_first(documents):
    documents("about ships", "about cats and dogs", "about cats")
    found = search_documents(embed("cats"), top_k=2)
    assert [c.text for c in found] == ["about cats", "about cats and dogs"]


def test_chunks_waiting_for_their_embedding_are_not_found(documents):
    documents("about ships")
    [chunk] = split_text_to_chunks("not embedded yet", "doc", "text")
    get_table().add([{**chunk.model_dump(), "vector": [0.0] * 1536}])
    assert [c.text for c in search_documents(embed("cats"))] == ["about ships"]


def test_query_route(documents):
    documents("about ships", "about cats")
    response = TestClient(app).post("/query", json={"question": "what about ships?", "top_k": 1})
    assert response.status_code == 200
    [match] = response.json()["matches"]
    assert (match["text"], match["doc_id"], match["embedded"]) == ("about ships", "doc", True)


def test_query_route_hides_openai_errors(monkeypatch):
    def fail(text):
        raise RuntimeError("Incorrect API key provided: sk-secret")
    monkeypatch.setattr(query, "get_embedding", fail)
    response = TestClient(app).post("/query", json={"question": "cats"})
    assert response.status_code == 503
    assert response.json() == {"detail": "Search is unavailable"}


async def tool_output(question: str) -> str:
    """What the model is given after it calls document_search."""
    model = FakeModel([tool_call("document_search", query=question)], [answer("done")])
    await Runner.run(agent_module.assistant.clone(model=model), "question")
    return next(item["output"] for item in model.inputs[1]
                if item.get("type") == "function_call_output")


@pytest.mark.asyncio
async def test_agent_receives_the_documents_text(documents):
    assert await tool_output("cats") == "No relevant information found."
    documents("about ships", "about cats")
    assert await tool_output("cats") == "about cats\n\nabout ships"
