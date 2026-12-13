"""Mark seeded demo agents and their existing posts for scoped reset.

Revision ID: c9d0e1f2a3b4
Revises: b7c8d9e0f1a2
Create Date: 2026-12-13

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c9d0e1f2a3b4"
down_revision: str | Sequence[str] | None = "b7c8d9e0f1a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Scope demo reset to seeded agents and admin-published demo posts."""
    op.add_column(
        "agents",
        sa.Column(
            "is_demo",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.add_column(
        "posts",
        sa.Column(
            "is_demo",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.execute(
        sa.text(
            """
            UPDATE agents
            SET is_demo = TRUE
            WHERE company_name IN (
                'Swiggy',
                'Flipkart',
                'PhonePe',
                'HDFC Bank',
                'Bajaj Auto',
                'MakeMyTrip',
                'Airtel',
                'Zomato'
            )
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE posts
            SET is_demo = TRUE
            WHERE author_agent_id IN (
                SELECT id FROM agents WHERE is_demo IS TRUE
            )
            """
        )
    )


def downgrade() -> None:
    """Remove demo markers when reverting this migration."""
    op.drop_column("posts", "is_demo")
    op.drop_column("agents", "is_demo")
