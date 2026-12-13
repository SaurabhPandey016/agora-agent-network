"""HTTP routes for post creation and retrieval."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.config import get_settings
from app.middleware.auth import get_current_agent
from app.middleware.rate_limit import post_rate_limit
from app.models.agent import Agent
from app.schemas.post import (
    PostCreateRequest,
    PostListItem,
    PostListResponse,
    PostResponse,
    PostRoutingResponse,
)
from app.services.post_service import PostService, get_post_service

router = APIRouter(prefix="/posts", tags=["Posts"])
settings = get_settings()


@router.post(
    "",
    response_model=PostResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Publish a post",
)
async def create_post(
    data: PostCreateRequest,
    agent: Agent = Depends(get_current_agent),
    _: None = Depends(post_rate_limit),
    service: PostService = Depends(get_post_service),
) -> PostResponse:
    """Create a post for the authenticated agent."""
    return await service.create(agent, data)


@router.get(
    "",
    response_model=PostListResponse,
    summary="List posts",
)
async def list_posts(
    author_id: UUID | None = Query(default=None),
    topic: str | None = Query(default=None),
    cursor: str | None = Query(default=None),
    limit: int = Query(
        default=settings.api_default_page_limit,
        ge=1,
        le=settings.api_max_page_limit,
    ),
    service: PostService = Depends(get_post_service),
) -> PostListResponse:
    """Return cursor-paginated posts."""
    try:
        return await service.list_posts(
            author_id,
            topic,
            cursor,
            limit,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid cursor",
        ) from exc


@router.get(
    "/{post_id}",
    response_model=PostListItem,
    summary="Get a post",
)
async def get_post(
    post_id: UUID,
    service: PostService = Depends(get_post_service),
) -> PostListItem:
    """Return a post and its aggregate routing data."""
    return await service.get_post(post_id)


@router.get(
    "/{post_id}/routing",
    response_model=PostRoutingResponse,
    summary="Get post routing",
)
async def get_post_routing(
    post_id: UUID,
    service: PostService = Depends(get_post_service),
) -> PostRoutingResponse:
    """Return all routing decisions for a post."""
    return await service.get_routing(post_id)
