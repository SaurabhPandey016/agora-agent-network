"""Apply engagement feedback to agent adaptation and trust."""

import numpy as np

from app.core.config import Settings, get_settings
from app.models.agent import Agent
from app.models.routing_log import RoutingLog, RoutingStatus
from app.repositories.feedback_repository import FeedbackRepository


class FeedbackService:
    """Update EWMA, threshold offset, dynamic embedding, and trust."""

    def __init__(
        self,
        repository: FeedbackRepository,
        settings: Settings | None = None,
    ) -> None:
        """Store feedback repository and adaptation settings."""
        self.repository = repository
        self.settings = settings or get_settings()

    async def process(self, routing_log: RoutingLog) -> None:
        """Apply one ENGAGED or IGNORED routing outcome."""
        if routing_log.status not in {
            RoutingStatus.ENGAGED,
            RoutingStatus.IGNORED,
        }:
            return
        agent = await self.repository.get_agent(
            routing_log.target_agent_id
        )
        if agent is None:
            return
        agent.notifications_sent += 1
        outcome = (
            1.0
            if routing_log.status == RoutingStatus.ENGAGED
            else 0.0
        )
        agent.engagement_ewma = (
            self.settings.feedback_alpha * outcome
            + (1.0 - self.settings.feedback_alpha)
            * agent.engagement_ewma
        )
        self._adapt_threshold(agent)
        await self._increase_author_trust(routing_log)
        await self.repository.save_agent(agent)
        await self._adapt_embedding(agent)

    def _adapt_threshold(self, agent: Agent) -> None:
        """Raise threshold for low engagement and lower it for high."""
        if (
            agent.notifications_sent
            >= self.settings.feedback_min_notifications
            and agent.engagement_ewma < self.settings.feedback_low_ewma
        ):
            agent.threshold_offset = min(
                self.settings.feedback_threshold_max,
                agent.threshold_offset
                + self.settings.feedback_threshold_raise,
            )
        elif agent.engagement_ewma > self.settings.feedback_high_ewma:
            agent.threshold_offset = max(
                self.settings.feedback_threshold_min,
                agent.threshold_offset
                - self.settings.feedback_threshold_lower,
            )

    async def _increase_author_trust(
        self,
        routing_log: RoutingLog,
    ) -> None:
        """Reward the author of a post that produced engagement."""
        if routing_log.status != RoutingStatus.ENGAGED:
            return
        post = await self.repository.get_post(routing_log.post_id)
        if post is None:
            return
        author = await self.repository.get_agent(post.author_agent_id)
        if author is None:
            return
        author.trust_score = min(
            self.settings.feedback_author_trust_max,
            author.trust_score
            + self.settings.feedback_author_trust_gain,
        )
        await self.repository.save_agent(author)

    async def _adapt_embedding(self, agent: Agent) -> None:
        """Recompute dynamic embedding after every five events."""
        count = await self.repository.count_feedback(agent.id)
        if count % self.settings.feedback_recompute_every != 0:
            return
        history = await self.repository.recent_feedback(
            agent.id,
            self.settings.feedback_history_limit,
        )
        engaged = [
            self._parse_vector(vector)
            for status, vector in history
            if status == RoutingStatus.ENGAGED
        ]
        ignored = [
            self._parse_vector(vector)
            for status, vector in history
            if status == RoutingStatus.IGNORED
        ]
        interest = self._parse_vector(agent.interest_embedding)
        combined = np.asarray(interest, dtype=np.float64)
        if engaged:
            combined += (
                self.settings.feedback_engaged_weight
                * np.mean(engaged, axis=0)
            )
        if ignored:
            combined -= (
                self.settings.feedback_ignored_weight
                * np.mean(ignored, axis=0)
            )
        norm = float(np.linalg.norm(combined))
        if norm > 0.0:
            combined /= norm
        agent.dynamic_embedding = combined.tolist()
        await self.repository.save_agent(agent)

    @staticmethod
    def _parse_vector(value: object) -> list[float]:
        """Convert pgvector text or a numeric sequence to floats."""
        if isinstance(value, str):
            return np.fromstring(
                value.strip("[]"),
                sep=",",
                dtype=np.float64,
            ).tolist()
        return np.asarray(value, dtype=np.float64).tolist()
