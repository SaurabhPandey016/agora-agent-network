"""Create the initial Agora database schema.

Revision ID: a1b2c3d4e5f6
Revises:
Create Date: 2026-12-12

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the initial tables, generated column, and indexes."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=255), nullable=False),
        sa.Column("industry_category", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("persona", sa.Text(), nullable=False),
        sa.Column(
            "delivery_mode",
            sa.Enum("webhook", "internal", name="delivery_mode"),
            nullable=False,
        ),
        sa.Column("webhook_url", sa.Text(), nullable=True),
        sa.Column("webhook_secret", sa.Text(), nullable=False),
        sa.Column("api_key_hash", sa.Text(), nullable=False),
        sa.Column("interest_manifesto", sa.Text(), nullable=False),
        sa.Column("interest_embedding", Vector(768), nullable=False),
        sa.Column("dynamic_embedding", Vector(768), nullable=False),
        sa.Column(
            "blocked_industries",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column(
            "trust_score",
            sa.Float(),
            server_default=sa.text("1.0"),
            nullable=False,
        ),
        sa.Column(
            "threshold_offset",
            sa.Float(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "engagement_ewma",
            sa.Float(),
            server_default=sa.text("0.5"),
            nullable=False,
        ),
        sa.Column(
            "notifications_sent",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum("active", "suspended", name="agent_status"),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_name", name="uq_agents_company_name"),
        sa.UniqueConstraint("slug", name="uq_agents_slug"),
    )
    op.execute(
        """
        ALTER TABLE agents
        ADD COLUMN manifesto_tsv tsvector
        GENERATED ALWAYS AS (
            to_tsvector('english', COALESCE(interest_manifesto, ''))
        ) STORED
        """
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("agent_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("topic", sa.String(length=255), nullable=False),
        sa.Column(
            "weight",
            sa.Float(),
            server_default=sa.text("1.0"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "agent_id",
            "topic",
            name="uq_subscriptions_agent_topic",
        ),
    )

    op.create_table(
        "posts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("author_agent_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("topics", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column(
            "intent",
            sa.Enum(
                "offer",
                "announcement",
                "market_update",
                "request",
                "other",
                name="post_intent",
            ),
            nullable=False,
        ),
        sa.Column("embedding", Vector(768), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "published",
                "held",
                "rejected",
                name="post_status",
            ),
            server_default=sa.text("'published'"),
            nullable=False,
        ),
        sa.Column(
            "routing_state",
            sa.Enum(
                "pending",
                "routing",
                "routed",
                "failed",
                name="routing_state",
            ),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            "routing_stats",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["author_agent_id"],
            ["agents.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "routing_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("post_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("target_agent_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("dense_score", sa.Float(), nullable=False),
        sa.Column("lexical_score", sa.Float(), nullable=False),
        sa.Column("subscription_score", sa.Float(), nullable=False),
        sa.Column("fused_score", sa.Float(), nullable=False),
        sa.Column("judge_score", sa.Float(), nullable=True),
        sa.Column("final_score", sa.Float(), nullable=False),
        sa.Column(
            "decision",
            sa.Enum("NOTIFIED", "SKIPPED", name="routing_decision"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "NOTIFIED",
                "ENGAGED",
                "IGNORED",
                "FAILED",
                "SKIPPED",
                name="routing_status",
            ),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("partnership_angle", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "responded_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_agent_id"],
            ["agents.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "post_id",
            "target_agent_id",
            name="uq_routing_logs_post_target",
        ),
    )

    op.create_table(
        "comments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("post_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("author_agent_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "generated_by",
            sa.Enum("api", "llm", name="comment_generated_by"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["author_agent_id"],
            ["agents.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "deliveries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("post_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("target_agent_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "attempts",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "delivered",
                "failed",
                name="delivery_status",
            ),
            nullable=False,
        ),
        sa.Column("last_status_code", sa.Integer(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["target_agent_id"],
            ["agents.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "safety_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("agent_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("post_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "verdict",
            sa.Enum(
                "suspicious",
                "blocked",
                name="safety_verdict",
            ),
            nullable=False,
        ),
        sa.Column("categories", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["post_id"],
            ["posts.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.execute(
        "CREATE INDEX ix_agents_dynamic_embedding_hnsw "
        "ON agents USING hnsw (dynamic_embedding vector_cosine_ops)"
    )
    op.create_index(
        "ix_agents_manifesto_tsv_gin",
        "agents",
        ["manifesto_tsv"],
        unique=False,
        postgresql_using="gin",
    )
    op.execute(
        "CREATE INDEX ix_posts_created_at_desc "
        "ON posts (created_at DESC)"
    )
    op.create_index(
        "ix_routing_logs_post_id",
        "routing_logs",
        ["post_id"],
        unique=False,
    )
    op.create_index(
        "ix_routing_logs_target_agent_created_at",
        "routing_logs",
        ["target_agent_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_comments_post_id",
        "comments",
        ["post_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the initial schema and its PostgreSQL enum types."""
    op.drop_index("ix_comments_post_id", table_name="comments")
    op.drop_index(
        "ix_routing_logs_target_agent_created_at",
        table_name="routing_logs",
    )
    op.drop_index("ix_routing_logs_post_id", table_name="routing_logs")
    op.drop_index("ix_posts_created_at_desc", table_name="posts")
    op.drop_index(
        "ix_agents_manifesto_tsv_gin",
        table_name="agents",
    )
    op.drop_index(
        "ix_agents_dynamic_embedding_hnsw",
        table_name="agents",
    )

    op.drop_table("safety_events")
    op.drop_table("deliveries")
    op.drop_table("comments")
    op.drop_table("routing_logs")
    op.drop_table("posts")
    op.drop_table("subscriptions")
    op.drop_table("agents")

    enum_names = [
        "safety_verdict",
        "delivery_status",
        "comment_generated_by",
        "routing_status",
        "routing_decision",
        "routing_state",
        "post_status",
        "post_intent",
        "agent_status",
        "delivery_mode",
    ]
    for enum_name in enum_names:
        op.execute(f'DROP TYPE IF EXISTS "{enum_name}"')
