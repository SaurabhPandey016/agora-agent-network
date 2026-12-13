"""Redis fixed-window rate limiting for post creation."""

from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.errors import ExternalServiceError, RateLimitError
from app.middleware.auth import get_current_agent
from app.models.agent import Agent


async def post_rate_limit(
    request: Request,
    agent: Agent = Depends(get_current_agent),
) -> None:
    """Apply a fixed-window Redis counter per authenticated agent."""
    await enforce_post_rate_limit(request, agent)


async def enforce_post_rate_limit(
    request: Request,
    agent: Agent,
) -> None:
    """Apply the post fixed-window counter to a selected agent."""
    settings = get_settings()
    redis_client: Redis = request.app.state.redis
    key = f"agora:rate:post:{agent.id}"
    try:
        count = await redis_client.incr(key)
        if count == 1:
            await redis_client.expire(
                key,
                settings.post_rate_limit_window_seconds,
            )
        if count > settings.post_rate_limit_per_min:
            ttl = await redis_client.ttl(key)
            raise RateLimitError(
                "Post rate limit exceeded",
                retry_after=max(ttl, 1),
            )
    except RedisError as exc:
        raise ExternalServiceError(
            "Rate limit service unavailable"
        ) from exc
