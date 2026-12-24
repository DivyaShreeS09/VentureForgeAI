"""Evidence files a venture keeps: private documents and images with where they came from."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, LargeBinary, Text
from sqlalchemy.orm import Mapped, deferred, mapped_column

from app.database.session import Base
from app.database.types import UUIDType


class VentureEvidence(Base):
    """The bytes live in this table, not in a folder a web server could expose. They are
    loaded only when someone with access downloads the file."""

    __tablename__ = "venture_evidence"

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("startups.id", ondelete="CASCADE"), index=True
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    media_type: Mapped[str] = mapped_column(Text, nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[bytes] = deferred(mapped_column(LargeBinary, nullable=False))
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Where it came from, in the person's words, and the date on the document itself.
    source: Mapped[str] = mapped_column(Text, nullable=False, default="")
    dated: Mapped[date | None] = mapped_column(Date, nullable=True)
    # The workspace it supports, and which entry there: a readiness level or an execution id.
    record: Mapped[str] = mapped_column(Text, nullable=False, default="venture")
    record_ref: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


__all__ = ["VentureEvidence"]
