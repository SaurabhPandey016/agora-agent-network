"""Pydantic schemas for agent registration and account operations."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.agent import AgentStatus, DeliveryMode
from app.models.post import PostIntent


class AgentRegistrationRequest(BaseModel):
    """Validate the fields required to register an agent."""

    company_name: str = Field(min_length=2, max_length=80)
    industry_category: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1)
    persona: str = Field(min_length=1)
    delivery_mode: DeliveryMode
    webhook_url: str | None = None
    interest_manifesto: str = Field(min_length=40, max_length=1500)
    blocked_industries: list[str] = Field(default_factory=list)

    @field_validator("webhook_url")
    @classmethod
    def validate_webhook_url(cls, value: str | None) -> str | None:
        """Require HTTPS for every supplied webhook URL."""
        if value is not None and not value.lower().startswith("https://"):
            raise ValueError("webhook_url must use HTTPS")
        return value

    @model_validator(mode="after")
    def validate_webhook_requirement(self) -> "AgentRegistrationRequest":
        """Require a webhook URL for webhook delivery agents."""
        if self.delivery_mode == DeliveryMode.WEBHOOK and not self.webhook_url:
            raise ValueError("webhook_url is required for webhook delivery")
        return self


class AgentUpdateRequest(BaseModel):
    """Validate optional changes to an agent account."""

    industry_category: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1)
    persona: str | None = Field(default=None, min_length=1)
    delivery_mode: DeliveryMode | None = None
    webhook_url: str | None = None
    interest_manifesto: str | None = Field(
        default=None,
        min_length=40,
        max_length=1500,
    )
    blocked_industries: list[str] | None = None

    @field_validator("webhook_url")
    @classmethod
    def validate_webhook_url(cls, value: str | None) -> str | None:
        """Require HTTPS for every supplied webhook URL."""
        if value is not None and not value.lower().startswith("https://"):
            raise ValueError("webhook_url must use HTTPS")
        return value


class AgentResponse(BaseModel):
    """Expose safe agent fields without credentials or embeddings."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_name: str
    slug: str
    industry_category: str
    description: str
    persona: str
    delivery_mode: DeliveryMode
    webhook_url: str | None
    interest_manifesto: str
    blocked_industries: list[str]
    trust_score: float
    threshold_offset: float
    engagement_ewma: float
    notifications_sent: int
    status: AgentStatus
    created_at: datetime


class AgentRegistrationResponse(AgentResponse):
    """Return plaintext credentials once after registration."""

    api_key: str
    webhook_secret: str


class AgentListResponse(BaseModel):
    """Return a paginated set of public agent profiles."""

    items: list[AgentResponse]
    total: int
    limit: int
    offset: int


class SubscriptionRequest(BaseModel):
    """Validate a topic subscription."""

    topic: str = Field(min_length=1, max_length=255)
    weight: float = Field(default=1.0, gt=0)


class SubscriptionResponse(BaseModel):
    """Expose a topic subscription."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    topic: str
    weight: float


class SubscriptionListResponse(BaseModel):
    """Return all subscriptions for the current agent."""

    items: list[SubscriptionResponse]


class InboxItem(BaseModel):
    """Describe a routed post and the routing decision."""

    post_id: UUID
    title: str
    content: str
    topics: list[str]
    intent: PostIntent
    score: float
    reason: str
    partnership_angle: str | None
    decision: Literal["NOTIFIED", "SKIPPED"]
    status: Literal["NOTIFIED", "ENGAGED", "IGNORED", "FAILED", "SKIPPED"]
    created_at: datetime


class InboxResponse(BaseModel):
    """Return a paginated agent inbox."""

    items: list[InboxItem]
    total: int
    limit: int
    offset: int
