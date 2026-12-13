"""Tests for fixed-window post rate limiting."""

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.core.errors import RateLimitError
from app.middleware.rate_limit import enforce_post_rate_limit


class FakeRedis:
    """Return a count over the configured limit."""

    async def incr(self, key: str) -> int:
        """Return a value above the limit."""
        return 11

    async def expire(self, key: str, seconds: int) -> bool:
        """Accept expiration configuration."""
        return True

    async def ttl(self, key: str) -> int:
        """Return a retry interval."""
        return 60


def test_rate_limiter_returns_retry_after() -> None:
    """An over-limit request raises a retryable rate-limit error."""
    redis_client = FakeRedis()
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(redis=redis_client)
        )
    )
    agent = SimpleNamespace(id=uuid4())

    with pytest.raises(RateLimitError) as exc_info:
        asyncio.run(
            enforce_post_rate_limit(request, agent)
        )

    assert exc_info.value.retry_after == 60
