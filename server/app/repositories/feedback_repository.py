"""Database operations for feedback-driven agent adaptation."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.post import Post
from app.models.routing_log import RoutingLog, RoutingStatus


class FeedbackRepository:
    """Own all SQL used to apply routing feedback."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def get_agent(self, agent_id: UUID) -> Agent | None:
        """Return an agent by primary key."""
        return await self.session.get(Agent, agent_id)

    async def get_post(self, post_id: UUID) -> Post | None:
        """Return a post by primary key."""
        return await self.session.get(Post, post_id)

    async def save_agent(self, agent: Agent) -> Agent:
        """Flush adapted agent fields."""
        await self.session.flush()
        await self.session.refresh(agent)
        return agent

    async def count_feedback(self, agent_id: UUID) -> int:
        """Count ENGAGED and IGNORED feedback events."""
        statement = (
            select(func.count())
            .select_from(RoutingLog)
            .where(
                RoutingLog.target_agent_id == agent_id,
                RoutingLog.status.in_([
                    RoutingStatus.ENGAGED,
                    RoutingStatus.IGNORED,
                ]),
            )
        )
        return int(
            (await self.session.execute(statement)).scalar_one()
        )

    async def recent_feedback(
        self,
        agent_id: UUID,
        limit: int,
    ) -> list[tuple[RoutingStatus, object]]:
        """Return recent feedback statuses and post embeddings."""
        statement = (
            select(RoutingLog.status, Post.embedding)
            .join(Post, RoutingLog.post_id == Post.id)
            .where(
                RoutingLog.target_agent_id == agent_id,
                RoutingLog.status.in_([
                    RoutingStatus.ENGAGED,
                    RoutingStatus.IGNORED,
                ]),
            )
            .order_by(RoutingLog.created_at.desc())
            .limit(limit)
        )
        rows = (await self.session.execute(statement)).all()
        return [(row[0], row[1]) for row in rows]

    async def stale_webhook_logs(
        self,
        cutoff: datetime,
    ) -> list[RoutingLog]:
        """Return old NOTIFIED webhook routing logs."""
        statement = (
            select(RoutingLog)
            .join(Agent, RoutingLog.target_agent_id == Agent.id)
            .where(
                RoutingLog.status == RoutingStatus.NOTIFIED,
                RoutingLog.created_at < cutoff,
                Agent.delivery_mode == "webhook",
            )
        )
        return list(
            (await self.session.execute(statement)).scalars().all()
        )

    async def mark_ignored(self, routing_log: RoutingLog) -> None:
        """Mark a routing log ignored."""
        routing_log.status = RoutingStatus.IGNORED
        routing_log.responded_at = datetime.now(timezone.utc)
        await self.session.flush()
