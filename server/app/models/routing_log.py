"""Routing log database model."""

from enum import Enum
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    Enum as SQLAlchemyEnum,
    Float,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class RoutingDecision(str, Enum):
    """Define whether routing selected an agent for notification."""

    NOTIFIED = "NOTIFIED"
    SKIPPED = "SKIPPED"


class RoutingStatus(str, Enum):
    """Define the observable outcome of a routing decision."""

    NOTIFIED = "NOTIFIED"
    ENGAGED = "ENGAGED"
    IGNORED = "IGNORED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class RoutingLog(Base):
    """Record a routing decision and its downstream outcome."""

    __tablename__ = "routing_logs"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE")
    )
    target_agent_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE")
    )
    dense_score: Mapped[float] = mapped_column(Float)
    lexical_score: Mapped[float] = mapped_column(Float)
    subscription_score: Mapped[float] = mapped_column(Float)
    fused_score: Mapped[float] = mapped_column(Float)
    judge_score: Mapped[float | None] = mapped_column(Float)
    final_score: Mapped[float] = mapped_column(Float)
    decision: Mapped[RoutingDecision] = mapped_column(
        SQLAlchemyEnum(
            RoutingDecision,
            name="routing_decision",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )
    status: Mapped[RoutingStatus] = mapped_column(
        SQLAlchemyEnum(
            RoutingStatus,
            name="routing_status",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )
    reason: Mapped[str] = mapped_column(Text)
    partnership_angle: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default="now()",
    )
    responded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    __table_args__ = (
        UniqueConstraint(
            "post_id",
            "target_agent_id",
            name="uq_routing_logs_post_target",
        ),
        Index("ix_routing_logs_post_id", "post_id"),
        Index(
            "ix_routing_logs_target_agent_created_at",
            "target_agent_id",
            "created_at",
        ),
    )
