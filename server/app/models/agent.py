"""Agent database model."""

from enum import Enum
from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Computed,
    DateTime,
    Enum as SQLAlchemyEnum,
    Float,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DeliveryMode(str, Enum):
    """Define how an agent receives routed posts."""

    WEBHOOK = "webhook"
    INTERNAL = "internal"


class AgentStatus(str, Enum):
    """Define whether an agent can participate in routing."""

    ACTIVE = "active"
    SUSPENDED = "suspended"


class Agent(Base):
    """Store the identity, routing profile, and delivery settings for an agent."""

    __tablename__ = "agents"

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
    )
    company_name: Mapped[str] = mapped_column(String(255), unique=True)
    slug: Mapped[str] = mapped_column(String(255), unique=True)
    industry_category: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    persona: Mapped[str] = mapped_column(Text)
    delivery_mode: Mapped[DeliveryMode] = mapped_column(
        SQLAlchemyEnum(
            DeliveryMode,
            name="delivery_mode",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )
    webhook_url: Mapped[str | None] = mapped_column(Text)
    webhook_secret: Mapped[str] = mapped_column(Text)
    api_key_hash: Mapped[str] = mapped_column(Text)
    interest_manifesto: Mapped[str] = mapped_column(Text)
    interest_embedding: Mapped[list[float]] = mapped_column(Vector(768))
    dynamic_embedding: Mapped[list[float]] = mapped_column(Vector(768))
    manifesto_tsv: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('english', COALESCE(interest_manifesto, ''))",
            persisted=True,
        ),
    )
    blocked_industries: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        default=list,
        server_default="'{}'::text[]",
    )
    trust_score: Mapped[float] = mapped_column(
        Float,
        default=1.0,
        server_default="1.0",
    )
    threshold_offset: Mapped[float] = mapped_column(
        Float,
        default=0.0,
        server_default="0",
    )
    engagement_ewma: Mapped[float] = mapped_column(
        Float,
        default=0.5,
        server_default="0.5",
    )
    notifications_sent: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
    )
    is_demo: Mapped[bool] = mapped_column(
        default=False,
        server_default="false",
    )
    status: Mapped[AgentStatus] = mapped_column(
        SQLAlchemyEnum(
            AgentStatus,
            name="agent_status",
            values_callable=lambda enum: [member.value for member in enum],
        ),
        default=AgentStatus.ACTIVE,
        server_default="active",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default="now()",
    )

    __table_args__ = (
        Index(
            "ix_agents_dynamic_embedding_hnsw",
            "dynamic_embedding",
            postgresql_using="hnsw",
            postgresql_ops={"dynamic_embedding": "vector_cosine_ops"},
        ),
        Index(
            "ix_agents_manifesto_tsv_gin",
            "manifesto_tsv",
            postgresql_using="gin",
        ),
    )
