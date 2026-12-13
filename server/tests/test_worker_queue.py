"""Tests for resilient Redis stream worker loops."""

import asyncio

from app.workers.queue import RedisStreamQueue


class FailingRedis:
    """Raise once from XREADGROUP and stop the queue loop."""

    def __init__(self, queue: RedisStreamQueue) -> None:
        """Store the queue to stop after the read failure."""
        self.queue = queue
        self.group_start_id: str | None = None

    async def xgroup_create(
        self,
        stream: str,
        group: str,
        id: str,
        mkstream: bool,
    ) -> bool:
        """Accept consumer-group creation."""
        self.group_start_id = id
        return True

    async def xreadgroup(
        self,
        group: str,
        consumer: str,
        streams: dict[str, str],
        count: int,
        block: int | None = None,
    ) -> list[object]:
        """Raise once and request loop termination."""
        self.queue.stop()
        raise RuntimeError("Redis read failed")


class PendingRedis:
    """Return one message assigned to this consumer before new work."""

    def __init__(self, queue: RedisStreamQueue) -> None:
        """Track the pending read, acknowledgment, and shutdown."""
        self.queue = queue
        self.read_ids: list[str] = []
        self.acknowledged: list[str] = []
        self.sent_pending = False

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
        block: int | None = None,
    ) -> list[object]:
        """Deliver pending work once, then stop after the new-work read."""
        stream_id = streams["test.stream"]
        self.read_ids.append(stream_id)
        if stream_id == "0" and not self.sent_pending:
            self.sent_pending = True
            return [
                (
                    "test.stream",
                    [("1-0", {"payload": '{"post_id":"existing"}'})],
                )
            ]
        if stream_id == ">":
            self.queue.stop()
            return []
        if stream_id == "0":
            return [("test.stream", [])]
        return []

    async def xack(
        self,
        stream: str,
        group: str,
        message_id: str,
    ) -> int:
        """Record acknowledgment of the recovered message."""
        self.acknowledged.append(message_id)
        return 1


def test_consume_loop_logs_and_continues_after_read_error() -> None:
    """A Redis read error does not escape the worker loop."""
    queue = RedisStreamQueue(
        FailingRedis(None),  # type: ignore[arg-type]
    )
    redis = FailingRedis(queue)
    queue.redis = redis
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
    assert redis.group_start_id == "0-0"


def test_consume_loop_recovers_pending_messages_before_new_work() -> None:
    """Resume a consumer's pending work before reading new stream entries."""
    queue = RedisStreamQueue(PendingRedis(None))  # type: ignore[arg-type]
    redis = PendingRedis(queue)
    queue.redis = redis
    processed: list[dict[str, object]] = []

    async def handler(payload: dict[str, object]) -> None:
        """Record the resumed payload."""
        processed.append(payload)

    asyncio.run(
        queue.consume_loop(
            "test.stream",
            "test-group",
            "test-consumer",
            handler,
        )
    )

    assert processed == [{"post_id": "existing"}]
    assert redis.read_ids == ["0", "0", ">"]
    assert redis.acknowledged == ["1-0"]
