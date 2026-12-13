"""Consume published posts and run the routing pipeline."""

import asyncio
import logging
from uuid import UUID

from redis.asyncio import Redis

from app.core.events import EventBus
from app.db.session import get_sessionmaker
from app.models.post import RoutingState
from app.repositories.routing_repository import RoutingRepository
from app.services.llm_service import LLMService
from app.services.routing_service import RoutingResult, RoutingService
from app.workers.queue import RedisStreamQueue

logger = logging.getLogger(__name__)
POST_STREAM = "post.published"
DELIVERY_STREAM = "delivery.jobs"
ROUTING_GROUP = "routing-workers"
ROUTING_CONSUMER = "routing-worker"


class RoutingWorker:
    """Run routing for post.published Redis stream messages."""

    def __init__(
        self,
        redis_client: Redis,
        event_bus: EventBus,
    ) -> None:
        """Create queue and event dependencies."""
        self.queue = RedisStreamQueue(redis_client)
        self.event_bus = event_bus
        self.llm_service: LLMService | None = None

    async def run(self) -> None:
        """Consume post events until graceful shutdown."""
        self.llm_service = LLMService()
        logger.info("Routing worker started")
        try:
            await self.queue.consume_loop(
                POST_STREAM,
                ROUTING_GROUP,
                ROUTING_CONSUMER,
                self._handle,
            )
        except Exception:
            logger.exception("Routing worker failed")
            raise
        finally:
            logger.info("Routing worker stopped")
            if self.llm_service is not None:
                await self.llm_service.aclose()

    def stop(self) -> None:
        """Stop the Redis stream consume loop."""
        self.queue.stop()

    async def _handle(self, payload: dict[str, object]) -> None:
        """Route one post and publish delivery jobs."""
        post_id = UUID(str(payload["post_id"]))
        result = await self._route_post(post_id)
        if result is None:
            return
        await self._publish_routed(post_id, result)

    async def _route_post(self, post_id: UUID) -> RoutingResult | None:
        """Run routing in a transaction and return the result."""
        async with get_sessionmaker()() as session:
            repository = RoutingRepository(session)
            post = await repository.get_post(post_id)
            if post is None:
                logger.warning("Routing post not found post_id=%s", post_id)
                return
            await repository.set_routing_state(
                post,
                RoutingState.ROUTING,
            )
            try:
                if self.llm_service is None:
                    raise RuntimeError("Routing worker is not running")
                result = await RoutingService(
                    repository,
                    self.llm_service,
                ).route(post_id)
                await repository.save_routing_stats(
                    post,
                    result.routing_stats,
                )
                await repository.set_routing_state(
                    post,
                    RoutingState.ROUTED,
                )
                await self._publish_delivery_jobs(
                    post_id,
                    result.notified_agent_ids,
                )
                await session.commit()
            except Exception:
                await session.rollback()
                await self._mark_failed(post_id)
                raise
        return result

    async def _publish_routed(
        self,
        post_id: UUID,
        result: RoutingResult,
    ) -> None:
        """Publish the in-process routed event and log completion."""
        await self.event_bus.publish(
            "post.routed",
            {
                "post_id": str(post_id),
                "notified_agent_ids": [
                    str(agent_id)
                    for agent_id in result.notified_agent_ids
                ],
            },
        )
        logger.info(
            "Routing completed post_id=%s notified=%d",
            post_id,
            len(result.notified_agent_ids),
        )

    async def _publish_delivery_jobs(
        self,
        post_id: UUID,
        agent_ids: list[UUID],
    ) -> None:
        """Publish one delivery job per notified agent."""
        for agent_id in agent_ids:
            await self.queue.publish(
                DELIVERY_STREAM,
                {
                    "event": "delivery.job",
                    "post_id": str(post_id),
                    "target_agent_id": str(agent_id),
                },
            )

    async def _mark_failed(self, post_id: UUID) -> None:
        """Persist failed routing state after a transaction rollback."""
        async with get_sessionmaker()() as session:
            repository = RoutingRepository(session)
            post = await repository.get_post(post_id)
            if post is not None:
                await repository.set_routing_state(
                    post,
                    RoutingState.FAILED,
                )
                await session.commit()
