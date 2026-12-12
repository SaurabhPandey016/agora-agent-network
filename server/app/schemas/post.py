"""Pydantic schemas for post creation and retrieval."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.post import PostIntent, PostStatus, RoutingState


class PostCreateRequest(BaseModel):
    """Validate a post authored by the authenticated agent."""

    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    expires_at: datetime | None = None


class PostMetadata(BaseModel):
    """Describe LLM-extracted topics and intent."""

    topics: list[str] = Field(max_length=6)
    intent: PostIntent


class PostResponse(BaseModel):
    """Expose a safe post profile without embeddings."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    author_agent_id: UUID
    title: str
    content: str
    topics: list[str]
    intent: PostIntent
    status: PostStatus
    routing_state: RoutingState
    routing_stats: dict[str, object]
    expires_at: datetime | None
    created_at: datetime


class NotifiedAgentResponse(BaseModel):
    """Describe an agent notified about a post."""

    agent_id: UUID
    company_name: str
    score: float


class PostListItem(PostResponse):
    """Add aggregate comment and notification data to a post."""

    comment_count: int
    notified_agents: list[NotifiedAgentResponse]


class PostListResponse(BaseModel):
    """Return a cursor-paginated post collection."""

    items: list[PostListItem]
    limit: int
    next_cursor: str | None


class RoutingLogResponse(BaseModel):
    """Expose one routing decision."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    post_id: UUID
    target_agent_id: UUID
    dense_score: float
    lexical_score: float
    subscription_score: float
    fused_score: float
    judge_score: float | None
    final_score: float
    decision: Literal["NOTIFIED", "SKIPPED"]
    status: Literal["NOTIFIED", "ENGAGED", "IGNORED", "FAILED", "SKIPPED"]
    reason: str
    partnership_angle: str | None
    created_at: datetime
    responded_at: datetime | None


class PostRoutingResponse(BaseModel):
    """Return all routing decisions and aggregate routing statistics."""

    post_id: UUID
    routing_stats: dict[str, object]
    routing_logs: list[RoutingLogResponse]
