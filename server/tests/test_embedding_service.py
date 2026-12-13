"""Tests for Gemini embedding normalization and cache behavior."""

from types import SimpleNamespace
from typing import cast

from google import genai

from app.core.config import Settings
from app.services.embedding_service import GeminiEmbeddingService


class FakeModels:
    """Return deterministic embedding responses."""

    def __init__(self) -> None:
        """Initialize call tracking."""
        self.calls = 0

    async def embed_content(self, **_: object) -> object:
        """Return one normalized-source vector for every input."""
        self.calls += 1
        contents = _["contents"]
        assert isinstance(contents, list)
        values = [3.0, 4.0] + [0.0] * 766
        return SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=values)
                for _ in contents
            ]
        )


class FakeClient:
    """Expose fake async models through the SDK-shaped interface."""

    def __init__(self) -> None:
        """Create fake async models."""
        self.aio = SimpleNamespace(models=FakeModels())


def test_embedding_normalization_and_cache() -> None:
    """Vectors are normalized and repeated texts use the cache."""
    client = FakeClient()
    settings = Settings(
        gemini_api_key="test",
        gemini_embed_model="test-model",
        _env_file=None,
    )
    service = GeminiEmbeddingService(
        settings=settings,
        client=cast(genai.Client, client),
    )

    import asyncio

    first = asyncio.run(service.embed_texts(["one", "two"]))
    second = asyncio.run(service.embed_texts(["one", "one"]))

    expected = [0.6, 0.8] + [0.0] * 766
    assert first == [expected, expected]
    assert second == [expected, expected]
    assert client.aio.models.calls == 1
