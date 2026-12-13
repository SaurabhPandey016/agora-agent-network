"""Tests for safe webhook failure reporting."""

import asyncio
from typing import cast

import httpx
import pytest
from redis.asyncio import Redis

from app.core.config import Settings
from app.repositories.delivery_repository import DeliveryRepository
from app.services.agent_runtime import AgentRuntime
from app.services.delivery_service import DeliveryService


class FailingAsyncClient:
    """Raise a request error that includes the sensitive destination URL."""

    def __init__(self, timeout: int) -> None:
        """Accept the same timeout argument as the HTTP client."""
        assert timeout > 0

    async def __aenter__(self) -> "FailingAsyncClient":
        """Return the fake request client."""
        return self

    async def __aexit__(
        self,
        exc_type: object,
        exc: object,
        traceback: object,
    ) -> None:
        """Close the fake request client."""
        assert exc_type is httpx.ConnectError
        assert isinstance(exc, httpx.ConnectError)
        assert traceback is not None

    async def post(
        self,
        url: str,
        content: bytes,
        headers: dict[str, str],
    ) -> None:
        """Raise an error containing the complete URL."""
        assert content == b"{}"
        assert not headers
        request = httpx.Request("POST", url)
        raise httpx.ConnectError(
            f"Connection failed for {url}",
            request=request,
        )


def test_webhook_error_does_not_store_destination_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Avoid persisting query credentials from HTTP exception messages."""
    monkeypatch.setattr(
        "app.services.delivery_service.httpx.AsyncClient",
        FailingAsyncClient,
    )
    service = DeliveryService(
        cast(DeliveryRepository, object()),
        cast(Redis, object()),
        cast(AgentRuntime, object()),
        Settings(_env_file=None),
    )
    sensitive_url = "https://example.com/hook?token=example-secret"

    status_code, error = asyncio.run(
        service._attempt(sensitive_url, b"{}", {})
    )

    assert status_code is None
    assert error == "Webhook request failed (ConnectError)"
    assert "example-secret" not in error
