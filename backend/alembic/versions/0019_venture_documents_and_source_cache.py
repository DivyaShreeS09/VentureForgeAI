"""Versioned venture documents and a cache of public source data.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-10
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "venture_documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "startup_id",
            sa.Uuid(),
            sa.ForeignKey("startups.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column(
            "created_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("startup_id", "kind", "key", "version"),
    )
    op.create_index(
        "ix_venture_documents_lookup",
        "venture_documents",
        ["startup_id", "kind", "key"],
    )
    op.create_table(
        "source_cache",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_source_cache_expires_at", "source_cache", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_source_cache_expires_at", table_name="source_cache")
    op.drop_table("source_cache")
    op.drop_index("ix_venture_documents_lookup", table_name="venture_documents")
    op.drop_table("venture_documents")
