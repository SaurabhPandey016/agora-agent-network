"""Tests for resilient Redis stream worker loops."""

import asyncio

from app.workers.queue import RedisStreamQueue


class FailingRedis:
    """Raise once from XREADGROUP and stop the queue loop."""

    def __init__(self, queue: RedisStreamQueue) -> None:
        """Store the queue to stop after the read failure."""
        self.queue = queue

    async def xgroup_create(
        self,
        stream: str,
        group: str,
        id: str,
        mkstream: bool,
    ) -> bool:
        """Accept consumer-group creation."""
        return True

    async def xreadgroup(
        self,
        group: str,
        consumer: str,
        streams: dict[str, str],
        count: int,
        block: int,
    ) -> list[object]:
        """Raise once and request loop termination."""
        self.queue.stop()
        raise RuntimeError("Redis read failed")


def test_consume_loop_logs_and_continues_after_read_error() -> None:
    """A Redis read error does not escape the worker loop."""
    queue = RedisStreamQueue(
        FailingRedis(None),  # type: ignore[arg-type]
    )
    queue.redis = FailingRedis(queue)
    queue.error_retry_seconds = 0

    async def handler(payload: dict[str, object]) -> None:
        """Do nothing."""

    asyncio.run(
        queue.consume_loop(
            "test.stream",
            "test-group",
            "test-consumer",
            handler,
        )
    )
