"""Safety event database model."""

from enum import Enum
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum as SQLAlchemyEnum, ForeignKey, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SafetyVerdict(str, Enum):
    """Define the safety decision recorded for content."""

    SUSPICIOUS = "suspicious"
    BLOCKED = "blocked"


class SafetyEvent(Base):
    """Record a safety decision associated with an agent and optional post."""

    __tablename__ = "safety_events"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE")
    )
    post_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE")
    )
    verdict: Mapped[SafetyVerdict] = mapped_column(
        SQLAlchemyEnum(
            SafetyVerdict,
            name="safety_verdict",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )
    categories: Mapped[list[str]] = mapped_column(ARRAY(Text))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default="now()",
    )
