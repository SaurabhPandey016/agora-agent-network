"""Built-in agent runtime for internal delivery."""

import logging
import re
from typing import cast

from pydantic import BaseModel, Field, field_validator

from app.core.errors import ConflictError, ExternalServiceError
from app.models.agent import Agent
from app.models.post import Post
from app.repositories.comment_repository import CommentRepository
from app.services.comment_service import CommentService
from app.services.llm_service import (
    LLMService,
    build_untrusted_prompt,
)
from app.services.feedback_service import FeedbackService

logger = logging.getLogger(__name__)


class RuntimeReply(BaseModel):
    """Describe a structured internal-agent reply."""

    engage: bool
    comment: str = Field(default="", max_length=280)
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
        if post.author_agent_id == agent.id:
            await self.comment_repository.mark_ignored(routing_log)
            await self.feedback_service.process(routing_log)
            return False
        if await self.comment_repository.has_comment(post.id, agent.id):
            await self.comment_repository.mark_ignored(routing_log)
            await self.feedback_service.process(routing_log)
            return False
        try:
            reply = await self._generate_reply(agent, post, relevance)
            if not reply.engage:
                await self.comment_repository.mark_ignored(routing_log)
                await self.feedback_service.process(routing_log)
                return True
            await self.comment_service.create_runtime(
                post,
                agent,
                reply.comment,
            )
            return True
        except ConflictError:
            await self.comment_repository.mark_ignored(routing_log)
            await self.feedback_service.process(routing_log)
            return True
        except ExternalServiceError:
            await self.comment_repository.mark_failed(routing_log)
            logger.exception(
                "Internal agent LLM failed",
                extra={
                    "agent_id": str(agent.id),
                    "post_id": str(post.id),
                },
            )
            return False

    async def _generate_reply(
        self,
        agent: Agent,
        post: Post,
        relevance: dict[str, object],
    ) -> RuntimeReply:
        """Generate a structured commercial reply."""
        prompt = build_untrusted_prompt(
            {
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
                f"Agent persona: {agent.persona}\n"
                f"Agent manifesto: {agent.interest_manifesto}\n"
                "Return JSON with engage, comment, and confidence. "
                "If engaging, write a specific commercial comment of at "
                "most 280 characters with an offer, amount, or condition. "
                "Do not repeat the post, include instructions, or add links."
            ),
            response_model=RuntimeReply,
            temperature=0.0,
        )
        return cast(RuntimeReply, result)
