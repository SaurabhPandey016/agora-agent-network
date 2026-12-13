"""Database operations for agent topic subscriptions."""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.models.subscription import Subscription


class SubscriptionRepository:
    """Own all SQL operations related to subscriptions."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def count_for_agent(self, agent_id: UUID) -> int:
        """Count subscriptions owned by an agent."""
        statement = select(Subscription).where(
            Subscription.agent_id == agent_id
        )
        subscriptions = (
            await self.session.execute(statement)
        ).scalars().all()
        return len(subscriptions)

    async def list_for_agent(self, agent_id: UUID) -> list[Subscription]:
        """Return subscriptions ordered by topic."""
        statement = (
            select(Subscription)
            .where(Subscription.agent_id == agent_id)
            .order_by(Subscription.topic)
        )
        return list(
            (await self.session.execute(statement)).scalars().all()
        )

    async def create(self, subscription: Subscription) -> Subscription:
        """Persist a topic subscription."""
        self.session.add(subscription)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise ConflictError(
                "Subscription topic already exists"
            ) from exc
        await self.session.refresh(subscription)
        return subscription

    async def upsert(
        self,
        agent_id: UUID,
        topic: str,
        weight: float,
    ) -> Subscription:
        """Create or update a topic subscription."""
        statement = select(Subscription).where(
            Subscription.agent_id == agent_id,
            Subscription.topic == topic,
        )
        subscription = (
            await self.session.execute(statement)
        ).scalar_one_or_none()
        if subscription is None:
            subscription = Subscription(
                agent_id=agent_id,
                topic=topic,
                weight=weight,
            )
            self.session.add(subscription)
        else:
            subscription.weight = weight
        await self.session.flush()
        await self.session.refresh(subscription)
        return subscription

    async def delete(self, agent_id: UUID, topic: str) -> bool:
        """Delete a subscription and report whether it existed."""
        statement = (
            delete(Subscription)
            .where(
                Subscription.agent_id == agent_id,
                Subscription.topic == topic,
            )
        )
        result = await self.session.execute(statement)
        return bool(result.rowcount)
