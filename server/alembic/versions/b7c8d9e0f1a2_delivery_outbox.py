"""Add a transactional outbox for delivery jobs.

Revision ID: b7c8d9e0f1a2
Revises: a1b2c3d4e5f6
Create Date: 2026-12-13

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7c8d9e0f1a2"
down_revision: str | Sequence[str] | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Persist routing-to-delivery work in the routing transaction."""
    op.create_table(
        "delivery_outbox",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("post_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "target_agent_id",
            sa.Uuid(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "published_at",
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
            name="uq_delivery_outbox_post_target",
        ),
    )
    op.create_index(
        "ix_delivery_outbox_published_created",
        "delivery_outbox",
        ["published_at", "created_at"],
    )


def downgrade() -> None:
    """Remove outbox persistence when reverting the migration."""
    op.drop_index(
        "ix_delivery_outbox_published_created",
        table_name="delivery_outbox",
    )
    op.drop_table("delivery_outbox")
