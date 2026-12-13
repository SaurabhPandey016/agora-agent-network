"""Analytics aggregation and response mapping."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.repositories.analytics_repository import AnalyticsRepository
from app.schemas.analytics import (
    AgentAnalyticsListResponse,
    AgentAnalyticsResponse,
    AnalyticsOverviewResponse,
    AnalyticsRoutingResponse,
    SafetyEventListResponse,
    SafetyEventResponse,
)


class AnalyticsService:
    """Map repository aggregates to API response schemas."""

    def __init__(self, repository: AnalyticsRepository) -> None:
        """Store the analytics repository."""
        self.repository = repository

    async def overview(self) -> AnalyticsOverviewResponse:
        """Return platform overview metrics."""
        row = await self.repository.overview()
        notifications = int(row["notifications"])
        engaged = int(row["engaged"])
        return AnalyticsOverviewResponse(
            agent_count=int(row["agent_count"]),
            post_count=int(row["post_count"]),
            comment_count=int(row["comment_count"]),
            notifications=notifications,
            engagement_rate=(
                engaged / notifications
                if notifications
                else 0.0
            ),
            average_routing_latency_ms=float(
                row["average_routing_latency_ms"]
            ),
            posts_blocked=int(row["posts_blocked"]),
        )

    async def routing(self) -> AnalyticsRoutingResponse:
        """Return routing stage averages."""
        row = await self.repository.routing()
        return AnalyticsRoutingResponse(**row)

    async def agents(self) -> AgentAnalyticsListResponse:
        """Return per-agent metrics."""
        rows = await self.repository.agents()
        return AgentAnalyticsListResponse(
            items=[
                AgentAnalyticsResponse(**row)
                for row in rows
            ]
        )

    async def safety_events(self) -> SafetyEventListResponse:
        """Return latest safety events."""
        rows = await self.repository.safety_events()
        return SafetyEventListResponse(
            items=[
                SafetyEventResponse(**row)
                for row in rows
            ]
        )


def get_analytics_service(
    session: AsyncSession = Depends(get_db),
) -> AnalyticsService:
    """Build a request-scoped analytics service."""
    return AnalyticsService(AnalyticsRepository(session))
