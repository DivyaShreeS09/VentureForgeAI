"""Saved working documents of a venture (finance, procurement, location searches) and the
cache of public map data."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import JSONVariant, UUIDType

DOCUMENT_KINDS = (
    "finance",
    "procurement",
    "location_search",
    "design_scene",
    "design_proposal",
    "design_software",
    "design_software_proposal",
    "design_product",
    "design_product_proposal",
    "execution",
    "execution_proposal",
    "readiness",
    "nature",
    "blueprint",
    "sources",
)


class VentureDocument(Base):
    """One saved version of a working document. Saving never overwrites: it adds version
    N+1, so earlier plans stay available and can be compared or restored."""

    __tablename__ = "venture_documents"
    __table_args__ = (
        UniqueConstraint("startup_id", "kind", "key", "version"),
        Index("ix_venture_documents_lookup", "startup_id", "kind", "key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("startups.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    # Distinguishes several documents of one kind (a saved search's name); "main" otherwise.
    key: Mapped[str] = mapped_column(Text, nullable=False, default="main")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    # The inputs the person entered. Results are recomputed from these, not stored as truth.
    data: Mapped[dict] = mapped_column(JSONVariant, nullable=False, default=dict)
    # A plain-text reading of the results when this version was saved.
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SourceCacheEntry(Base):
    """A response from a public data service (map, publications), kept so the same question is not
    asked twice.

    The key is a hash of the provider and the exact request. Nothing about the person or the
    venture is stored here, only public map data."""

    __tablename__ = "source_cache"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict] = mapped_column(JSONVariant, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
