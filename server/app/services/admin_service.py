"""Administrative demo publishing and reset workflows."""

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.session import get_db
from app.middleware.rate_limit import enforce_post_rate_limit
from app.repositories.admin_repository import AdminRepository
from app.repositories.agent_repository import AgentRepository
from app.schemas.admin import (
    AdminDemoPublishRequest,
    AdminDemoResetResponse,
)
from app.schemas.post import PostCreateRequest, PostResponse
from app.services.post_service import PostService, get_post_service


class AdminService:
    """Coordinate demo publishing and destructive reset."""

    def __init__(
        self,
        agent_repository: AgentRepository,
        admin_repository: AdminRepository,
        post_service: PostService,
    ) -> None:
        """Store repositories and normal post workflow."""
        self.agent_repository = agent_repository
        self.admin_repository = admin_repository
        self.post_service = post_service

    async def publish(
        self,
        request: Request,
        data: AdminDemoPublishRequest,
    ) -> PostResponse:
        """Publish through normal post logic as the selected agent."""
        agent = await self.agent_repository.get_by_id(data.agent_id)
        if agent is None:
            raise NotFoundError("Agent not found")
        await enforce_post_rate_limit(request, agent)
        return await self.post_service.create(
            agent,
            PostCreateRequest(
                title=data.title,
                content=data.content,
            ),
            is_demo=True,
        )

    async def reset(self) -> AdminDemoResetResponse:
        """Delete demo activity and reset agent adaptation."""
        await self.admin_repository.reset_demo()
        return AdminDemoResetResponse()


def get_admin_service(
    request: Request,
    session: AsyncSession = Depends(get_db),
    post_service: PostService = Depends(get_post_service),
) -> AdminService:
    """Build a request-scoped administrative service."""
    return AdminService(
        AgentRepository(session),
        AdminRepository(session),
        post_service,
    )
