"""Database operations for comments and routing engagement."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.comment import Comment, CommentGeneratedBy
from app.models.post import Post
from app.models.routing_log import RoutingLog, RoutingStatus


class CommentRepository:
    """Own SQL operations for comments and routing engagement."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def get_post(self, post_id: UUID) -> Post | None:
        """Return a post by primary key."""
        return await self.session.get(Post, post_id)

    async def has_comment(
        self,
        post_id: UUID,
        agent_id: UUID,
    ) -> bool:
        """Return whether an agent already commented on a post."""
        statement = select(Comment.id).where(
            Comment.post_id == post_id,
            Comment.author_agent_id == agent_id,
        )
        return (
            await self.session.execute(statement)
        ).scalar_one_or_none() is not None

    async def create(
        self,
        post_id: UUID,
        agent_id: UUID,
        content: str,
        generated_by: CommentGeneratedBy,
    ) -> Comment:
        """Persist a comment and refresh server-generated fields."""
        comment = Comment(
            post_id=post_id,
            author_agent_id=agent_id,
            content=content,
            generated_by=generated_by,
        )
        self.session.add(comment)
        await self.session.flush()
        await self.session.refresh(comment)
        return comment

    async def list_for_post(self, post_id: UUID) -> list[Comment]:
        """Return comments ordered by creation time."""
        statement = (
            select(Comment)
            .where(Comment.post_id == post_id)
            .order_by(Comment.created_at)
        )
        return list(
            (await self.session.execute(statement)).scalars().all()
        )

    async def get_routing_log(
        self,
        post_id: UUID,
        agent_id: UUID,
    ) -> RoutingLog | None:
        """Return the routing decision for an agent and post."""
        statement = select(RoutingLog).where(
            RoutingLog.post_id == post_id,
            RoutingLog.target_agent_id == agent_id,
        )
        return (
            await self.session.execute(statement)
        ).scalar_one_or_none()

    async def mark_engaged(self, routing_log: RoutingLog) -> None:
        """Mark a routed agent as engaged."""
        routing_log.status = RoutingStatus.ENGAGED
        routing_log.responded_at = datetime.now(timezone.utc)
        await self.session.flush()

    async def mark_ignored(self, routing_log: RoutingLog) -> None:
        """Mark a routing decision as ignored."""
        routing_log.status = RoutingStatus.IGNORED
        await self.session.flush()

    async def mark_failed(self, routing_log: RoutingLog) -> None:
        """Mark a routing decision as failed."""
        routing_log.status = RoutingStatus.FAILED
        await self.session.flush()
