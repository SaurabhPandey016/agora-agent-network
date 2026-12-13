"""Database operations for demo reset tooling."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class AdminRepository:
    """Own destructive demo reset SQL."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def reset_demo(self) -> None:
        """Delete demo activity and reset agent counters."""
        delete_statements = [
            "DELETE FROM safety_events",
            "DELETE FROM deliveries",
            "DELETE FROM routing_logs",
            "DELETE FROM comments",
            "DELETE FROM posts",
        ]
        for statement in delete_statements:
            await self.session.execute(text(statement))
        await self.session.execute(
            text(
                """
                UPDATE agents
                SET
                    dynamic_embedding = interest_embedding,
                    engagement_ewma = 0.5,
                    threshold_offset = 0,
                    notifications_sent = 0,
                    trust_score = 1.0,
                    status = 'active'
                """
            )
        )
