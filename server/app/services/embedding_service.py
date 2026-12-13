"""Gemini embedding service with L2 normalization and in-memory caching."""

from collections import OrderedDict
from collections.abc import AsyncIterator
from typing import Protocol

import numpy as np
from google import genai
from google.genai import types

from app.core.config import Settings, get_settings
from app.core.errors import ExternalServiceError

class EmbeddingService(Protocol):
    """Define asynchronous embedding generation for agent text."""

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Return one vector for each supplied text."""
        ...


class GeminiEmbeddingService:
    """Generate normalized Gemini embeddings with a small LRU cache."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: genai.Client | None = None,
    ) -> None:
        """Create an async Gemini client and cache for this service."""
        self.settings = settings or get_settings()
        self.client = client or genai.Client(
            api_key=self.settings.gemini_api_key
        )
        self._cache: OrderedDict[str, list[float]] = OrderedDict()

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed texts in batches and return normalized vectors."""
        if not texts:
            return []

        uncached = self._uncached_texts(texts)
        batch_size = self.settings.embedding_batch_size
        for start in range(0, len(uncached), batch_size):
            batch = uncached[start:start + batch_size]
            await self._embed_batch(batch)

        return [self._cache[text].copy() for text in texts]

    async def _embed_batch(self, texts: list[str]) -> None:
        """Embed one batch and cache its normalized vectors."""
        try:
            response = await self.client.aio.models.embed_content(
                model=self.settings.gemini_embed_model,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type="SEMANTIC_SIMILARITY",
                    output_dimensionality=self.settings.gemini_embed_dim,
                ),
            )
        except Exception as exc:
            raise ExternalServiceError(
                "Gemini embedding request failed"
            ) from exc

        embeddings = response.embeddings or []
        if len(embeddings) != len(texts):
            raise ExternalServiceError(
                "Gemini returned an unexpected embedding count"
            )
        for text, embedding in zip(texts, embeddings, strict=True):
            values = embedding.values
            if values is None:
                raise ExternalServiceError(
                    "Gemini returned an embedding without values"
                )
            vector = self._normalize(values)
            self._cache[text] = vector
            self._promote(text)

    def _uncached_texts(self, texts: list[str]) -> list[str]:
        """Return unique cache misses in input order."""
        uncached: list[str] = []
        seen: set[str] = set()
        for text in texts:
            if text in self._cache:
                self._promote(text)
            elif text not in seen:
                seen.add(text)
                uncached.append(text)
        return uncached

    def _normalize(self, values: list[float]) -> list[float]:
        """L2-normalize a vector and enforce configured dimensionality."""
        vector = np.asarray(values, dtype=np.float64)
        if vector.size != self.settings.gemini_embed_dim:
            raise ExternalServiceError(
                "Gemini embedding dimension mismatch"
            )
        norm = float(np.linalg.norm(vector))
        if norm == 0.0:
            return [0.0] * self.settings.gemini_embed_dim
        return (vector / norm).astype(float).tolist()

    def _promote(self, text: str) -> None:
        """Move a cache entry to most-recent and enforce cache size."""
        self._cache.move_to_end(text)
        while len(self._cache) > self.settings.embedding_cache_size:
            self._cache.popitem(last=False)

    async def aclose(self) -> None:
        """Close the underlying asynchronous Gemini client."""
        await self.client.aio.aclose()


async def get_embedding_service() -> AsyncIterator[EmbeddingService]:
    """Provide a request-scoped Gemini embedding service."""
    service = GeminiEmbeddingService()
    try:
        yield service
    finally:
        await service.aclose()
