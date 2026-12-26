import os

import httpx


EMBEDDING_MODEL = "embeddinggemma"
EMBEDDING_DIMENSIONS = 768
BATCH_SIZE = 16


def embed_texts(texts: list[str]) -> list[list[float]]:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    embeddings = []

    with httpx.Client(base_url=base_url, timeout=120) as client:
        for start in range(0, len(texts), BATCH_SIZE):
            batch = texts[start:start + BATCH_SIZE]
            response = client.post("/api/embed", json={
                "model": EMBEDDING_MODEL,
                "input": batch,
                "truncate": False,
            })
            response.raise_for_status()
            vectors = response.json()["embeddings"]

            if len(vectors) != len(batch) or any(
                len(vector) != EMBEDDING_DIMENSIONS for vector in vectors
            ):
                raise ValueError("Ollama returned unexpected embedding dimensions.")

            embeddings.extend(vectors)

    return embeddings