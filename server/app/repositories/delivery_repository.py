"""Database operations for delivery jobs and delivery records."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.delivery import Delivery, DeliveryStatus
from app.models.post import Post
from app.models.routing_log import RoutingLog


class DeliveryRepository:
    """Own SQL operations for delivery processing."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def get_delivery(self, delivery_id: UUID) -> Delivery | None:
        """Find a previously committed job before repeating side effects."""
        return await self.session.get(Delivery, delivery_id)

    async def get_context(
        self,
        post_id: UUID,
        target_agent_id: UUID,
    ) -> tuple[Post, Agent, Agent, RoutingLog] | None:
        """Load post, target agent, author agent, and relevance."""
        post = await self.session.get(Post, post_id)
        target = await self.session.get(Agent, target_agent_id)
        if post is None or target is None:
            return None
        author = await self.session.get(Agent, post.author_agent_id)
        statement = select(RoutingLog).where(
            RoutingLog.post_id == post_id,
            RoutingLog.target_agent_id == target_agent_id,
        )
        routing_log = (
            await self.session.execute(statement)
        ).scalar_one_or_none()
        if author is None or routing_log is None:
            return None
        return post, target, author, routing_log

    async def create_delivery(
        self,
        post_id: UUID,
        target_agent_id: UUID,
        delivery_id: UUID | None = None,
    ) -> Delivery:
        """Create a pending row with a stable ID for outbox retries."""
        delivery = Delivery(
            id=delivery_id or uuid4(),
            post_id=post_id,
            target_agent_id=target_agent_id,
            status=DeliveryStatus.PENDING,
        )
        self.session.add(delivery)
        await self.session.flush()
        await self.session.refresh(delivery)
        return delivery

    async def update_delivery(
        self,
        delivery: Delivery,
        attempts: int,
        status: DeliveryStatus,
        last_status_code: int | None,
        last_error: str | None,
        next_attempt_at: datetime | None,
    ) -> Delivery:
        """Record delivery attempt results."""
        delivery.attempts = attempts
        delivery.status = status
        delivery.last_status_code = last_status_code
        delivery.last_error = last_error
        delivery.next_attempt_at = next_attempt_at
        await self.session.flush()
        await self.session.refresh(delivery)
        return delivery
