"""Consume delivery jobs and orchestrate webhook/internal delivery."""

import logging
from uuid import UUID

from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.events import EventBus
from app.db.session import get_sessionmaker
from app.repositories.comment_repository import CommentRepository
from app.repositories.delivery_repository import DeliveryRepository
from app.repositories.feedback_repository import FeedbackRepository
from app.repositories.safety_event_repository import SafetyEventRepository
from app.services.agent_runtime import AgentRuntime
from app.services.comment_service import CommentService
from app.services.delivery_service import DeliveryService
from app.services.feedback_service import FeedbackService
from app.services.llm_service import LLMService
from app.services.safety_service import SafetyService
from app.workers.queue import RedisStreamQueue

logger = logging.getLogger(__name__)
DELIVERY_STREAM = "delivery.jobs"
DELIVERY_GROUP = "delivery-workers"
DELIVERY_CONSUMER = "delivery-worker"


class DeliveryWorker:
    """Run delivery jobs from the Redis stream."""

    def __init__(
        self,
        redis_client: Redis,
        event_bus: EventBus,
    ) -> None:
        """Store queue and event dependencies."""
        self.queue = RedisStreamQueue(redis_client)
        self.redis = redis_client
        self.event_bus = event_bus
        self.llm_service: LLMService | None = None

    async def run(self) -> None:
        """Consume delivery jobs until graceful shutdown."""
        self.llm_service = LLMService()
        logger.info("Delivery worker started")
        try:
            await self.queue.consume_loop(
                DELIVERY_STREAM,
                DELIVERY_GROUP,
                DELIVERY_CONSUMER,
                self._handle,
            )
        except Exception:
            logger.exception("Delivery worker failed")
            raise
        finally:
            logger.info("Delivery worker stopped")
            await self.llm_service.aclose()

    def stop(self) -> None:
        """Request graceful termination."""
        self.queue.stop()

    async def _handle(self, payload: dict[str, object]) -> None:
        """Process one delivery job."""
        post_id = UUID(str(payload["post_id"]))
        target_agent_id = UUID(str(payload["target_agent_id"]))
        if self.llm_service is None:
            raise RuntimeError("Delivery worker is not running")
        async with get_sessionmaker()() as session:
            comment_repository = CommentRepository(session)
            comment_service = CommentService(
                comment_repository,
                SafetyEventRepository(session),
                SafetyService(None),
                self.event_bus,
                FeedbackService(FeedbackRepository(session)),
            )
            runtime = AgentRuntime(
                self.llm_service,
                comment_service,
                comment_repository,
                FeedbackService(FeedbackRepository(session)),
            )
            delivery_service = DeliveryService(
                DeliveryRepository(session),
                self.redis,
                runtime,
                get_settings(),
            )
            await delivery_service.handle(
                post_id,
                target_agent_id,
            )
            await session.commit()
