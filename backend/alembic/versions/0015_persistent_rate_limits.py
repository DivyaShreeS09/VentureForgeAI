"""Rate-limit events stored in PostgreSQL.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-09
"""

from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "rate_limit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("rule", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_rate_limit_rule_key_time",
        "rate_limit_events",
        ["rule", "key", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("rate_limit_events")
