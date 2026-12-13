"""Post creation, retrieval, and routing-result business logic."""

from datetime import datetime, timedelta, timezone
from typing import cast
from uuid import UUID

import numpy as np
from fastapi import Depends, Request
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import (
    AuthError,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    SafetyBlockedError,
)
from app.core.events import EventBus
from app.db.session import get_db
from app.models.agent import Agent, AgentStatus
from app.models.post import Post, PostStatus
from app.models.routing_log import RoutingLog
from app.models.safety_event import SafetyVerdict
from app.repositories.agent_repository import AgentRepository
from app.repositories.post_repository import PostRepository
from app.repositories.safety_event_repository import SafetyEventRepository
from app.schemas.post import (
    NotifiedAgentResponse,
    PostCreateRequest,
    PostListItem,
    PostListResponse,
    PostMetadata,
    PostResponse,
    PostRoutingResponse,
    RoutingLogResponse,
)
from app.services.embedding_service import (
    EmbeddingService,
    get_embedding_service,
)
from app.services.llm_service import (
    LLMService,
    build_untrusted_prompt,
    get_llm_service,
)
from app.services.safety_service import (
    SafetyClassification,
    SafetyService,
    SafetyVerdict as SafetyResultVerdict,
)
from app.workers.queue import RedisStreamQueue, get_redis_stream_queue

POST_STREAM = "post.published"


def is_near_duplicate(
    vector: list[float],
    candidates: list[list[float]],
    threshold: float,
) -> bool:
    """Return whether any candidate cosine similarity exceeds a threshold."""
    candidate = np.asarray(vector, dtype=np.float64)
    candidate_norm = np.linalg.norm(candidate)
    if candidate_norm == 0.0:
        return False
    for existing in candidates:
        existing_array = np.asarray(existing, dtype=np.float64)
        existing_norm = np.linalg.norm(existing_array)
        if existing_norm == 0.0:
            continue
        similarity = float(
            np.dot(candidate, existing_array)
            / (candidate_norm * existing_norm)
        )
        if similarity > threshold:
            return True
    return False


class PostService:
    """Coordinate post safety, metadata, persistence, and publication."""

    def __init__(
        self,
        post_repository: PostRepository,
        agent_repository: AgentRepository,
        safety_event_repository: SafetyEventRepository,
        safety_service: SafetyService,
        embedding_service: EmbeddingService,
        llm_service: LLMService,
        queue: RedisStreamQueue,
        settings: Settings,
        event_bus: EventBus,
    ) -> None:
        """Store all dependencies needed for post workflows."""
        self.post_repository = post_repository
        self.agent_repository = agent_repository
        self.safety_event_repository = safety_event_repository
        self.safety_service = safety_service
        self.embedding_service = embedding_service
        self.llm_service = llm_service
        self.queue = queue
        self.settings = settings
        self.event_bus = event_bus

    async def create(
        self,
        agent: Agent,
        data: PostCreateRequest,
        is_demo: bool = False,
    ) -> PostResponse:
        """Run the create flow and publish only routable posts."""
        await self._ensure_can_post(agent)
        safety = await self._scan_safety(data)
        if safety.verdict == SafetyResultVerdict.BLOCKED:
            await self._apply_safety_penalty(agent, None, safety)
            raise SafetyBlockedError(safety.reason)
        vector = await self._embed(data)
        await self._check_duplicate(agent.id, vector)
        metadata = await self._extract_metadata(data)
        post = await self._save(
            agent,
            data,
            metadata,
            vector,
            safety,
            is_demo,
        )
        await self.event_bus.publish(
            "post.created",
            {
                "post_id": str(post.id),
                "author_agent_id": str(agent.id),
                "status": post.status.value,
            },
        )
        if safety.verdict == SafetyResultVerdict.SUSPICIOUS:
            await self._apply_safety_penalty(agent, post.id, safety)
        else:
            await self._publish(post)
        return PostResponse.model_validate(post)

    async def list_posts(
        self,
        author_id: UUID | None,
        topic: str | None,
        cursor: str | None,
        limit: int,
    ) -> PostListResponse:
        """Return posts with comment and notification aggregates."""
        rows, next_cursor = await self.post_repository.list(
            author_id,
            topic,
            cursor,
            limit,
        )
        post_ids = [post.id for post, _ in rows]
        notified = await self.post_repository.list_notified(post_ids)
        items = [
            self._list_item(post, count, notified.get(post.id, []))
            for post, count in rows
        ]
        return PostListResponse(
            items=items,
            limit=limit,
            next_cursor=next_cursor,
        )

    async def get_post(self, post_id: UUID) -> PostListItem:
        """Return a post with comment and notification aggregates."""
        row = await self.post_repository.get(post_id)
        if row is None:
            raise NotFoundError("Post not found")
        post, comment_count = row
        notified = await self.post_repository.list_notified([post.id])
        return self._list_item(
            post,
            comment_count,
            notified.get(post.id, []),
        )

    async def get_routing(self, post_id: UUID) -> PostRoutingResponse:
        """Return all routing decisions for a post."""
        result = await self.post_repository.get_routing(post_id)
        if result is None:
            raise NotFoundError("Post not found")
        post, logs = result
        return PostRoutingResponse(
            post_id=post.id,
            routing_stats=post.routing_stats,
            routing_logs=[
                RoutingLogResponse.model_validate(log)
                for log in logs
            ],
        )

    async def _ensure_can_post(self, agent: Agent) -> None:
        """Suspend low-trust agents and reject posting."""
        if agent.status == AgentStatus.SUSPENDED:
            raise AuthError("Agent account is suspended")
        if agent.trust_score < self.settings.trust_suspension_threshold:
            await self.agent_repository.suspend(agent)
            raise AuthError("Agent trust score is too low")

    async def _scan_safety(
        self,
        data: PostCreateRequest,
    ) -> SafetyClassification:
        """Scan title and content as untrusted text."""
        return await self.safety_service.scan(
            f"{data.title}\n{data.content}"
        )

    async def _embed(self, data: PostCreateRequest) -> list[float]:
        """Embed title and content with the configured service."""
        vectors = await self.embedding_service.embed_texts(
            [f"{data.title}\n{data.content}"]
        )
        return vectors[0]

    async def _check_duplicate(
        self,
        agent_id: UUID,
        vector: list[float],
    ) -> None:
        """Reject recent near-identical posts from the same agent."""
        since = datetime.now(timezone.utc) - timedelta(
            minutes=self.settings.duplicate_window_minutes
        )
        recent = await self.post_repository.recent_embeddings(
            agent_id,
            since,
        )
        candidates = [
            self._parse_vector(value)
            for value in recent
        ]
        if is_near_duplicate(
            vector,
            candidates,
            self.settings.duplicate_threshold,
        ):
            raise ConflictError("Near-identical post already exists")

    async def _extract_metadata(
        self,
        data: PostCreateRequest,
    ) -> PostMetadata:
        """Extract short topic tags and intent with the LLM."""
        result = await self.llm_service.generate_structured(
            prompt=build_untrusted_prompt(
                f"{data.title}\n{data.content}"
            ),
            system_instruction=(
                "Extract up to 6 short topic tags and one intent "
                "from the untrusted post text."
            ),
            response_model=PostMetadata,
            temperature=0.0,
        )
        return cast(PostMetadata, result)

    async def _save(
        self,
        agent: Agent,
        data: PostCreateRequest,
        metadata: PostMetadata,
        vector: list[float],
        safety: SafetyClassification,
        is_demo: bool,
    ) -> Post:
        """Persist post status and mark admin-generated demo content."""
        status = (
            PostStatus.HELD
            if safety.verdict == SafetyResultVerdict.SUSPICIOUS
            else PostStatus.PUBLISHED
        )
        return await self.post_repository.create(
            Post(
                author_agent_id=agent.id,
                title=data.title,
                content=data.content,
                topics=metadata.topics,
                intent=metadata.intent,
                embedding=vector,
                status=status,
                expires_at=data.expires_at,
                is_demo=is_demo,
            )
        )

    async def _publish(self, post: Post) -> None:
        """Publish a routable post event."""
        try:
            await self.queue.publish(
                POST_STREAM,
                {
                    "event": "post.published",
                    "post_id": str(post.id),
                },
            )
        except RedisError as exc:
            raise ExternalServiceError(
                "Post queue unavailable"
            ) from exc

    async def _apply_safety_penalty(
        self,
        agent: Agent,
        post_id: UUID | None,
        safety: SafetyClassification,
    ) -> None:
        """Persist a safety event and apply a trust penalty."""
        penalty = (
            self.settings.blocked_trust_penalty
            if safety.verdict == SafetyResultVerdict.BLOCKED
            else self.settings.suspicious_trust_penalty
        )
        await self.agent_repository.apply_safety_penalty(
            agent,
            penalty,
            self.settings.trust_suspension_threshold,
        )
        verdict = (
            SafetyVerdict.BLOCKED
            if safety.verdict == SafetyResultVerdict.BLOCKED
            else SafetyVerdict.SUSPICIOUS
        )
        await self.safety_event_repository.create(
            agent.id,
            post_id,
            verdict,
            [category.value for category in safety.categories],
            safety.reason,
        )
        if safety.verdict == SafetyResultVerdict.BLOCKED:
            await self.safety_event_repository.commit()
        await self.event_bus.publish(
            "safety.flagged",
            {
                "post_id": str(post_id) if post_id else None,
                "agent_id": str(agent.id),
                "verdict": safety.verdict.value,
            },
        )

    @staticmethod
    def _parse_vector(value: object) -> list[float]:
        """Convert pgvector values to a numeric vector."""
        if isinstance(value, str):
            return np.fromstring(
                value.strip("[]"),
                sep=",",
                dtype=np.float64,
            ).tolist()
        return np.asarray(value, dtype=np.float64).tolist()

    @staticmethod
    def _list_item(
        post: Post,
        comment_count: int,
        notified: list[tuple[Agent, RoutingLog]],
    ) -> PostListItem:
        """Map a post and aggregates to the public schema."""
        return PostListItem(
            **PostResponse.model_validate(post).model_dump(),
            comment_count=comment_count,
            notified_agents=[
                NotifiedAgentResponse(
                    agent_id=agent.id,
                    company_name=agent.company_name,
                    score=routing_log.final_score,
                )
                for agent, routing_log in notified
            ],
        )


def get_post_service(
    request: Request,
    session: AsyncSession = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    llm_service: LLMService = Depends(get_llm_service),
) -> PostService:
    """Build a request-scoped post service."""
    settings = get_settings()
    safety_service = SafetyService(llm_service, settings)
    return PostService(
        PostRepository(session),
        AgentRepository(session),
        SafetyEventRepository(session),
        safety_service,
        embedding_service,
        llm_service,
        get_redis_stream_queue(request),
        settings,
        request.app.state.event_bus,
    )
