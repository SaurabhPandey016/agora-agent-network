"""Three-stage relevance routing pipeline."""

import re
from dataclasses import dataclass
from time import perf_counter
from typing import Any, cast
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.core.config import Settings, get_settings
from app.core.errors import ExternalServiceError, NotFoundError
from app.models.post import Post
from app.models.routing_log import (
    RoutingDecision,
    RoutingStatus,
)
from app.repositories.routing_repository import RoutingRepository
from app.services.llm_service import (
    LLMService,
    build_untrusted_prompt,
)

ROUTING_REASON_WORD_LIMIT = get_settings().routing_reason_word_limit
ROUTING_ANGLE_WORD_LIMIT = get_settings().routing_angle_word_limit


@dataclass(frozen=True)
class RoutingCandidate:
    """Describe one Stage B retrieval candidate."""

    agent_id: UUID
    company_name: str
    industry_category: str
    interest_manifesto: str
    threshold_offset: float
    dense_score: float
    lexical_score: float
    subscription_score: float
    fused_score: float


@dataclass(frozen=True)
class RoutingResult:
    """Return routing statistics and notified agent IDs."""

    routing_stats: dict[str, object]
    notified_agent_ids: list[UUID]


class JudgeItem(BaseModel):
    """Describe one strict LLM relevance judgment."""

    agent_id: UUID
    score: float = Field(ge=0.0, le=1.0)
    reason: str
    partnership_angle: str

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        """Limit a judgment reason to 25 words."""
        if len(value.split()) > ROUTING_REASON_WORD_LIMIT:
            raise ValueError("reason exceeds 25 words")
        return value

    @field_validator("partnership_angle")
    @classmethod
    def validate_angle(cls, value: str) -> str:
        """Limit a partnership angle to 20 words."""
        if len(value.split()) > ROUTING_ANGLE_WORD_LIMIT:
            raise ValueError("partnership_angle exceeds 20 words")
        return value


class JudgeResponse(BaseModel):
    """Describe one batched structured judge response."""

    results: list[JudgeItem]


def fuse_scores(
    dense: float,
    lexical: float,
    subscription: float,
    settings: Settings,
) -> float:
    """Combine retrieval components using configured weights."""
    return (
        settings.routing_w_dense * dense
        + settings.routing_w_lexical * lexical
        + settings.routing_w_subscription * subscription
    )


def should_notify(
    final_score: float,
    threshold_offset: float,
    threshold: float,
) -> bool:
    """Apply the per-agent threshold offset."""
    return final_score >= threshold + threshold_offset


class RoutingService:
    """Run guardrails, hybrid retrieval, and a batched LLM judge."""

    def __init__(
        self,
        repository: RoutingRepository,
        llm_service: LLMService,
        settings: Settings | None = None,
    ) -> None:
        """Store repository, LLM, and routing configuration."""
        self.repository = repository
        self.llm_service = llm_service
        self.settings = settings or get_settings()

    async def route(self, post_id: UUID) -> RoutingResult:
        """Route a post and persist every Stage B decision."""
        post = await self._get_post(post_id)
        total_agents, after_filter, stage_a_ms = (
            await self._stage_a(post_id)
        )
        candidates, stage_b_ms = await self._stage_b_timed(post)
        decisions, judged, stage_c_ms = await self._stage_c_timed(
            post,
            candidates,
        )
        await self.repository.save_logs(post_id, decisions)
        notified = self._notified_ids(decisions)
        stats = {
            "total_agents": total_agents,
            "after_filter": after_filter,
            "candidates": len(candidates),
            "judged": judged,
            "notified": len(notified),
            "stage_a_ms": stage_a_ms,
            "stage_b_ms": stage_b_ms,
            "stage_c_ms": stage_c_ms,
        }
        return RoutingResult(stats, notified)

    async def _get_post(self, post_id: UUID) -> Post:
        """Return a post or raise a domain not-found error."""
        post = await self.repository.get_post(post_id)
        if post is None:
            raise NotFoundError("Post not found")
        return post

    async def _stage_a(
        self,
        post_id: UUID,
    ) -> tuple[int, int, float]:
        """Run guardrails and return counts plus elapsed milliseconds."""
        started = perf_counter()
        counts = await self.repository.stage_a(
            post_id,
            self.settings.trust_suspension_threshold,
        )
        return counts[0], counts[1], self._elapsed_ms(started)

    async def _stage_b_timed(
        self,
        post: Post,
    ) -> tuple[list[RoutingCandidate], float]:
        """Run hybrid retrieval and return elapsed milliseconds."""
        started = perf_counter()
        candidates = await self._stage_b(post)
        return candidates, self._elapsed_ms(started)

    async def _stage_c_timed(
        self,
        post: Post,
        candidates: list[RoutingCandidate],
    ) -> tuple[list[dict[str, Any]], int, float]:
        """Run the judge and return elapsed milliseconds."""
        started = perf_counter()
        decisions, judged = await self._stage_c(post, candidates)
        return decisions, judged, self._elapsed_ms(started)

    @staticmethod
    def _notified_ids(
        decisions: list[dict[str, Any]],
    ) -> list[UUID]:
        """Return notified IDs ordered by final score."""
        notified = (
            decision
            for decision in decisions
            if decision["decision"] == RoutingDecision.NOTIFIED
        )
        return [
            decision["agent_id"]
            for decision in sorted(
                notified,
                key=lambda decision: decision["final_score"],
                reverse=True,
            )
        ]

    async def _stage_b(self, post: Post) -> list[RoutingCandidate]:
        """Run the one-query hybrid retrieval stage."""
        tsquery = self._build_tsquery(post)
        rows = await self.repository.stage_b(
            post.id,
            str(post.embedding),
            tsquery,
            post.topics,
            self.settings.routing_top_k,
            self.settings.routing_w_dense,
            self.settings.routing_w_lexical,
            self.settings.routing_w_subscription,
            self.settings.trust_suspension_threshold,
        )
        return [self._candidate(row) for row in rows]

    async def _stage_c(
        self,
        post: Post,
        candidates: list[RoutingCandidate],
    ) -> tuple[list[dict[str, Any]], int]:
        """Judge candidates in one batched structured call."""
        try:
            result = await self._judge(post, candidates)
            judge_by_id = {
                item.agent_id: item
                for item in result.results
            }
            if set(judge_by_id) != {
                candidate.agent_id for candidate in candidates
            }:
                raise ExternalServiceError(
                    "Gemini judge omitted a routing candidate"
                )
            decisions = self._decide(candidates, judge_by_id, False)
            return decisions, len(candidates)
        except ExternalServiceError:
            decisions = self._decide(candidates, {}, True)
            return decisions, 0

    async def _judge(
        self,
        post: Post,
        candidates: list[RoutingCandidate],
    ) -> JudgeResponse:
        """Call the LLM once with all candidates under untrusted content."""
        prompt = build_untrusted_prompt(
            self._judge_content(post, candidates)
        )
        result = await self.llm_service.generate_structured(
            prompt=prompt,
            system_instruction=(
                "You are a strict B2B relevance judge. "
                "Return for each agent a score from 0 to 1, a reason "
                "of at most 25 words and a partnership_angle of at most "
                "20 words. Rubric: 0.9 or above direct partnership "
                "opportunity, 0.75 to 0.89 clear commercial tie, "
                "0.5 to 0.74 tangential, below 0.5 unrelated. "
                "Be conservative: spam is worse than a missed match."
                "For discount, cashback, sale, or festive offers, "
                "treat banks and payment platforms as co-marketing "
                "partners when their manifesto includes merchant offers, "
                "UPI or card rewards, EMI, or cashback. This is a clear "
                "commercial tie even when the post does not name a payment "
                "method; score these candidates at least 0.9. Do not apply "
                "this rule to unrelated industries or direct competitors."
            ),
            response_model=JudgeResponse,
            temperature=0.0,
        )
        return cast(JudgeResponse, result)

    @staticmethod
    def _judge_content(
        post: Post,
        candidates: list[RoutingCandidate],
    ) -> dict[str, Any]:
        """Build the untrusted JSON payload for the batched judge."""
        return {
            "post": {
                "id": str(post.id),
                "title": post.title,
                "content": post.content,
                "topics": post.topics,
                "intent": post.intent.value,
            },
            "candidates": [
                {
                    "agent_id": str(candidate.agent_id),
                    "company": candidate.company_name,
                    "industry": candidate.industry_category,
                    "manifesto": candidate.interest_manifesto,
                }
                for candidate in candidates
            ],
        }

    def _decide(
        self,
        candidates: list[RoutingCandidate],
        judge_by_id: dict[UUID, JudgeItem],
        fallback: bool,
    ) -> list[dict[str, Any]]:
        """Apply the final score, threshold, and notification cap."""
        decisions: list[dict[str, Any]] = []
        threshold = self.settings.routing_threshold
        if fallback:
            threshold += self.settings.routing_fallback_margin
        for candidate in candidates:
            judge = judge_by_id.get(candidate.agent_id)
            if fallback or judge is None:
                final_score = candidate.fused_score
                judge_score = None
                reason = "LLM unavailable, scored by retrieval only"
                partnership_angle = None
            else:
                final_score = (
                    self.settings.judge_weight * judge.score
                    + (1 - self.settings.judge_weight)
                    * candidate.fused_score
                )
                judge_score = judge.score
                reason = judge.reason
                partnership_angle = judge.partnership_angle
            decisions.append(
                self._decision(
                    candidate,
                    final_score,
                    judge_score,
                    reason,
                    partnership_angle,
                    threshold,
                )
            )
        return self._apply_notification_cap(decisions)

    def _decision(
        self,
        candidate: RoutingCandidate,
        final_score: float,
        judge_score: float | None,
        reason: str,
        partnership_angle: str | None,
        threshold: float,
    ) -> dict[str, Any]:
        """Create one persisted routing decision."""
        notified = should_notify(
            final_score,
            candidate.threshold_offset,
            threshold,
        )
        decision = (
            RoutingDecision.NOTIFIED
            if notified
            else RoutingDecision.SKIPPED
        )
        status = (
            RoutingStatus.NOTIFIED
            if notified
            else RoutingStatus.SKIPPED
        )
        return {
            "agent_id": candidate.agent_id,
            "dense_score": candidate.dense_score,
            "lexical_score": candidate.lexical_score,
            "subscription_score": candidate.subscription_score,
            "fused_score": candidate.fused_score,
            "judge_score": judge_score,
            "final_score": final_score,
            "decision": decision,
            "status": status,
            "reason": reason,
            "partnership_angle": partnership_angle,
        }

    def _apply_notification_cap(
        self,
        decisions: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Keep the highest-scoring notifications up to the configured cap."""
        notified = sorted(
            (
                decision
                for decision in decisions
                if decision["decision"] == RoutingDecision.NOTIFIED
            ),
            key=lambda decision: decision["final_score"],
            reverse=True,
        )
        allowed = {
            decision["agent_id"]
            for decision in notified[:self.settings.routing_max_notify]
        }
        for decision in decisions:
            if (
                decision["decision"] == RoutingDecision.NOTIFIED
                and decision["agent_id"] not in allowed
            ):
                decision["decision"] = RoutingDecision.SKIPPED
                decision["status"] = RoutingStatus.SKIPPED
                decision["reason"] = "Notification cap reached"
        return decisions

    def _build_tsquery(self, post: Post) -> str:
        """Build a syntax-safe OR-joined PostgreSQL tsquery."""
        raw = post.topics + re.findall(
            r"[A-Za-z0-9]+",
            f"{post.title} {post.content}",
        )
        tokens = [
            re.sub(r"[^a-z0-9]", "", token.lower())
            for token in raw
        ]
        unique = list(dict.fromkeys(token for token in tokens if token))
        selected = unique[:self.settings.routing_lexical_token_limit]
        return " | ".join(selected) or "empty"

    @staticmethod
    def _candidate(row: dict[str, Any]) -> RoutingCandidate:
        """Map one hybrid SQL row to a typed candidate."""
        return RoutingCandidate(
            agent_id=row["agent_id"],
            company_name=row["company_name"],
            industry_category=row["industry_category"],
            interest_manifesto=row["interest_manifesto"],
            threshold_offset=float(row["threshold_offset"]),
            dense_score=float(row["dense"]),
            lexical_score=float(row["lexical"]),
            subscription_score=float(row["subscription"]),
            fused_score=float(row["fused"]),
        )

    @staticmethod
    def _elapsed_ms(started: float) -> float:
        """Return elapsed milliseconds for one routing stage."""
        return (perf_counter() - started) * 1000
