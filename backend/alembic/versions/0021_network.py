"""Network: profiles, listings, requests, messages, blocks, reports and mentor feedback.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-15
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

JSON = postgresql.JSONB()


def _id():
    return sa.Column("id", sa.Uuid(), primary_key=True)


def _user(name, **kwargs):
    return sa.Column(
        name, sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), **kwargs
    )


def _text(name, default=""):
    return sa.Column(name, sa.Text(), nullable=False, server_default=default)


def _when(name, nullable=False):
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _list(name):
    return sa.Column(name, JSON, nullable=False, server_default="[]")


def upgrade() -> None:
    op.create_table(
        "network_profiles",
        _user("user_id", primary_key=True),
        _text("headline"),
        _text("bio"),
        _list("skills"),
        _list("expertise"),
        _list("interests"),
        _list("industries"),
        _text("availability"),
        _text("location"),
        _text("objectives"),
        _text("experience"),
        _list("publications"),
        sa.Column("listed", sa.Boolean(), nullable=False, server_default="false"),
        _when("updated_at"),
    )
    op.create_table(
        "network_listings",
        _id(),
        _user("owner_id", nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        _text("summary"),
        _list("industries"),
        _list("skills"),
        _text("location"),
        sa.Column("details", JSON, nullable=False, server_default="{}"),
        sa.Column(
            "startup_id",
            sa.Uuid(),
            sa.ForeignKey("startups.id", ondelete="SET NULL"),
        ),
        _text("status", "active"),
        sa.Column("demo", sa.Boolean(), nullable=False, server_default="false"),
        _when("created_at"),
        _when("updated_at"),
    )
    op.create_index("ix_network_listings_kind", "network_listings", ["kind", "status"])
    op.create_table(
        "network_requests",
        _id(),
        sa.Column("kind", sa.Text(), nullable=False),
        _user("sender_id", nullable=False),
        _user("recipient_id", nullable=False),
        sa.Column(
            "listing_id",
            sa.Uuid(),
            sa.ForeignKey("network_listings.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "startup_id",
            sa.Uuid(),
            sa.ForeignKey("startups.id", ondelete="SET NULL"),
        ),
        sa.Column("subject", sa.Text(), nullable=False),
        _text("message"),
        sa.Column("payload", JSON, nullable=False, server_default="{}"),
        _text("status", "pending"),
        _when("created_at"),
        _when("updated_at"),
    )
    op.create_index(
        "ix_network_requests_people",
        "network_requests",
        ["sender_id", "recipient_id"],
    )
    op.create_table(
        "network_messages",
        _id(),
        sa.Column(
            "request_id",
            sa.Uuid(),
            sa.ForeignKey("network_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        _user("sender_id", nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        _when("created_at"),
        _when("read_at", nullable=True),
    )
    op.create_index(
        "ix_network_messages_request_id", "network_messages", ["request_id"]
    )
    op.create_table(
        "network_blocks",
        _user("blocker_id", nullable=False),
        _user("blocked_id", nullable=False),
        _when("created_at"),
        sa.PrimaryKeyConstraint("blocker_id", "blocked_id"),
    )
    op.create_table(
        "network_reports",
        _id(),
        _user("reporter_id", nullable=False),
        sa.Column("target_type", sa.Text(), nullable=False),
        sa.Column("target_id", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        _text("status", "open"),
        _when("created_at"),
    )
    op.create_table(
        "network_feedback",
        _id(),
        sa.Column(
            "request_id",
            sa.Uuid(),
            sa.ForeignKey("network_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        _user("author_id", nullable=False),
        _text("strengths"),
        _text("concerns"),
        _text("next_steps"),
        _when("created_at"),
    )
    op.create_index(
        "ix_network_feedback_request_id", "network_feedback", ["request_id"]
    )


def downgrade() -> None:
    for table in (
        "network_feedback",
        "network_reports",
        "network_blocks",
        "network_messages",
        "network_requests",
        "network_listings",
        "network_profiles",
    ):
        op.drop_table(table)
