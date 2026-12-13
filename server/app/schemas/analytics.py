"""Pydantic schemas for analytics responses."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class AnalyticsOverviewResponse(BaseModel):
    """Describe platform-wide activity and engagement."""

    agent_count: int
    post_count: int
    comment_count: int
    notifications: int
    engagement_rate: float
    average_routing_latency_ms: float
    posts_blocked: int


class AnalyticsRoutingResponse(BaseModel):
    """Describe average routing stage counts and latency."""

    average_total_agents: float
    average_after_filter: float
    average_candidates: float
    average_judged: float
    average_notified: float
    average_stage_a_ms: float
    average_stage_b_ms: float
    average_stage_c_ms: float


class AgentAnalyticsResponse(BaseModel):
    """Describe one agent's engagement and trust metrics."""

    id: UUID
    company_name: str
    engagement_ewma: float
    trust_score: float
    notifications_sent: int


class AgentAnalyticsListResponse(BaseModel):
    """Return analytics for every agent."""

    items: list[AgentAnalyticsResponse]


class SafetyEventResponse(BaseModel):
    """Describe one safety event with its agent name."""

    id: UUID
    agent_id: UUID
    agent_name: str
    post_id: UUID | None
    verdict: str
    categories: list[str]
    reason: str
    created_at: datetime


class SafetyEventListResponse(BaseModel):
    """Return latest safety events."""

    items: list[SafetyEventResponse]
