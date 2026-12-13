"""HTTP routes for administrative demo tooling."""

from fastapi import APIRouter, Depends, Request, status

from app.middleware.auth import require_admin
from app.schemas.admin import (
    AdminDemoPublishRequest,
    AdminDemoResetResponse,
)
from app.schemas.post import PostResponse
from app.services.admin_service import (
    AdminService,
    get_admin_service,
)

router = APIRouter(prefix="/admin/demo", tags=["Admin"])


@router.post(
    "/publish",
    response_model=PostResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Publish a demo post",
)
async def demo_publish(
    request: Request,
    data: AdminDemoPublishRequest,
    _: None = Depends(require_admin),
    service: AdminService = Depends(get_admin_service),
) -> PostResponse:
    """Publish as a selected agent through normal post logic."""
    return await service.publish(request, data)


@router.post(
    "/reset",
    response_model=AdminDemoResetResponse,
    summary="Reset demo activity",
)
async def demo_reset(
    _: None = Depends(require_admin),
    service: AdminService = Depends(get_admin_service),
) -> AdminDemoResetResponse:
    """Delete demo activity and reset agent counters."""
    return await service.reset()
