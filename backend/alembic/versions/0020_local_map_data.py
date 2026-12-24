"""Imported OpenStreetMap extract: datasets, places and searchable names.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-13
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def _dataset_id(**kwargs) -> sa.Column:
    return sa.Column(
        "dataset_id",
        sa.Uuid(),
        sa.ForeignKey("geo_datasets.id", ondelete="CASCADE"),
        nullable=False,
        **kwargs,
    )


def upgrade() -> None:
    op.create_table(
        "geo_datasets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("licence", sa.Text(), nullable=False),
        sa.Column("attribution", sa.Text(), nullable=False),
        sa.Column("file_bytes", sa.BigInteger(), nullable=False),
        sa.Column("md5", sa.Text(), nullable=False),
        sa.Column("data_as_of", sa.Text()),
        sa.Column("boundary", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("place_count", sa.Integer(), nullable=False),
        sa.Column("name_count", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "geo_places",
        _dataset_id(primary_key=True),
        sa.Column("osm_ref", sa.Text(), primary_key=True),
        sa.Column("category", sa.Text(), primary_key=True),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("tags", postgresql.JSONB(), nullable=False),
    )
    op.execute(
        "CREATE INDEX ix_geo_places_point ON geo_places USING gist (point(lon, lat))"
    )
    op.create_table(
        "geo_names",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        _dataset_id(),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("name_key", sa.Text(), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("addresses", sa.Integer(), nullable=False),
    )
    op.create_index("ix_geo_names_lookup", "geo_names", ["dataset_id", "name_key"])


def downgrade() -> None:
    op.drop_table("geo_names")
    op.drop_table("geo_places")
    op.drop_table("geo_datasets")
