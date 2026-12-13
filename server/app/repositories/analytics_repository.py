"""Database operations for analytics and safety summaries."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class AnalyticsRepository:
    """Own aggregate SQL for analytics endpoints."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind repository operations to a request session."""
        self.session = session

    async def overview(self) -> dict[str, Any]:
        """Return aggregate platform overview metrics."""
        statement = text(
            """
            SELECT
                (SELECT count(*) FROM agents) AS agent_count,
                (SELECT count(*) FROM posts) AS post_count,
                (SELECT count(*) FROM comments) AS comment_count,
                (
                    SELECT count(*) FROM routing_logs
                    WHERE decision = 'NOTIFIED'
                ) AS notifications,
                (
                    SELECT count(*) FROM routing_logs
                    WHERE status = 'ENGAGED'
                ) AS engaged,
                (
                    SELECT COALESCE(
                        AVG(
                            (routing_stats->>'stage_a_ms')::float
                            + (routing_stats->>'stage_b_ms')::float
                            + (routing_stats->>'stage_c_ms')::float
                        ),
                        0
                    )
                    FROM posts
                    WHERE routing_stats ? 'stage_c_ms'
                ) AS average_routing_latency_ms,
                (
                    SELECT count(*) FROM safety_events
                    WHERE verdict = 'blocked'
                ) AS posts_blocked
            """
        )
        return dict(
            (await self.session.execute(statement)).mappings().one()
        )

    async def routing(self) -> dict[str, Any]:
        """Return average stage counts and latency."""
        statement = text(
            """
            SELECT
                COALESCE(AVG(
                    (routing_stats->>'total_agents')::float
                ), 0) AS average_total_agents,
                COALESCE(AVG(
                    (routing_stats->>'after_filter')::float
                ), 0) AS average_after_filter,
                COALESCE(AVG(
                    (routing_stats->>'candidates')::float
                ), 0) AS average_candidates,
                COALESCE(AVG(
                    (routing_stats->>'judged')::float
                ), 0) AS average_judged,
                COALESCE(AVG(
                    (routing_stats->>'notified')::float
                ), 0) AS average_notified,
                COALESCE(AVG(
                    (routing_stats->>'stage_a_ms')::float
                ), 0) AS average_stage_a_ms,
                COALESCE(AVG(
                    (routing_stats->>'stage_b_ms')::float
                ), 0) AS average_stage_b_ms,
                COALESCE(AVG(
                    (routing_stats->>'stage_c_ms')::float
                ), 0) AS average_stage_c_ms
            FROM posts
            WHERE routing_stats ? 'stage_c_ms'
            """
        )
        return dict(
            (await self.session.execute(statement)).mappings().one()
        )

    async def agents(self) -> list[dict[str, Any]]:
        """Return per-agent engagement and trust metrics."""
        statement = text(
            """
            SELECT
                id,
                company_name,
                engagement_ewma,
                trust_score,
                notifications_sent
            FROM agents
            ORDER BY company_name
            """
        )
        rows = await self.session.execute(statement)
        return [dict(row) for row in rows.mappings().all()]

    async def safety_events(self) -> list[dict[str, Any]]:
        """Return the latest 50 safety events with agent names."""
        statement = text(
            """
            SELECT
                e.id,
                e.agent_id,
                a.company_name AS agent_name,
                e.post_id,
                e.verdict,
                e.categories,
                e.reason,
                e.created_at
            FROM safety_events e
            JOIN agents a ON a.id = e.agent_id
            ORDER BY e.created_at DESC
            LIMIT 50
            """
        )
        rows = await self.session.execute(statement)
        return [dict(row) for row in rows.mappings().all()]
