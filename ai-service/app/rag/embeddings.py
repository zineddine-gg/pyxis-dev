"""Embeddings through the local Ollama server."""

from app.core.config import EMBED_MODEL, OLLAMA_HOST

try:
    import ollama
    client = ollama.Client(host=OLLAMA_HOST)
except ImportError:
    ollama = None
    client = None



# nomic-embed-text is trained with task prefixes: without them recall drops.
_DOCUMENT = "search_document: "
_QUERY = "search_query: "

_BATCH = 16


def embed(text: str) -> list[float]:
    """Embed a search query."""
    prefix = _QUERY if EMBED_MODEL.startswith("nomic") else ""
    response = client.embed(model=EMBED_MODEL, input=prefix + text, keep_alive="30m")
    return response["embeddings"][0]


def embed_many(texts: list[str]) -> list[list[float]]:
    """Embed document chunks, in batches, in order."""
    prefix = _DOCUMENT if EMBED_MODEL.startswith("nomic") else ""
    vectors: list[list[float]] = []
    for start in range(0, len(texts), _BATCH):
        batch = [prefix + text for text in texts[start : start + _BATCH]]
        response = client.embed(model=EMBED_MODEL, input=batch, keep_alive="30m")
        vectors.extend(response["embeddings"])
    return vectors
