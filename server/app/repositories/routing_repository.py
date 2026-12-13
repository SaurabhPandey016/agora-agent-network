"""Database operations for the routing pipeline."""

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.delivery_outbox import DeliveryOutbox
from app.models.post import Post, RoutingState
from app.models.routing_log import RoutingLog

STAGE_A_SQL = text(
    """
    WITH post_data AS (
        SELECT p.id, p.author_agent_id, author.industry_category
        FROM posts p
        JOIN agents author ON author.id = p.author_agent_id
        WHERE p.id = :post_id
    ),
    guardrails AS (
        SELECT
            a.id,
            a.status,
            a.trust_score,
            a.blocked_industries,
            p.author_agent_id,
            p.industry_category
        FROM post_data p
        CROSS JOIN agents a
    )
    SELECT
        (SELECT count(*) FROM agents) AS total_agents,
        count(*) FILTER (
            WHERE status = 'active'
            AND trust_score >= :trust_threshold
            AND id <> author_agent_id
            AND NOT (
                industry_category = ANY(blocked_industries)
            )
        ) AS after_filter
    FROM guardrails
    """
)

STAGE_B_SQL = text(
    """
    WITH filtered AS (
        SELECT
            a.id AS agent_id,
            a.company_name,
            a.industry_category,
            a.interest_manifesto,
            a.threshold_offset,
            1 - (
                a.dynamic_embedding
                <=> CAST(:post_embedding AS vector(768))
            ) AS dense,
            LEAST(
                GREATEST(
                    ts_rank_cd(
                        a.manifesto_tsv,
                        to_tsquery('english', :tsquery)
                    ),
                    0
                ),
                1
            ) AS lexical,
            COALESCE(
                (
                    SELECT SUM(s.weight)
                    FROM subscriptions s
                    WHERE s.agent_id = a.id
                    AND s.topic = ANY(CAST(:topics AS text[]))
                ),
                0
            ) AS subscription_raw
        FROM agents a
        JOIN posts p ON p.id = :post_id
        JOIN agents author ON author.id = p.author_agent_id
        WHERE a.status = 'active'
        AND a.id <> p.author_agent_id
        AND a.trust_score >= :trust_threshold
        AND NOT (
            author.industry_category = ANY(a.blocked_industries)
        )
    ),
    normalized AS (
        SELECT
            *,
            subscription_raw
            / GREATEST(MAX(subscription_raw) OVER (), 1.0)
            AS subscription
        FROM filtered
    ),
    scored AS (
        SELECT
            *,
            :dense_weight * dense
            + :lexical_weight * lexical
            + :subscription_weight * subscription AS fused
        FROM normalized
    )
    SELECT
        agent_id,
        company_name,
        industry_category,
        interest_manifesto,
        threshold_offset,
        dense,
        lexical,
        subscription,
        fused
    FROM scored
    ORDER BY fused DESC
    LIMIT :top_k
    """
)


class RoutingRepository:
    """Own SQL and persistence operations used by routing."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def get_post(self, post_id: UUID) -> Post | None:
        """Return a post by primary key."""
        return await self.session.get(Post, post_id)

    async def stage_a(
        self,
        post_id: UUID,
        trust_threshold: float,
    ) -> tuple[int, int]:
        """Count all agents and agents surviving guardrails."""
        row = (
            await self.session.execute(
                STAGE_A_SQL,
                {
                    "post_id": post_id,
                    "trust_threshold": trust_threshold,
                },
            )
        ).mappings().one()
        return int(row["total_agents"]), int(row["after_filter"])

    async def stage_b(
        self,
        post_id: UUID,
        post_embedding: str,
        tsquery: str,
        topics: list[str],
        top_k: int,
        dense_weight: float,
        lexical_weight: float,
        subscription_weight: float,
        trust_threshold: float,
    ) -> list[dict[str, Any]]:
        """Run the one-query hybrid retrieval stage."""
        params = {
            "post_id": post_id,
            "post_embedding": post_embedding,
            "tsquery": tsquery,
            "topics": topics,
            "top_k": top_k,
            "dense_weight": dense_weight,
            "lexical_weight": lexical_weight,
            "subscription_weight": subscription_weight,
            "trust_threshold": trust_threshold,
        }
        rows = await self.session.execute(STAGE_B_SQL, params)
        return [dict(row) for row in rows.mappings().all()]

    async def save_logs(
        self,
        post_id: UUID,
        decisions: list[dict[str, Any]],
    ) -> None:
        """Persist one routing log for every Stage B candidate."""
        for decision in decisions:
            self.session.add(
                RoutingLog(
                    post_id=post_id,
                    target_agent_id=decision["agent_id"],
                    dense_score=decision["dense_score"],
                    lexical_score=decision["lexical_score"],
                    subscription_score=decision["subscription_score"],
                    fused_score=decision["fused_score"],
                    judge_score=decision["judge_score"],
                    final_score=decision["final_score"],
                    decision=decision["decision"],
                    status=decision["status"],
                    reason=decision["reason"],
                    partnership_angle=decision["partnership_angle"],
                )
            )
        await self.session.flush()

    async def enqueue_delivery_jobs(
        self,
        post_id: UUID,
        agent_ids: list[UUID],
    ) -> None:
        """Persist delivery intentions in the same commit as routing logs."""
        for agent_id in agent_ids:
            self.session.add(
                DeliveryOutbox(
                    post_id=post_id,
                    target_agent_id=agent_id,
                )
            )
        await self.session.flush()

    async def set_routing_state(
        self,
        post: Post,
        state: RoutingState,
    ) -> None:
        """Set the asynchronous routing state on a post."""
        post.routing_state = state
        await self.session.flush()

    async def save_routing_stats(
        self,
        post: Post,
        stats: dict[str, object],
    ) -> None:
        """Store routing statistics on the post."""
        post.routing_stats = stats
        await self.session.flush()
