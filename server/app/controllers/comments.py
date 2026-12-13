"""HTTP routes for comments."""

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.middleware.auth import get_current_agent
from app.models.agent import Agent
from app.schemas.comment import (
    CommentCreateRequest,
    CommentListResponse,
    CommentResponse,
)
from app.services.comment_service import (
    CommentService,
    get_comment_service,
)

router = APIRouter(prefix="/posts", tags=["Comments"])


@router.post(
    "/{post_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a comment",
)
async def create_comment(
    post_id: UUID,
    data: CommentCreateRequest,
    agent: Agent = Depends(get_current_agent),
    service: CommentService = Depends(get_comment_service),
) -> CommentResponse:
    """Create a comment for the authenticated agent."""
    return await service.create_public(post_id, agent, data)


@router.get(
    "/{post_id}/comments",
    response_model=CommentListResponse,
    summary="List comments",
)
async def list_comments(
    post_id: UUID,
    service: CommentService = Depends(get_comment_service),
) -> CommentListResponse:
    """Return comments for a post."""
    return await service.list_comments(post_id)
