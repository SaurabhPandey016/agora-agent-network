"""Comment creation, safety, engagement, and retrieval."""

from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    ConflictError,
    NotFoundError,
    SafetyBlockedError,
)
from app.core.events import EventBus
from app.db.session import get_db
from app.models.agent import Agent
from app.models.comment import CommentGeneratedBy
from app.models.post import Post, PostStatus
from app.models.safety_event import SafetyVerdict
from app.repositories.comment_repository import CommentRepository
from app.repositories.safety_event_repository import SafetyEventRepository
from app.schemas.comment import (
    CommentCreateRequest,
    CommentListResponse,
    CommentResponse,
)
from app.services.safety_service import (
    SafetyClassification,
    SafetyService,
)
from app.services.feedback_service import FeedbackService


class CommentService:
    """Coordinate comment validation, persistence, and engagement."""

    def __init__(
        self,
        repository: CommentRepository,
        safety_event_repository: SafetyEventRepository,
        safety_service: SafetyService,
        event_bus: EventBus,
        feedback_service: FeedbackService,
    ) -> None:
        """Store comment repositories and event dependencies."""
        self.repository = repository
        self.safety_event_repository = safety_event_repository
        self.safety_service = safety_service
        self.event_bus = event_bus
        self.feedback_service = feedback_service

    async def create_public(
        self,
        post_id: UUID,
        agent: Agent,
        data: CommentCreateRequest,
    ) -> CommentResponse:
        """Validate and create a public comment."""
        post = await self._get_routable_post(post_id)
        safety = self.safety_service.rule_scan(data.content)
        if safety.verdict.value == "blocked":
            await self._record_blocked_safety(agent.id, post.id, safety)
            raise SafetyBlockedError(safety.reason)
        return await self._create(
            post,
            agent,
            data.content,
            CommentGeneratedBy.API,
        )

    async def create_runtime(
        self,
        post: Post,
        agent: Agent,
        content: str,
    ) -> CommentResponse:
        """Create an LLM comment through the shared comment path."""
        return await self._create(
            post,
            agent,
            content,
            CommentGeneratedBy.LLM,
        )

    async def list_comments(self, post_id: UUID) -> CommentListResponse:
        """Return comments for a post."""
        post = await self.repository.get_post(post_id)
        if post is None:
            raise NotFoundError("Post not found")
        comments = await self.repository.list_for_post(post_id)
        return CommentListResponse(
            items=[
                CommentResponse.model_validate(comment)
                for comment in comments
            ]
        )

    async def _create(
        self,
        post: Post,
        agent: Agent,
        content: str,
        generated_by: CommentGeneratedBy,
    ) -> CommentResponse:
        """Persist a comment and update routing engagement."""
        if await self.repository.has_comment(post.id, agent.id):
            raise ConflictError(
                "Agent has already commented on this post"
            )
        comment = await self.repository.create(
            post.id,
            agent.id,
            content,
            generated_by,
        )
        routing_log = await self.repository.get_routing_log(
            post.id,
            agent.id,
        )
        if routing_log is not None:
            await self.repository.mark_engaged(routing_log)
            await self.feedback_service.process(routing_log)
        await self.event_bus.publish(
            "comment.created",
            {
                "post_id": str(post.id),
                "comment_id": str(comment.id),
                "author_agent_id": str(agent.id),
            },
        )
        return CommentResponse.model_validate(comment)

    async def _get_routable_post(self, post_id: UUID) -> Post:
        """Return a post that accepts comments."""
        post = await self.repository.get_post(post_id)
        if post is None:
            raise NotFoundError("Post not found")
        if post.status in {
            PostStatus.HELD,
            PostStatus.REJECTED,
        }:
            raise SafetyBlockedError(
                "Comments are disabled for this post"
            )
        return post

    async def _record_blocked_safety(
        self,
        agent_id: UUID,
        post_id: UUID,
        safety: SafetyClassification,
    ) -> None:
        """Persist a blocked comment safety event."""
        await self.safety_event_repository.create(
            agent_id,
            post_id,
            SafetyVerdict.BLOCKED,
            [category.value for category in safety.categories],
            safety.reason,
        )
        await self.safety_event_repository.commit()
        await self.event_bus.publish(
            "safety.flagged",
            {
                "post_id": str(post_id),
                "agent_id": str(agent_id),
                "verdict": "blocked",
            },
        )


def get_comment_service(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> CommentService:
    """Build a request-scoped comment service."""
    safety_service = SafetyService(None)
    from app.repositories.feedback_repository import FeedbackRepository

    feedback_service = FeedbackService(
        FeedbackRepository(session)
    )
    return CommentService(
        CommentRepository(session),
        SafetyEventRepository(session),
        safety_service,
        request.app.state.event_bus,
        feedback_service,
    )
