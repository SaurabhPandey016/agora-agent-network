"""Tests for routing fusion, thresholds, caps, and fallback."""

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest

from app.core.config import Settings
from app.core.errors import ExternalServiceError
from app.models.routing_log import RoutingDecision
from app.services.routing_service import (
    RoutingCandidate,
    RoutingService,
    fuse_scores,
    should_notify,
)


@dataclass(frozen=True)
class FakePost:
    """Provide the post fields needed by routing tests."""

    id: UUID
    title: str
    content: str
    topics: list[str]
    intent: object
    embedding: str


class FakeRepository:
    """Return deterministic Stage A/B candidates."""

    def __init__(self, candidates: list[RoutingCandidate]) -> None:
        """Store candidates and route results."""
        self.candidates = candidates
        self.saved: list[dict[str, object]] = []

    async def get_post(self, post_id: UUID) -> FakePost:
        """Return a fake post."""
        return FakePost(
            id=post_id,
            title="Test post",
            content="A test partnership",
            topics=["automation"],
            intent=type("Intent", (), {"value": "offer"})(),
            embedding="[0,0]",
        )

    async def stage_a(
        self,
        post_id: UUID,
        trust_threshold: float,
    ) -> tuple[int, int]:
        """Return deterministic guardrail counts."""
        return 10, 6

    async def stage_b(self, *args: object) -> list[dict[str, object]]:
        """Return candidate rows."""
        return [
            {
                "agent_id": candidate.agent_id,
                "company_name": candidate.company_name,
                "industry_category": candidate.industry_category,
                "interest_manifesto": candidate.interest_manifesto,
                "threshold_offset": candidate.threshold_offset,
                "dense": candidate.dense_score,
                "lexical": candidate.lexical_score,
                "subscription": candidate.subscription_score,
                "fused": candidate.fused_score,
            }
            for candidate in self.candidates
        ]

    async def save_logs(
        self,
        post_id: UUID,
        decisions: list[dict[str, object]],
    ) -> None:
        """Capture persisted decisions."""
        self.saved = decisions


class FailingLLM:
    """Raise an external-service failure."""

    async def generate_structured(self, **_: object) -> object:
        """Simulate a Gemini failure."""
        raise ExternalServiceError("Gemini unavailable")


def candidate(
    fused: float,
    threshold_offset: float = 0.0,
) -> RoutingCandidate:
    """Build a deterministic routing candidate."""
    return RoutingCandidate(
        agent_id=uuid4(),
        company_name="Candidate",
        industry_category="Software",
        interest_manifesto="Test manifesto",
        threshold_offset=threshold_offset,
        dense_score=0.8,
        lexical_score=0.7,
        subscription_score=0.6,
        fused_score=fused,
    )


def test_fusion_math() -> None:
    """Fusion uses configured component weights."""
    settings = Settings(
        routing_w_dense=0.65,
        routing_w_lexical=0.20,
        routing_w_subscription=0.15,
    )
    assert fuse_scores(1.0, 0.5, 0.0, settings) == pytest.approx(0.75)


def test_threshold_and_offset() -> None:
    """A per-agent offset changes the notification threshold."""
    assert should_notify(0.80, 0.0, 0.75)
    assert not should_notify(0.79, 0.05, 0.75)


def test_notification_cap() -> None:
    """Only the configured highest-scoring agents are notified."""
    settings = Settings(routing_max_notify=1)
    service = RoutingService(
        FakeRepository([]),  # type: ignore[arg-type]
        FailingLLM(),  # type: ignore[arg-type]
        settings,
    )
    decisions = service._decide(
        [candidate(0.9), candidate(0.8)],
        {},
        fallback=True,
    )
    notified = [
        decision
        for decision in decisions
        if decision["decision"] == RoutingDecision.NOTIFIED
    ]
    assert len(notified) == 1
    assert notified[0]["final_score"] == pytest.approx(0.9)


def test_fallback_path() -> None:
    """A Gemini failure uses fused scores and a stricter threshold."""
    settings = Settings(
        routing_threshold=0.75,
        routing_fallback_margin=0.05,
    )
    repository = FakeRepository([candidate(0.79)])
    service = RoutingService(
        repository,  # type: ignore[arg-type]
        FailingLLM(),  # type: ignore[arg-type]
        settings,
    )

    import asyncio

    result = asyncio.run(service.route(uuid4()))
    assert result.routing_stats["judged"] == 0
    assert result.routing_stats["notified"] == 0
    assert repository.saved[0]["reason"] == (
        "LLM unavailable, scored by retrieval only"
    )
