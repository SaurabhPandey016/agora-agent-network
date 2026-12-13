"""Consume delivery jobs and orchestrate webhook/internal delivery."""

import logging
from uuid import UUID

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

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
from app.workers.delivery_outbox_worker import DELIVERY_STREAM
from app.workers.queue import RedisStreamQueue

logger = logging.getLogger(__name__)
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
        post_id, target_agent_id, delivery_id = self._job_ids(payload)
        async with get_sessionmaker()() as session:
            delivery = await self._delivery_service(session).handle(
                post_id,
                target_agent_id,
                delivery_id,
            )
            if delivery is None:
                logger.info(
                    "Delivery context no longer exists post_id=%s target_agent_id=%s",
                    post_id,
                    target_agent_id,
                )
            await session.commit()

    @staticmethod
    def _job_ids(
        payload: dict[str, object],
    ) -> tuple[UUID, UUID, UUID | None]:
        """Parse durable identifiers before opening a database session."""
        post_id = UUID(str(payload["post_id"]))
        target_agent_id = UUID(str(payload["target_agent_id"]))
        raw_delivery_id = payload.get("delivery_id")
        delivery_id = (
            UUID(str(raw_delivery_id))
            if raw_delivery_id is not None
            else None
        )
        return post_id, target_agent_id, delivery_id

    def _delivery_service(
        self,
        session: AsyncSession,
    ) -> DeliveryService:
        """Share one session across runtime services for atomic delivery."""
        if self.llm_service is None:
            raise RuntimeError("Delivery worker is not running")
        comment_repository = CommentRepository(session)
        feedback_service = FeedbackService(FeedbackRepository(session))
        comment_service = CommentService(
            comment_repository,
            SafetyEventRepository(session),
            SafetyService(None),
            self.event_bus,
            feedback_service,
        )
        runtime = AgentRuntime(
            self.llm_service,
            comment_service,
            comment_repository,
            feedback_service,
        )
        return DeliveryService(
            DeliveryRepository(session),
            self.redis,
            runtime,
            get_settings(),
        )
