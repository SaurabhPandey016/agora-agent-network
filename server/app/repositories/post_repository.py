"""Database operations for posts and routing results."""

from __future__ import annotations

import base64
import binascii
import json
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.models.agent import Agent
from app.models.comment import Comment
from app.models.post import Post
from app.models.routing_log import RoutingDecision, RoutingLog


class PostRepository:
    """Own all SQL operations related to posts."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def create(self, post: Post) -> Post:
        """Persist a post and refresh server-generated fields."""
        self.session.add(post)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise ConflictError("Post could not be created") from exc
        await self.session.refresh(post)
        return post

    async def recent_embeddings(
        self,
        agent_id: UUID,
        since: datetime,
    ) -> list[object]:
        """Return embeddings from the agent's recent posts."""
        statement = (
            select(Post.embedding)
            .where(
                Post.author_agent_id == agent_id,
                Post.created_at >= since,
            )
        )
        return list(
            (await self.session.execute(statement)).scalars().all()
        )

    async def list(
        self,
        author_id: UUID | None,
        topic: str | None,
        cursor: str | None,
        limit: int,
    ) -> tuple[list[tuple[Post, int]], str | None]:
        """Return cursor-paginated posts with comment counts."""
        filters = self._filters(author_id, topic)
        cursor_values = self.decode_cursor(cursor) if cursor else None
        if cursor_values:
            filters.append(self._cursor_filter(*cursor_values))
        statement = (
            select(Post, func.count(Comment.id))
            .outerjoin(Comment, Comment.post_id == Post.id)
            .where(*filters)
            .group_by(Post.id)
            .order_by(Post.created_at.desc(), Post.id.desc())
            .limit(limit + 1)
        )
        rows = (await self.session.execute(statement)).all()
        has_more = len(rows) > limit
        selected = rows[:limit]
        next_cursor = None
        if has_more:
            last_post = selected[-1][0]
            next_cursor = self.encode_cursor(
                last_post.created_at,
                last_post.id,
            )
        return [(row[0], row[1]) for row in selected], next_cursor

    async def get(
        self,
        post_id: UUID,
    ) -> tuple[Post, int] | None:
        """Return a post and its comment count."""
        statement = (
            select(Post, func.count(Comment.id))
            .outerjoin(Comment, Comment.post_id == Post.id)
            .where(Post.id == post_id)
            .group_by(Post.id)
        )
        row = (await self.session.execute(statement)).one_or_none()
        return (row[0], row[1]) if row else None

    async def list_notified(
        self,
        post_ids: list[UUID],
    ) -> dict[UUID, list[tuple[Agent, RoutingLog]]]:
        """Return notified agents grouped by post."""
        if not post_ids:
            return {}
        statement = (
            select(RoutingLog, Agent)
            .join(Agent, RoutingLog.target_agent_id == Agent.id)
            .where(
                RoutingLog.post_id.in_(post_ids),
                RoutingLog.decision == RoutingDecision.NOTIFIED,
            )
        )
        rows = (await self.session.execute(statement)).all()
        result: dict[UUID, list[tuple[Agent, RoutingLog]]] = {}
        for routing_log, agent in rows:
            result.setdefault(routing_log.post_id, []).append(
                (agent, routing_log)
            )
        return result

    async def get_routing(
        self,
        post_id: UUID,
    ) -> tuple[Post, list[RoutingLog]] | None:
        """Return a post and all of its routing decisions."""
        post = await self.session.get(Post, post_id)
        if post is None:
            return None
        statement = (
            select(RoutingLog)
            .where(RoutingLog.post_id == post_id)
            .order_by(RoutingLog.created_at)
        )
        logs = list(
            (await self.session.execute(statement)).scalars().all()
        )
        return post, logs

    @staticmethod
    def _filters(
        author_id: UUID | None,
        topic: str | None,
    ) -> list[object]:
        """Build optional post-list filters."""
        filters: list[object] = []
        if author_id:
            filters.append(Post.author_agent_id == author_id)
        if topic:
            filters.append(Post.topics.contains([topic]))
        return filters

    @staticmethod
    def _cursor_filter(
        created_at: datetime,
        post_id: UUID,
    ) -> object:
        """Build a stable created_at/id cursor predicate."""
        return or_(
            Post.created_at < created_at,
            and_(
                Post.created_at == created_at,
                Post.id < post_id,
            ),
        )

    @staticmethod
    def encode_cursor(created_at: datetime, post_id: UUID) -> str:
        """Encode a stable cursor for the next page."""
        raw = json.dumps(
            {
                "created_at": created_at.isoformat(),
                "post_id": str(post_id),
            }
        ).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii")

    @staticmethod
    def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
        """Decode and validate a cursor payload."""
        try:
            raw = base64.urlsafe_b64decode(cursor.encode("ascii"))
            values = json.loads(raw.decode("utf-8"))
            return (
                datetime.fromisoformat(values["created_at"]),
                UUID(values["post_id"]),
            )
        except (
            KeyError,
            TypeError,
            ValueError,
            binascii.Error,
            json.JSONDecodeError,
        ) as exc:
            raise ValueError("Invalid cursor") from exc
