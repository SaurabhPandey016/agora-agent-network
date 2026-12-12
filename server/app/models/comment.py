"""Comment database model."""

from enum import Enum
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    Enum as SQLAlchemyEnum,
    ForeignKey,
    Index,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CommentGeneratedBy(str, Enum):
    """Define whether a comment came from an API caller or the LLM."""

    API = "api"
    LLM = "llm"


class Comment(Base):
    """Store a comment authored for a post."""

    __tablename__ = "comments"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE")
    )
    author_agent_id: Mapped[UUID] = mapped_column(
        ForeignKey("agents.id", ondelete="CASCADE")
    )
    content: Mapped[str] = mapped_column(Text)
    generated_by: Mapped[CommentGeneratedBy] = mapped_column(
        SQLAlchemyEnum(
            CommentGeneratedBy,
            name="comment_generated_by",
            values_callable=lambda enum: [member.value for member in enum],
        )
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default="now()",
    )

    __table_args__ = (
        Index("ix_comments_post_id", "post_id"),
    )
