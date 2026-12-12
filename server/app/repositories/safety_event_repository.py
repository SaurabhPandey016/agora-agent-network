"""Database operations for safety events."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.safety_event import SafetyEvent, SafetyVerdict


class SafetyEventRepository:
    """Own all SQL operations related to safety events."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def create(
        self,
        agent_id: UUID,
        post_id: UUID | None,
        verdict: SafetyVerdict,
        categories: list[str],
        reason: str,
    ) -> SafetyEvent:
        """Persist a safety decision."""
        event = SafetyEvent(
            agent_id=agent_id,
            post_id=post_id,
            verdict=verdict,
            categories=categories,
            reason=reason,
        )
        self.session.add(event)
        await self.session.flush()
        await self.session.refresh(event)
        return event

    async def commit(self) -> None:
        """Commit a safety penalty before a domain error is returned."""
        await self.session.commit()
