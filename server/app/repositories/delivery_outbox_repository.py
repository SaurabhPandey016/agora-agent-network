"""Own SQL operations for durable delivery publication."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.delivery_outbox import DeliveryOutbox


class DeliveryOutboxRepository:
    """Load locked outbox rows and mark successfully published jobs."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind outbox operations to the active database transaction."""
        self.session = session

    async def get_pending(self, limit: int) -> list[DeliveryOutbox]:
        """Lock a bounded batch so concurrent dispatchers do not race."""
        statement = (
            select(DeliveryOutbox)
            .where(DeliveryOutbox.published_at.is_(None))
            .order_by(
                DeliveryOutbox.created_at,
                DeliveryOutbox.id,
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    def mark_published(self, entry: DeliveryOutbox) -> None:
        """Record publication after Redis accepts the stable delivery ID."""
        entry.published_at = datetime.now(timezone.utc)
