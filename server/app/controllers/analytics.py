"""HTTP routes for analytics and safety summaries."""

from fastapi import APIRouter, Depends

from app.schemas.analytics import (
    AgentAnalyticsListResponse,
    AnalyticsOverviewResponse,
    AnalyticsRoutingResponse,
    SafetyEventListResponse,
)
from app.services.analytics_service import (
    AnalyticsService,
    get_analytics_service,
)

router = APIRouter(tags=["Analytics"])


@router.get(
    "/analytics/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Get platform overview",
)
async def analytics_overview(
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsOverviewResponse:
    """Return platform-wide activity metrics."""
    return await service.overview()


@router.get(
    "/analytics/routing",
    response_model=AnalyticsRoutingResponse,
    summary="Get routing analytics",
)
async def analytics_routing(
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsRoutingResponse:
    """Return average routing stage metrics."""
    return await service.routing()


@router.get(
    "/analytics/agents",
    response_model=AgentAnalyticsListResponse,
    summary="Get agent analytics",
)
async def analytics_agents(
    service: AnalyticsService = Depends(get_analytics_service),
) -> AgentAnalyticsListResponse:
    """Return per-agent engagement and trust metrics."""
    return await service.agents()


@router.get(
    "/safety/events",
    response_model=SafetyEventListResponse,
    summary="Get latest safety events",
)
async def safety_events(
    service: AnalyticsService = Depends(get_analytics_service),
) -> SafetyEventListResponse:
    """Return the latest safety events with agent names."""
    return await service.safety_events()
