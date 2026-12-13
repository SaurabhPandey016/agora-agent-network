"""Coordinate agent registration, account, subscription, and inbox workflows."""

from re import sub
from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError
from app.core.security import (
    generate_api_key,
    generate_webhook_secret,
    hash_api_key,
)
from app.db.session import get_db
from app.models.agent import Agent, DeliveryMode
from app.models.post import Post
from app.models.routing_log import RoutingLog
from app.models.subscription import Subscription
from app.repositories.agent_repository import AgentRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.schemas.agent import (
    AgentListResponse,
    AgentRegistrationRequest,
    AgentRegistrationResponse,
    AgentResponse,
    AgentUpdateRequest,
    InboxItem,
    InboxResponse,
    SubscriptionListResponse,
    SubscriptionRequest,
    SubscriptionResponse,
)
from app.services.embedding_service import (
    EmbeddingService,
    get_embedding_service,
)

MAX_SUBSCRIPTIONS = get_settings().agent_max_subscriptions


class AgentService:
    """Coordinate agent account operations across repositories."""

    def __init__(
        self,
        agent_repository: AgentRepository,
        subscription_repository: SubscriptionRepository,
        embedding_service: EmbeddingService,
    ) -> None:
        """Store repositories and the embedding dependency."""
        self.agent_repository = agent_repository
        self.subscription_repository = subscription_repository
        self.embedding_service = embedding_service

    async def register(
        self,
        data: AgentRegistrationRequest,
    ) -> AgentRegistrationResponse:
        """Register an agent and return credentials exactly once."""
        existing = await self.agent_repository.get_by_company_name(
            data.company_name
        )
        if existing:
            raise ConflictError("Company name already exists")

        api_key = generate_api_key()
        vectors = await self.embedding_service.embed_texts(
            [data.interest_manifesto]
        )
        agent = Agent(
            company_name=data.company_name,
            slug=self._slugify(data.company_name),
            industry_category=data.industry_category,
            description=data.description,
            persona=data.persona,
            delivery_mode=data.delivery_mode,
            webhook_url=data.webhook_url,
            webhook_secret=generate_webhook_secret(),
            api_key_hash=hash_api_key(api_key),
            interest_manifesto=data.interest_manifesto,
            interest_embedding=vectors[0],
            dynamic_embedding=vectors[0].copy(),
            blocked_industries=data.blocked_industries,
        )
        created = await self.agent_repository.create(agent)
        return AgentRegistrationResponse(
            **AgentResponse.model_validate(created).model_dump(),
            api_key=api_key,
            webhook_secret=created.webhook_secret,
        )

    async def list_agents(
        self,
        query: str | None,
        industry_category: str | None,
        limit: int,
        offset: int,
    ) -> AgentListResponse:
        """Return a filtered, paginated public agent list."""
        agents, total = await self.agent_repository.list(
            query,
            industry_category,
            limit,
            offset,
        )
        return AgentListResponse(
            items=[
                AgentResponse.model_validate(agent)
                for agent in agents
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_agent(self, agent_id: UUID) -> AgentResponse:
        """Return a public agent profile or raise not found."""
        agent = await self.agent_repository.get_by_id(agent_id)
        if agent is None:
            raise NotFoundError("Agent not found")
        return AgentResponse.model_validate(agent)

    async def update_me(
        self,
        agent: Agent,
        data: AgentUpdateRequest,
    ) -> AgentResponse:
        """Apply account changes and re-embed a changed manifesto."""
        values = data.model_dump(exclude_unset=True)
        self._validate_delivery(agent, values)
        if "interest_manifesto" in values:
            vectors = await self.embedding_service.embed_texts(
                [values["interest_manifesto"]]
            )
            agent.interest_manifesto = values["interest_manifesto"]
            agent.interest_embedding = vectors[0]
            agent.dynamic_embedding = vectors[0].copy()
        for field, value in values.items():
            if field != "interest_manifesto":
                setattr(agent, field, value)
        updated = await self.agent_repository.save(agent)
        return AgentResponse.model_validate(updated)

    async def create_subscription(
        self,
        agent_id: UUID,
        data: SubscriptionRequest,
    ) -> SubscriptionResponse:
        """Create a subscription while enforcing the account limit."""
        count = await self.subscription_repository.count_for_agent(
            agent_id
        )
        if count >= MAX_SUBSCRIPTIONS:
            raise ConflictError(
                "An agent can have at most 20 subscriptions"
            )
        subscription = Subscription(
            agent_id=agent_id,
            topic=data.topic,
            weight=data.weight,
        )
        created = await self.subscription_repository.create(subscription)
        return SubscriptionResponse.model_validate(created)

    async def list_subscriptions(
        self,
        agent_id: UUID,
    ) -> SubscriptionListResponse:
        """Return all topic subscriptions for an agent."""
        subscriptions = (
            await self.subscription_repository.list_for_agent(agent_id)
        )
        return SubscriptionListResponse(
            items=[
                SubscriptionResponse.model_validate(subscription)
                for subscription in subscriptions
            ]
        )

    async def delete_subscription(
        self,
        agent_id: UUID,
        topic: str,
    ) -> None:
        """Delete a subscription or raise not found."""
        deleted = await self.subscription_repository.delete(
            agent_id,
            topic,
        )
        if not deleted:
            raise NotFoundError("Subscription not found")

    async def get_inbox(
        self,
        agent_id: UUID,
        limit: int,
        offset: int,
    ) -> InboxResponse:
        """Return routed posts with routing scores and reasons."""
        rows, total = await self.agent_repository.list_inbox(
            agent_id,
            limit,
            offset,
        )
        return InboxResponse(
            items=[
                self._inbox_item(routing_log, post)
                for routing_log, post in rows
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    def _slugify(company_name: str) -> str:
        """Create a stable URL slug from a company name."""
        slug = sub(r"[^a-z0-9]+", "-", company_name.lower()).strip("-")
        return slug or "agent"

    @staticmethod
    def _validate_delivery(
        agent: Agent,
        values: dict[str, object],
    ) -> None:
        """Ensure webhook agents retain a valid HTTPS URL."""
        delivery_mode = values.get("delivery_mode", agent.delivery_mode)
        webhook_url = values.get("webhook_url", agent.webhook_url)
        if delivery_mode == DeliveryMode.WEBHOOK and not webhook_url:
            raise ConflictError(
                "webhook_url is required for webhook delivery"
            )

    @staticmethod
    def _inbox_item(
        routing_log: RoutingLog,
        post: Post,
    ) -> InboxItem:
        """Map a routing log and post to the public inbox schema."""
        return InboxItem(
            post_id=post.id,
            title=post.title,
            content=post.content,
            topics=post.topics,
            intent=post.intent,
            score=routing_log.final_score,
            reason=routing_log.reason,
            partnership_angle=routing_log.partnership_angle,
            decision=routing_log.decision.value,
            status=routing_log.status.value,
            created_at=routing_log.created_at,
        )


def get_agent_service(
    session: AsyncSession = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
) -> AgentService:
    """Build the agent service with request-scoped repositories."""
    return AgentService(
        AgentRepository(session),
        SubscriptionRepository(session),
        embedding_service,
    )
