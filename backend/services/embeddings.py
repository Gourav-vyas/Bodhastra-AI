"""Batch embeddings for future document chunks and retrieval queries."""
import math
from typing import Protocol

from .ollama_service import OllamaError, OllamaService, translate_errors
from .routing import EMBEDDER


class Embedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class OllamaEmbedder:
    def __init__(self, service: OllamaService):
        self.service = service

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not isinstance(texts, list) or not texts or any(
            not isinstance(text, str) or not text.strip() for text in texts
        ):
            raise ValueError("Provide a nonempty list of nonblank strings.")
        service = self.service
        async with service.inference:
            if EMBEDDER.name not in await service.models():
                raise OllamaError("nomic-embed-text is unavailable. Check installed models.", 503)
            async with translate_errors(service.config.request_timeout):
                response = await service.client.post("/api/embed", json={
                    "model": EMBEDDER.name, "input": texts, "truncate": False,
                    "keep_alive": service.config.keep_alive,
                    "options": {"num_ctx": service.config.num_ctx},
                })
                if response.status_code == 404:
                    raise OllamaError("nomic-embed-text is unavailable.", 503)
                if response.is_error:
                    raise OllamaError("Embedding failed. Check input length and available memory.")
                data = response.json()
                vectors = data.get("embeddings")
                if (data.get("model") != EMBEDDER.name or not isinstance(vectors, list)
                        or len(vectors) != len(texts)):
                    raise OllamaError("Unexpected embedding model or batch size.")
                for row in vectors:
                    if (not isinstance(row, list) or not row or len(row) != len(vectors[0])
                            or any(type(x) not in (int, float) or not math.isfinite(x) for x in row)):
                        raise OllamaError("Invalid embedding vector.")
                service.last_model = EMBEDDER.name
                return vectors
