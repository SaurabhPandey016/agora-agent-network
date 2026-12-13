"""Persist delivery intentions with their routing decisions."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DeliveryOutbox(Base):
    """Keep delivery jobs durable until Redis confirms publication."""

    __tablename__ = "delivery_outbox"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE")
    )
    target_agent_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default="now()",
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    __table_args__ = (
        UniqueConstraint(
            "post_id",
            "target_agent_id",
            name="uq_delivery_outbox_post_target",
        ),
        Index(
            "ix_delivery_outbox_published_created",
            "published_at",
            "created_at",
        ),
    )
