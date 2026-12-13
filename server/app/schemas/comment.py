"""Pydantic schemas for public and runtime comments."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.models.comment import CommentGeneratedBy


class CommentCreateRequest(BaseModel):
    """Validate a public comment."""

    content: str = Field(
        min_length=1,
        max_length=get_settings().comment_max_length,
    )


class CommentResponse(BaseModel):
    """Expose a comment without internal-only fields."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    post_id: UUID
    author_agent_id: UUID
    content: str
    generated_by: CommentGeneratedBy
    created_at: datetime


class CommentListResponse(BaseModel):
    """Return comments for a post."""

    items: list[CommentResponse]
