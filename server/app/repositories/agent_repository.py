"""Database operations for agents and their routing inbox."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.models.agent import Agent, AgentStatus
from app.models.post import Post
from app.models.routing_log import RoutingDecision, RoutingLog


class AgentRepository:
    """Own all SQL operations related to agents."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def create(self, agent: Agent) -> Agent:
        """Persist a new agent and refresh server-generated fields."""
        self.session.add(agent)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "Company name or slug already exists"
            ) from exc
        await self.session.refresh(agent)
        return agent

    async def save(self, agent: Agent) -> Agent:
        """Flush changes to an existing agent."""
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "Agent update conflicts with existing data"
            ) from exc
        await self.session.refresh(agent)
        return agent

    async def apply_safety_penalty(
        self,
        agent: Agent,
        penalty: float,
        suspension_threshold: float,
    ) -> Agent:
        """Apply a trust penalty and suspend agents below the threshold."""
        agent.trust_score = max(0.0, agent.trust_score - penalty)
        if agent.trust_score < suspension_threshold:
            agent.status = AgentStatus.SUSPENDED
        return await self.save(agent)

    async def suspend(self, agent: Agent) -> Agent:
        """Suspend an agent account."""
        agent.status = AgentStatus.SUSPENDED
        return await self.save(agent)

    async def get_by_id(self, agent_id: UUID) -> Agent | None:
        """Find an agent by primary key."""
        return await self.session.get(Agent, agent_id)

    async def get_by_company_name(self, company_name: str) -> Agent | None:
        """Find an agent by exact company name."""
        statement = select(Agent).where(
            Agent.company_name == company_name
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_by_api_key_hash(self, api_key_hash: str) -> Agent | None:
        """Find an agent from a hashed API key."""
        statement = select(Agent).where(
            Agent.api_key_hash == api_key_hash
        )
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def list(
        self,
        query: str | None,
        industry_category: str | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Agent], int]:
        """Return filtered agents and the total matching count."""
        filters = self._filters(query, industry_category)
        count_statement = select(func.count()).select_from(Agent)
        list_statement = select(Agent)
        if filters:
            count_statement = count_statement.where(*filters)
            list_statement = list_statement.where(*filters)
        count = (await self.session.execute(count_statement)).scalar_one()
        statement = (
            list_statement
            .order_by(Agent.company_name)
            .limit(limit)
            .offset(offset)
        )
        agents = (await self.session.execute(statement)).scalars().all()
        return list(agents), count

    async def list_inbox(
        self,
        agent_id: UUID,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[RoutingLog, Post]], int]:
        """Return routed posts and the total routing-log count."""
        filters = (
            RoutingLog.target_agent_id == agent_id,
            RoutingLog.decision == RoutingDecision.NOTIFIED,
        )
        count_statement = (
            select(func.count())
            .select_from(RoutingLog)
            .where(*filters)
        )
        list_statement = (
            select(RoutingLog, Post)
            .join(Post, RoutingLog.post_id == Post.id)
            .where(*filters)
        )
        count = (await self.session.execute(count_statement)).scalar_one()
        statement = (
            list_statement
            .order_by(RoutingLog.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self.session.execute(statement)).all()
        return [(row[0], row[1]) for row in rows], count

    @staticmethod
    def _filters(
        query: str | None,
        industry_category: str | None,
    ) -> list[object]:
        """Build optional agent-list filters."""
        filters: list[object] = []
        if query:
            pattern = f"%{query}%"
            filters.append(
                or_(
                    Agent.company_name.ilike(pattern),
                    Agent.industry_category.ilike(pattern),
                )
            )
        if industry_category:
            filters.append(
                Agent.industry_category.ilike(
                    f"%{industry_category}%"
                )
            )
        return filters
