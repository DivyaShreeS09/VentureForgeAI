"""Which source a map dataset came from, so two can be active side by side.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "geo_datasets",
        sa.Column(
            "provider", sa.Text(), nullable=False, server_default="openstreetmap"
        ),
    )


def downgrade() -> None:
    op.execute("DELETE FROM geo_datasets WHERE provider <> 'openstreetmap'")
    op.drop_column("geo_datasets", "provider")
