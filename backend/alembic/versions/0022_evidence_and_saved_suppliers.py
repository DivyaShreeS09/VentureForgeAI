"""Evidence files, saved suppliers, acted-on feedback and founder-approved review packs.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-16
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def _text(name, default=""):
    return sa.Column(name, sa.Text(), nullable=False, server_default=default)


def _ref(name, target, ondelete="CASCADE", **kwargs):
    return sa.Column(
        name, sa.Uuid(), sa.ForeignKey(target, ondelete=ondelete), **kwargs
    )


def upgrade() -> None:
    op.create_table(
        "venture_evidence",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _ref("startup_id", "startups.id", nullable=False),
        _ref("uploaded_by", "users.id", ondelete="SET NULL"),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        _text("description"),
        _text("source"),
        sa.Column("dated", sa.Date()),
        _text("record", "venture"),
        _text("record_ref"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_venture_evidence_startup_id", "venture_evidence", ["startup_id"]
    )
    op.create_table(
        "network_saved_suppliers",
        _ref("user_id", "users.id", nullable=False),
        _ref("listing_id", "network_listings.id", nullable=False),
        _text("note"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "listing_id"),
    )
    op.add_column(
        "network_feedback", sa.Column("acted_on_at", sa.DateTime(timezone=True))
    )
    op.add_column(
        "network_listings",
        sa.Column(
            "review_pack", postgresql.JSONB(), nullable=False, server_default="{}"
        ),
    )


def downgrade() -> None:
    op.drop_column("network_listings", "review_pack")
    op.drop_column("network_feedback", "acted_on_at")
    op.drop_table("network_saved_suppliers")
    op.drop_table("venture_evidence")
