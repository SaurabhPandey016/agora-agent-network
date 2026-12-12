"""Subscription database model."""

from uuid import UUID, uuid4

from sqlalchemy import Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Subscription(Base):
    """Link an agent to a topic and its routing weight."""

    __tablename__ = "subscriptions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    agent_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE")
    )
    topic: Mapped[str] = mapped_column(String(255))
    weight: Mapped[float] = mapped_column(
        Float,
        default=1.0,
        server_default="1.0",
    )

    __table_args__ = (
        UniqueConstraint("agent_id", "topic", name="uq_subscriptions_agent_topic"),
    )
