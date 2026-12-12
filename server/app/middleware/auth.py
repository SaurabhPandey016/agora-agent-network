"""Authentication dependencies for API keys and administrative tokens."""

from fastapi import Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AuthError
from app.core.security import hash_api_key, verify_admin_token
from app.db.session import get_db
from app.models.agent import Agent, AgentStatus
from app.repositories.agent_repository import AgentRepository


async def get_current_agent(
    api_key: str | None = Header(default=None, alias="X-API-Key"),
    session: AsyncSession = Depends(get_db),
) -> Agent:
    """Resolve an active agent from the supplied API key."""
    if not api_key:
        raise AuthError("X-API-Key header is required")
    repository = AgentRepository(session)
    agent = await repository.get_by_api_key_hash(
        hash_api_key(api_key)
    )
    if agent is None:
        raise AuthError("Invalid API key")
    if agent.status != AgentStatus.ACTIVE:
        raise AuthError("Agent account is suspended")
    return agent


def require_admin(
    admin_token: str | None = Header(
        default=None,
        alias="X-Admin-Token",
    ),
) -> None:
    """Require the configured administrative token."""
    expected = get_settings().admin_token
    if not verify_admin_token(admin_token, expected):
        raise AuthError("Invalid administrative token")
