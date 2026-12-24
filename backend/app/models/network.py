"""People, listings, requests and messages for collaboration, mentorship, research, supplier
quotations and investor interest. Everything here is typed in by users: nothing is verified."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    PrimaryKeyConstraint,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import JSONVariant, UUIDType


def _user_id(nullable: bool = False, **kwargs):
    return mapped_column(
        UUIDType,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=nullable,
        **kwargs,
    )


class NetworkProfile(Base):
    __tablename__ = "network_profiles"

    user_id: Mapped[uuid.UUID] = _user_id(primary_key=True)
    headline: Mapped[str] = mapped_column(Text, nullable=False, default="")
    bio: Mapped[str] = mapped_column(Text, nullable=False, default="")
    skills: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    expertise: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    interests: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    industries: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    availability: Mapped[str] = mapped_column(Text, nullable=False, default="")
    location: Mapped[str] = mapped_column(Text, nullable=False, default="")
    objectives: Mapped[str] = mapped_column(Text, nullable=False, default="")
    experience: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Publication references the person typed in: [{"title", "url", "year"}].
    publications: Mapped[list] = mapped_column(
        JSONVariant, nullable=False, default=list
    )
    # Only a profile its owner chose to list can be found by others.
    listed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NetworkListing(Base):
    __tablename__ = "network_listings"
    __table_args__ = (Index("ix_network_listings_kind", "kind", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    owner_id: Mapped[uuid.UUID] = _user_id()
    # collaboration | research | supplier | venture_summary
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    industries: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    skills: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    location: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Kind-specific fields the owner typed in (specifications, price notes, stage...).
    details: Mapped[dict] = mapped_column(JSONVariant, nullable=False, default=dict)
    startup_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("startups.id", ondelete="SET NULL"), nullable=True
    )
    # What the founder approved for investors whose interest they accept: a snapshot of the
    # finance plan and the ids of chosen evidence files.
    review_pack: Mapped[dict] = mapped_column(JSONVariant, nullable=False, default=dict)
    # active | archived | removed (by a moderator)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active")
    demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NetworkSavedSupplier(Base):
    """A supplier listing someone keeps for later, with a private note."""

    __tablename__ = "network_saved_suppliers"
    __table_args__ = (PrimaryKeyConstraint("user_id", "listing_id"),)

    user_id: Mapped[uuid.UUID] = _user_id()
    listing_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("network_listings.id", ondelete="CASCADE")
    )
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NetworkRequest(Base):
    __tablename__ = "network_requests"
    __table_args__ = (Index("ix_network_requests_people", "sender_id", "recipient_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    # collaboration | mentorship | quotation | research | interest
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    sender_id: Mapped[uuid.UUID] = _user_id()
    recipient_id: Mapped[uuid.UUID] = _user_id()
    listing_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("network_listings.id", ondelete="SET NULL"), nullable=True
    )
    startup_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("startups.id", ondelete="SET NULL"), nullable=True
    )
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Quotation details (item, quantity) and the supplier's response.
    payload: Mapped[dict] = mapped_column(JSONVariant, nullable=False, default=dict)
    # pending | quoted | accepted | declined | withdrawn
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NetworkMessage(Base):
    __tablename__ = "network_messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("network_requests.id", ondelete="CASCADE"), index=True
    )
    sender_id: Mapped[uuid.UUID] = _user_id()
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class NetworkBlock(Base):
    __tablename__ = "network_blocks"
    __table_args__ = (PrimaryKeyConstraint("blocker_id", "blocked_id"),)

    blocker_id: Mapped[uuid.UUID] = _user_id()
    blocked_id: Mapped[uuid.UUID] = _user_id()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NetworkReport(Base):
    __tablename__ = "network_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    reporter_id: Mapped[uuid.UUID] = _user_id()
    # listing | user | message
    target_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_id: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    # open | actioned | dismissed
    status: Mapped[str] = mapped_column(Text, nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NetworkFeedback(Base):
    """A mentor's structured review of a venture they were given access to."""

    __tablename__ = "network_feedback"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("network_requests.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[uuid.UUID] = _user_id()
    strengths: Mapped[str] = mapped_column(Text, nullable=False, default="")
    concerns: Mapped[str] = mapped_column(Text, nullable=False, default="")
    next_steps: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Set when the person who asked says they acted on it.
    acted_on_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


__all__ = [
    "NetworkBlock",
    "NetworkFeedback",
    "NetworkListing",
    "NetworkMessage",
    "NetworkProfile",
    "NetworkReport",
    "NetworkRequest",
    "NetworkSavedSupplier",
]
