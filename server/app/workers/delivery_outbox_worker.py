"""Publish committed delivery intentions to Redis Streams."""

import asyncio
import logging

from redis.asyncio import Redis

from app.core.config import get_settings
from app.db.session import get_sessionmaker
from app.repositories.delivery_outbox_repository import (
    DeliveryOutboxRepository,
)
from app.workers.queue import RedisStreamQueue

logger = logging.getLogger(__name__)
DELIVERY_STREAM = "delivery.jobs"


class DeliveryOutboxWorker:
    """Bridge committed routing decisions to the delivery stream."""

    def __init__(self, redis_client: Redis) -> None:
        """Keep routing commits separate from Redis publication."""
        self.queue = RedisStreamQueue(redis_client)
        self.settings = get_settings()
        self._stop_event = asyncio.Event()

    async def run(self) -> None:
        """Retry pending outbox work until graceful shutdown."""
        logger.info("Delivery outbox worker started")
        try:
            while not self._stop_event.is_set():
                try:
                    published = await self._publish_pending()
                except Exception:
                    logger.exception("Delivery outbox dispatch failed")
                    await self._wait(
                        self.settings.worker_error_retry_seconds
                    )
                    continue
                if published == 0:
                    await self._wait(
                        self.settings.delivery_outbox_poll_seconds
                    )
        finally:
            logger.info("Delivery outbox worker stopped")

    def stop(self) -> None:
        """Wake the polling loop during application shutdown."""
        self._stop_event.set()

    async def _publish_pending(self) -> int:
        """Publish jobs while their outbox rows remain transaction-locked."""
        async with get_sessionmaker()() as session:
            repository = DeliveryOutboxRepository(session)
            entries = await repository.get_pending(
                self.settings.delivery_outbox_batch_size
            )
            for entry in entries:
                await self.queue.publish(
                    DELIVERY_STREAM,
                    {
                        "event": "delivery.job",
                        "post_id": str(entry.post_id),
                        "target_agent_id": str(entry.target_agent_id),
                        "delivery_id": str(entry.id),
                    },
                )
                repository.mark_published(entry)
            await session.commit()
        return len(entries)

    async def _wait(self, seconds: int) -> None:
        """Sleep until the next poll or an early shutdown request."""
        try:
            await asyncio.wait_for(
                self._stop_event.wait(),
                timeout=seconds,
            )
        except TimeoutError:
            pass
