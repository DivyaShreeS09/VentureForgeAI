import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import JSONVariant, UUIDType

# Access levels a venture owner can grant. The owner is implicit (Startup.owner_id).
MEMBER_ACCESS = ("viewer", "editor")


class Startup(Base):
    __tablename__ = "startups"
    __table_args__ = (Index("ix_startups_owner_id", "owner_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    # Null only for rows created before accounts existed; nobody can open those.
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # Raw 0/1/2 funding-readiness dimension answers submitted by the user (see
    # app.ml.funding_readiness.DIMENSIONS for the schema of this payload).
    funding_answers: Mapped[dict] = mapped_column(
        JSONVariant, nullable=False, default=dict
    )
    company_metrics: Mapped[dict] = mapped_column(
        JSONVariant, nullable=False, default=dict
    )
    revenue_assumptions: Mapped[dict] = mapped_column(
        JSONVariant, nullable=False, default=dict
    )
    market_evidence: Mapped[dict] = mapped_column(
        JSONVariant, nullable=False, default=dict
    )
    customer_rfm: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VentureMember(Base):
    """Permission-controlled sharing of one venture with another account."""

    __tablename__ = "venture_members"
    __table_args__ = (
        UniqueConstraint("startup_id", "user_id", name="uq_venture_member"),
        Index("ix_venture_members_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("startups.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="CASCADE")
    )
    access: Mapped[str] = mapped_column(Text, nullable=False)
    granted_by: Mapped[uuid.UUID] = mapped_column(UUIDType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
