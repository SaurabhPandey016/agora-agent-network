"""Redis Streams queue with retries and dead-letter delivery."""

import json
import logging
import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import ResponseError, TimeoutError

from app.core.config import get_settings

PayloadHandler = Callable[[dict[str, object]], Awaitable[None]]
logger = logging.getLogger(__name__)


class RedisStreamQueue:
    """Publish and consume JSON payloads through Redis Streams."""

    def __init__(
        self,
        redis_client: Redis,
        block_ms: int | None = None,
        max_attempts: int | None = None,
    ) -> None:
        """Store Redis client and retry behavior."""
        self.redis = redis_client
        settings = get_settings()
        self.block_ms = block_ms or settings.queue_block_ms
        self.max_attempts = (
            max_attempts or settings.queue_max_attempts
        )
        self.error_retry_seconds = (
            settings.worker_error_retry_seconds
        )
        self._stop_event = asyncio.Event()

    async def publish(
        self,
        stream: str,
        payload: dict[str, object],
    ) -> str:
        """Append a JSON payload and return its stream ID."""
        message = {"payload": json.dumps(payload)}
        return await self.redis.xadd(stream, message)

    async def ensure_group(self, stream: str, group: str) -> None:
        """Create a consumer group if it does not already exist."""
        try:
            await self.redis.xgroup_create(
                stream,
                group,
                id="0-0",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def consume_loop(
        self,
        stream: str,
        group: str,
        consumer: str,
        handler: PayloadHandler,
    ) -> None:
        """Consume messages, retry failures, and dead-letter exhausted ones."""
        while not self._stop_event.is_set():
            try:
                await self.ensure_group(stream, group)
                entries = await self._read_pending(
                    stream,
                    group,
                    consumer,
                )
                if not entries:
                    entries = await self._read_new(
                        stream,
                        group,
                        consumer,
                    )
            except TimeoutError:
                continue
            except Exception:
                logger.exception(
                    "Redis stream read failed",
                    extra={"stream": stream, "group": group},
                )
                await asyncio.sleep(self.error_retry_seconds)
                continue
            for _, messages in entries:
                for message_id, raw in messages:
                    try:
                        await self._handle_message(
                            stream,
                            group,
                            message_id,
                            raw,
                            handler,
                        )
                    except Exception:
                        logger.exception(
                            "Redis stream message processing failed",
                            extra={
                                "stream": stream,
                                "message_id": message_id,
                            },
                        )
                        await asyncio.sleep(self.error_retry_seconds)

    def stop(self) -> None:
        """Request graceful termination after the current block."""
        self._stop_event.set()

    async def _read_pending(
        self,
        stream: str,
        group: str,
        consumer: str,
    ) -> list[tuple[str, list[tuple[str, dict[str, Any]]]]]:
        """Resume this consumer's unacknowledged messages after restart."""
        entries = await self.redis.xreadgroup(
            group,
            consumer,
            streams={stream: "0"},
            count=1,
        )
        return [
            (stream_name, messages)
            for stream_name, messages in entries
            if messages
        ]

    async def _read_new(
        self,
        stream: str,
        group: str,
        consumer: str,
    ) -> list[tuple[str, list[tuple[str, dict[str, Any]]]]]:
        """Block for new messages only after pending work is drained."""
        return await self.redis.xreadgroup(
            group,
            consumer,
            streams={stream: ">"},
            count=1,
            block=self.block_ms,
        )

    async def _handle_message(
        self,
        stream: str,
        group: str,
        message_id: str,
        raw: dict[str, Any],
        handler: PayloadHandler,
    ) -> None:
        """Run a handler and route failures through retry/dead-letter."""
        try:
            payload = json.loads(raw["payload"])
            if not isinstance(payload, dict):
                raise ValueError("Stream payload must be a JSON object")
        except (KeyError, TypeError, json.JSONDecodeError, ValueError):
            logger.exception(
                "Invalid Redis stream payload",
                extra={"stream": stream, "message_id": message_id},
            )
            await self._dead_letter(
                stream,
                {"invalid_payload": True},
                1,
            )
            await self.redis.xack(stream, group, message_id)
            return
        attempt = int(payload.get("retry_count", 0)) + 1
        try:
            await handler(payload)
        except Exception:
            logger.exception(
                "Redis stream handler failed",
                extra={"stream": stream, "message_id": message_id},
            )
            if attempt >= self.max_attempts:
                await self._dead_letter(stream, payload, attempt)
            else:
                payload["retry_count"] = attempt
                await self.publish(stream, payload)
        else:
            await self.redis.xack(stream, group, message_id)
            return
        await self.redis.xack(stream, group, message_id)

    async def _dead_letter(
        self,
        stream: str,
        payload: dict[str, object],
        attempt: int,
    ) -> None:
        """Append an exhausted payload to the dead-letter stream."""
        payload["retry_count"] = attempt
        payload["dead_letter"] = True
        await self.publish(f"{stream}:dead-letter", payload)


def get_redis_stream_queue(request: Request) -> RedisStreamQueue:
    """Create a queue wrapper around the application Redis client."""
    redis_client: Redis = request.app.state.redis
    return RedisStreamQueue(redis_client)
