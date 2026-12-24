"""Map data imported from an OpenStreetMap extract, so searches inside the covered region need
no network. Only places in the app's categories, place names and postal codes are kept."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import JSONVariant, UUIDType

# On PostgreSQL, migration 0020 also builds a GiST index on point(lon, lat).
SPATIAL_INDEX = "ix_geo_places_point"


class GeoDataset(Base):
    """One imported extract. Searches use only the `active` one of each provider, so a
    half-finished or failed import is never visible."""

    __tablename__ = "geo_datasets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    provider: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="openstreetmap"
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    licence: Mapped[str] = mapped_column(Text, nullable=False)
    attribution: Mapped[str] = mapped_column(Text, nullable=False)
    file_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    md5: Mapped[str] = mapped_column(Text, nullable=False)
    # When OpenStreetMap's data in the extract was last updated (from the file header).
    data_as_of: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The covered boundary: a list of [is_hole, [[lon, lat], ...]] rings.
    boundary: Mapped[list] = mapped_column(JSONVariant, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)  # importing | active
    place_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    name_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class GeoPlace(Base):
    """A mapped place in one category (a place in two categories has two rows)."""

    __tablename__ = "geo_places"

    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType,
        ForeignKey("geo_datasets.id", ondelete="CASCADE"),
        primary_key=True,
    )
    osm_ref: Mapped[str] = mapped_column(
        Text, primary_key=True
    )  # "node/1", "overture/…"
    category: Mapped[str] = mapped_column(Text, primary_key=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    tags: Mapped[dict] = mapped_column(JSONVariant, nullable=False)


class GeoName(Base):
    """A searchable street, locality, town or postal code and its position."""

    __tablename__ = "geo_names"
    __table_args__ = (Index("ix_geo_names_lookup", "dataset_id", "name_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("geo_datasets.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)  # city, street, postcode…
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_key: Mapped[str] = mapped_column(Text, nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    # For a postal code: how many mapped addresses its position is averaged from.
    addresses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
