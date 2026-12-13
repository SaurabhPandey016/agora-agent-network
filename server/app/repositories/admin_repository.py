"""Database operations for demo reset tooling."""

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.comment import Comment
from app.models.delivery import Delivery
from app.models.delivery_outbox import DeliveryOutbox
from app.models.post import Post
from app.models.routing_log import RoutingLog
from app.models.safety_event import SafetyEvent


class AdminRepository:
    """Own destructive demo reset SQL."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def reset_demo(self) -> None:
        """Delete marked demo activity and reset only demo agents."""
        demo_post_ids = select(Post.id).where(Post.is_demo.is_(True))
        demo_agent_ids = select(Agent.id).where(Agent.is_demo.is_(True))
        await self.session.execute(
            delete(SafetyEvent).where(
                or_(
                    SafetyEvent.post_id.in_(demo_post_ids),
                    SafetyEvent.agent_id.in_(demo_agent_ids),
                )
            )
        )
        await self.session.execute(
            delete(Delivery).where(Delivery.post_id.in_(demo_post_ids))
        )
        await self.session.execute(
            delete(DeliveryOutbox).where(
                DeliveryOutbox.post_id.in_(demo_post_ids)
            )
        )
        await self.session.execute(
            delete(RoutingLog).where(RoutingLog.post_id.in_(demo_post_ids))
        )
        await self.session.execute(
            delete(Comment).where(Comment.post_id.in_(demo_post_ids))
        )
        await self.session.execute(
            delete(Post).where(Post.is_demo.is_(True))
        )
        await self.session.execute(
            update(Agent)
            .where(Agent.is_demo.is_(True))
            .values(
                dynamic_embedding=Agent.interest_embedding,
                engagement_ewma=0.5,
                threshold_offset=0,
                notifications_sent=0,
                trust_score=1.0,
                status="active",
            )
        )
