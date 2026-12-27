import os

from dotenv import load_dotenv
from openai import OpenAI

from vector_backend.libs.db.models import EMBEDDING_MODEL

load_dotenv()  # By default, loads from ".env" in current working dir

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def get_embedding(text: str) -> list[float]:
    """Return the vector of a text from the embedding model. API errors are raised."""
    response = client.embeddings.create(model=EMBEDDING_MODEL, input=text)
    return response.data[0].embedding
