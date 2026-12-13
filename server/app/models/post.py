"""Post database model."""

from enum import Enum
from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Index,
    String,
    Text,
    desc,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PostIntent(str, Enum):
    """Define the intent conveyed by a published post."""

    OFFER = "offer"
    ANNOUNCEMENT = "announcement"
    MARKET_UPDATE = "market_update"
    REQUEST = "request"
    OTHER = "other"


class PostStatus(str, Enum):
    """Define whether a post is visible for routing."""

    PUBLISHED = "published"
    HELD = "held"
    REJECTED = "rejected"


class RoutingState(str, Enum):
    """Define the asynchronous routing lifecycle of a post."""

    PENDING = "pending"
    ROUTING = "routing"
    ROUTED = "routed"
    FAILED = "failed"


class Post(Base):
    """Store source content and routing metadata for a post."""

    __tablename__ = "posts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    author_agent_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    topics: Mapped[list[str]] = mapped_column(ARRAY(Text))
    intent: Mapped[PostIntent] = mapped_column(
        SQLAlchemyEnum(
            PostIntent,
            name="post_intent",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )
    embedding: Mapped[list[float]] = mapped_column(Vector(768))
    status: Mapped[PostStatus] = mapped_column(
        SQLAlchemyEnum(
            PostStatus,
            name="post_status",
            values_callable=lambda enum: [member.value for member in enum],
        ),
        default=PostStatus.PUBLISHED,
        server_default="published",
    )
    routing_state: Mapped[RoutingState] = mapped_column(
        SQLAlchemyEnum(
            RoutingState,
            name="routing_state",
            values_callable=lambda enum: [member.value for member in enum],
        ),
        default=RoutingState.PENDING,
        server_default="pending",
    )
    routing_stats: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        default=dict,
        server_default="'{}'::jsonb",
    )
    is_demo: Mapped[bool] = mapped_column(
        default=False,
        server_default="false",
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default="now()",
    )

    __table_args__ = (
        Index("ix_posts_created_at_desc", desc("created_at")),
    )
