"""Tests for structured Gemini generation and retry behavior."""

import asyncio
from types import SimpleNamespace
from typing import cast

import pytest
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import ExternalServiceError
from app.services.llm_service import LLMService


class Answer(BaseModel):
    """Define a minimal structured response."""

    answer: str


class RetryModels:
    """Fail once with a retryable error then return valid JSON."""

    def __init__(self) -> None:
        """Initialize call tracking."""
        self.calls = 0

    async def generate_content(self, **_: object) -> object:
        """Return a response after one retryable failure."""
        self.calls += 1
        if self.calls == 1:
            raise errors.APIError(429, {"error": {"message": "limited"}})
        return SimpleNamespace(text='{"answer":"ok"}')


class InvalidModels:
    """Return JSON that violates the response schema."""

    async def generate_content(self, **_: object) -> object:
        """Return invalid structured JSON."""
        return SimpleNamespace(text='{"wrong":"shape"}')


class FakeClient:
    """Expose fake async models through the SDK-shaped interface."""

    def __init__(self, models: object) -> None:
        """Create fake async models."""
        self.aio = SimpleNamespace(models=models)


def test_gemini_client_uses_configured_request_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bound each provider request so routing workers can recover."""
    client_options: dict[str, object] = {}

    def create_client(**kwargs: object) -> FakeClient:
        client_options.update(kwargs)
        return FakeClient(RetryModels())

    monkeypatch.setattr(
        "app.services.llm_service.genai.Client",
        create_client,
    )
    LLMService(
        settings=Settings(
            gemini_llm_model="test-model",
            llm_request_timeout_ms=1234,
            _env_file=None,
        )
    )

    http_options = client_options["http_options"]
    assert isinstance(http_options, types.HttpOptions)
    assert http_options.timeout == 1234


def test_structured_generation_retries_rate_limit() -> None:
    """A 429 response is retried and then validated."""
    models = RetryModels()
    service = LLMService(
        settings=Settings(gemini_llm_model="test-model"),
        client=cast(genai.Client, FakeClient(models)),
        retry_wait_seconds=0.0,
    )
    result = asyncio.run(
        service.generate_structured(
            prompt='{"task":"answer"}',
            system_instruction="Return JSON.",
            response_model=Answer,
        )
    )
    assert result.answer == "ok"
    assert models.calls == 2


def test_structured_generation_validation_failure() -> None:
    """Invalid JSON raises ExternalServiceError."""
    service = LLMService(
        settings=Settings(gemini_llm_model="test-model"),
        client=cast(genai.Client, FakeClient(InvalidModels())),
        retry_wait_seconds=0.0,
    )
    with pytest.raises(ExternalServiceError):
        asyncio.run(
            service.generate_structured(
                prompt='{"task":"answer"}',
                system_instruction="Return JSON.",
                response_model=Answer,
            )
        )
