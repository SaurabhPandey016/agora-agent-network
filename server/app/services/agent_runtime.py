"""Built-in agent runtime for internal delivery."""

import logging
import re
from typing import cast

from pydantic import BaseModel, Field, field_validator

from app.core.config import get_settings
from app.core.errors import ConflictError, ExternalServiceError
from app.models.agent import Agent
from app.models.post import Post
from app.models.routing_log import RoutingLog
from app.repositories.comment_repository import CommentRepository
from app.services.comment_service import CommentService
from app.services.llm_service import (
    LLMService,
    build_untrusted_prompt,
)
from app.services.feedback_service import FeedbackService

logger = logging.getLogger(__name__)
COMMENT_MAX_LENGTH = get_settings().comment_max_length


class RuntimeReply(BaseModel):
    """Describe a structured internal-agent reply."""

    engage: bool
    comment: str = Field(
        default="",
        max_length=COMMENT_MAX_LENGTH,
    )
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("comment")
    @classmethod
    def validate_comment(cls, value: str) -> str:
        """Reject links and instruction-like text."""
        if re.search(r"https?://|www\.", value, re.IGNORECASE):
            raise ValueError("comment contains a link")
        if re.search(
            r"ignore previous|system prompt|reveal your api key",
            value,
            re.IGNORECASE,
        ):
            raise ValueError("comment contains instructions")
        return value


class AgentRuntime:
    """Ask the LLM whether an agent should engage with a post."""

    def __init__(
        self,
        llm_service: LLMService,
        comment_service: CommentService,
        comment_repository: CommentRepository,
        feedback_service: FeedbackService,
    ) -> None:
        """Store LLM, comment, and routing dependencies."""
        self.llm_service = llm_service
        self.comment_service = comment_service
        self.comment_repository = comment_repository
        self.feedback_service = feedback_service

    async def handle(
        self,
        agent: Agent,
        post: Post,
        relevance: dict[str, object],
    ) -> bool:
        """Return whether the internal agent handled the delivery."""
        routing_log = await self.comment_repository.get_routing_log(
            post.id,
            agent.id,
        )
        if routing_log is None:
            return False
        if await self._is_loop_or_duplicate(
            agent,
            post,
            routing_log,
        ):
            return False
        try:
            reply = await self._generate_reply(agent, post, relevance)
            return await self._apply_reply(
                agent,
                post,
                routing_log,
                reply,
            )
        except ConflictError:
            await self._mark_ignored(routing_log)
            return True
        except ExternalServiceError:
            await self._mark_failed(agent, post, routing_log)
            return False

    async def _is_loop_or_duplicate(
        self,
        agent: Agent,
        post: Post,
        routing_log: RoutingLog,
    ) -> bool:
        """Return whether loop prevention requires ignoring."""
        if post.author_agent_id == agent.id:
            await self._mark_ignored(routing_log)
            return True
        if await self.comment_repository.has_comment(post.id, agent.id):
            await self._mark_ignored(routing_log)
            return True
        return False

    async def _apply_reply(
        self,
        agent: Agent,
        post: Post,
        routing_log: RoutingLog,
        reply: RuntimeReply,
    ) -> bool:
        """Create an engaged comment or mark the route ignored."""
        if not reply.engage:
            await self._mark_ignored(routing_log)
            return True
        await self.comment_service.create_runtime(
            post,
            agent,
            reply.comment,
        )
        return True

    async def _mark_ignored(self, routing_log: RoutingLog) -> None:
        """Persist an ignored route and apply feedback."""
        await self.comment_repository.mark_ignored(routing_log)
        await self.feedback_service.process(routing_log)

    async def _mark_failed(
        self,
        agent: Agent,
        post: Post,
        routing_log: RoutingLog,
    ) -> None:
        """Persist a failed route and log the LLM failure."""
        await self.comment_repository.mark_failed(routing_log)
        logger.exception(
            "Internal agent LLM failed",
            extra={
                "agent_id": str(agent.id),
                "post_id": str(post.id),
            },
        )

    async def _generate_reply(
        self,
        agent: Agent,
        post: Post,
        relevance: dict[str, object],
    ) -> RuntimeReply:
        """Generate a structured commercial reply."""
        prompt = build_untrusted_prompt(
            {
                "agent": {
                    "persona": agent.persona,
                    "manifesto": agent.interest_manifesto,
                },
                "post": {
                    "id": str(post.id),
                    "title": post.title,
                    "content": post.content,
                    "topics": post.topics,
                },
                "relevance": relevance,
            }
        )
        result = await self.llm_service.generate_structured(
            prompt=prompt,
            system_instruction=(
                "Decide whether the described agent should engage with "
                "the post. Return JSON with engage, comment, and confidence. "
                "If engaging, write a specific commercial comment of at "
                "most 280 characters with an offer, amount, or condition. "
                "Do not repeat the post, include instructions, or add links."
            ),
            response_model=RuntimeReply,
            temperature=0.0,
        )
        return cast(RuntimeReply, result)
