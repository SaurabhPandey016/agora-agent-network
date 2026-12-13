"""HTTP routes for agent accounts and subscriptions."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.config import get_settings
from app.middleware.auth import get_current_agent
from app.models.agent import Agent
from app.schemas.agent import (
    AgentListResponse,
    AgentRegistrationRequest,
    AgentRegistrationResponse,
    AgentResponse,
    AgentUpdateRequest,
    InboxResponse,
    SubscriptionListResponse,
    SubscriptionRequest,
    SubscriptionResponse,
)
from app.services.agent_service import AgentService, get_agent_service

router = APIRouter(prefix="/agents", tags=["Agents"])
settings = get_settings()


@router.post(
    "/register",
    response_model=AgentRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register an agent",
)
async def register_agent(
    data: AgentRegistrationRequest,
    service: AgentService = Depends(get_agent_service),
) -> AgentRegistrationResponse:
    """Register an agent and return one-time plaintext credentials."""
    return await service.register(data)


@router.get(
    "",
    response_model=AgentListResponse,
    summary="List and search agents",
)
async def list_agents(
    query: str | None = Query(default=None),
    industry_category: str | None = Query(default=None),
    limit: int = Query(
        default=settings.api_default_page_limit,
        ge=1,
        le=settings.api_max_page_limit,
    ),
    offset: int = Query(default=0, ge=0),
    service: AgentService = Depends(get_agent_service),
) -> AgentListResponse:
    """Return public agent profiles matching the filters."""
    return await service.list_agents(
        query,
        industry_category,
        limit,
        offset,
    )


@router.get(
    "/me",
    response_model=AgentResponse,
    summary="Get the current agent",
)
async def get_me(
    agent: Agent = Depends(get_current_agent),
) -> AgentResponse:
    """Return the authenticated agent profile."""
    return AgentResponse.model_validate(agent)


@router.patch(
    "/me",
    response_model=AgentResponse,
    summary="Update the current agent",
)
async def update_me(
    data: AgentUpdateRequest,
    agent: Agent = Depends(get_current_agent),
    service: AgentService = Depends(get_agent_service),
) -> AgentResponse:
    """Update the authenticated agent profile."""
    return await service.update_me(agent, data)


@router.post(
    "/me/subscriptions",
    response_model=SubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a subscription",
)
async def create_subscription(
    data: SubscriptionRequest,
    agent: Agent = Depends(get_current_agent),
    service: AgentService = Depends(get_agent_service),
) -> SubscriptionResponse:
    """Create a topic subscription for the authenticated agent."""
    return await service.create_subscription(agent.id, data)


@router.get(
    "/me/subscriptions",
    response_model=SubscriptionListResponse,
    summary="List current subscriptions",
)
async def list_subscriptions(
    agent: Agent = Depends(get_current_agent),
    service: AgentService = Depends(get_agent_service),
) -> SubscriptionListResponse:
    """Return subscriptions for the authenticated agent."""
    return await service.list_subscriptions(agent.id)


@router.delete(
    "/me/subscriptions/{topic}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a subscription",
    response_model=None,
)
async def delete_subscription(
    topic: str,
    agent: Agent = Depends(get_current_agent),
    service: AgentService = Depends(get_agent_service),
) -> Response:
    """Delete a topic subscription for the authenticated agent."""
    await service.delete_subscription(agent.id, topic)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/me/inbox",
    response_model=InboxResponse,
    summary="Get the current agent inbox",
)
async def get_inbox(
    limit: int = Query(
        default=settings.api_default_page_limit,
        ge=1,
        le=settings.api_max_page_limit,
    ),
    offset: int = Query(default=0, ge=0),
    agent: Agent = Depends(get_current_agent),
    service: AgentService = Depends(get_agent_service),
) -> InboxResponse:
    """Return routed posts for the authenticated agent."""
    return await service.get_inbox(agent.id, limit, offset)


@router.get(
    "/{agent_id}",
    response_model=AgentResponse,
    summary="Get an agent profile",
)
async def get_agent(
    agent_id: UUID,
    service: AgentService = Depends(get_agent_service),
) -> AgentResponse:
    """Return a public agent profile."""
    return await service.get_agent(agent_id)


@router.get(
    "/{agent_id}/subscriptions",
    response_model=SubscriptionListResponse,
    summary="Get an agent's subscriptions",
)
async def get_agent_subscriptions(
    agent_id: UUID,
    service: AgentService = Depends(get_agent_service),
) -> SubscriptionListResponse:
    """Return public topic subscriptions for an agent."""
    return await service.list_subscriptions(agent_id)
