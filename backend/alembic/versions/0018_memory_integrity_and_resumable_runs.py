"""Pending fact changes, and checkpoints for resumable assistant runs.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fact_proposals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "startup_id",
            sa.Uuid(),
            sa.ForeignKey("startups.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("proposed_value", sa.Text(), nullable=False),
        sa.Column("current_value", sa.Text(), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column(
            "created_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_fact_proposals_startup_status",
        "fact_proposals",
        ["startup_id", "status"],
    )
    op.add_column(
        "assistant_runs",
        sa.Column(
            "calls",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column("assistant_runs", sa.Column("resumed_from", sa.Uuid(), nullable=True))
    # Run statuses were renamed to the shared vocabulary before any release used them.
    for old, new in (
        ("complete", "completed"),
        ("error", "failed"),
        ("awaiting_approval", "waiting_for_confirmation"),
    ):
        op.execute(
            sa.text(
                "UPDATE assistant_runs SET status = :new WHERE status = :old"
            ).bindparams(new=new, old=old)
        )


def downgrade() -> None:
    for new, old in (
        ("completed", "complete"),
        ("failed", "error"),
        ("waiting_for_confirmation", "awaiting_approval"),
        ("pending", "running"),
    ):
        op.execute(
            sa.text(
                "UPDATE assistant_runs SET status = :old WHERE status = :new"
            ).bindparams(new=new, old=old)
        )
    op.drop_column("assistant_runs", "resumed_from")
    op.drop_column("assistant_runs", "calls")
    op.drop_table("fact_proposals")
