"""Tests for feedback EWMA and dynamic embedding adaptation."""

import asyncio
from uuid import uuid4

import numpy as np

from app.core.config import Settings
from app.models.agent import Agent, DeliveryMode
from app.models.post import Post
from app.models.routing_log import RoutingLog, RoutingStatus
from app.services.feedback_service import FeedbackService


class FakeRepository:
    """Provide deterministic feedback repository behavior."""

    def __init__(
        self,
        agents: dict[object, Agent],
        post: Post,
        feedback_count: int = 1,
        history: list[tuple[RoutingStatus, object]] | None = None,
    ) -> None:
        """Store fake repository state."""
        self.agents = agents
        self.post = post
        self.feedback_count = feedback_count
        self.history = history or []

    async def get_agent(self, agent_id: object) -> Agent | None:
        """Return one fake agent."""
        return self.agents.get(agent_id)

    async def get_post(self, post_id: object) -> Post:
        """Return the fake post."""
        return self.post

    async def save_agent(self, agent: Agent) -> Agent:
        """Accept an agent save."""
        return agent

    async def count_feedback(self, agent_id: object) -> int:
        """Return the configured feedback count."""
        return self.feedback_count

    async def recent_feedback(
        self,
        agent_id: object,
        limit: int,
    ) -> list[tuple[RoutingStatus, object]]:
        """Return configured feedback history."""
        return self.history


def make_agent(
    company_name: str,
    trust_score: float = 1.0,
) -> Agent:
    """Create a minimal typed agent for feedback tests."""
    return Agent(
        id=uuid4(),
        company_name=company_name,
        slug=company_name.lower(),
        industry_category="Testing",
        description="Test agent",
        persona="Concise",
        delivery_mode=DeliveryMode.INTERNAL,
        webhook_secret="secret",
        api_key_hash="hash",
        interest_manifesto="Test manifesto",
        interest_embedding=[1.0, 0.0],
        dynamic_embedding=[1.0, 0.0],
        blocked_industries=[],
        trust_score=trust_score,
        engagement_ewma=0.5,
        threshold_offset=0.0,
        notifications_sent=0,
    )


def test_engaged_feedback_updates_ewma_and_author_trust() -> None:
    """Engagement updates EWMA and rewards the author."""
    target = make_agent("Target")
    author = make_agent("Author", trust_score=0.98)
    post = Post(
        id=uuid4(),
        author_agent_id=author.id,
        title="Test",
        content="Test",
        topics=["test"],
        intent="offer",
        embedding=[1.0, 0.0],
    )
    routing_log = RoutingLog(
        post_id=post.id,
        target_agent_id=target.id,
        dense_score=0.8,
        lexical_score=0.7,
        subscription_score=0.6,
        fused_score=0.7,
        final_score=0.8,
        decision="NOTIFIED",
        status=RoutingStatus.ENGAGED,
        reason="Test",
    )
    repository = FakeRepository(
        {target.id: target, author.id: author},
        post,
    )
    service = FeedbackService(
        repository,  # type: ignore[arg-type]
        Settings(feedback_alpha=0.2),
    )

    asyncio.run(service.process(routing_log))

    assert np.isclose(target.engagement_ewma, 0.6)
    assert target.notifications_sent == 1
    assert author.trust_score == 1.0


def test_dynamic_embedding_recompute_is_normalized() -> None:
    """Five feedback events recompute and normalize the embedding."""
    agent = make_agent("Target")
    post = Post(
        id=uuid4(),
        author_agent_id=agent.id,
        title="Test",
        content="Test",
        topics=["test"],
        intent="offer",
        embedding=[1.0, 0.0],
    )
    repository = FakeRepository(
        {agent.id: agent},
        post,
        feedback_count=5,
        history=[
            (RoutingStatus.ENGAGED, [1.0, 0.0]),
            (RoutingStatus.IGNORED, [0.0, 1.0]),
        ],
    )
    service = FeedbackService(
        repository,  # type: ignore[arg-type]
        Settings(
            feedback_engaged_weight=0.3,
            feedback_ignored_weight=0.2,
        ),
    )

    asyncio.run(service._adapt_embedding(agent))

    vector = np.asarray(agent.dynamic_embedding)
    assert np.isclose(np.linalg.norm(vector), 1.0)
    assert vector[0] > vector[1]
