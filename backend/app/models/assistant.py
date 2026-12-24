"""Conversations and the versioned memory of a venture."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import JSONVariant, UUIDType

# What a remembered item is about.
FACT_KINDS = (
    "fact",
    "objective",
    "decision",
    "evidence",
    "recommendation",
    "progress",
)

# Where a remembered item came from. Only "confirmed" and "user_provided" are things the
# user said or approved; the rest are never presented as the user's own facts.
#   confirmed       the user explicitly confirmed it
#   user_provided   the user stated it (in chat or through the memory screen)
#   retrieved       evidence fetched from a source (the source is recorded)
#   calculated      the output of a deterministic tool
#   ai_suggestion   proposed by the model
#   assumption      an unverified planning assumption
PROVENANCES = (
    "confirmed",
    "user_provided",
    "retrieved",
    "calculated",
    "ai_suggestion",
    "assumption",
)
USER_PROVENANCES = ("confirmed", "user_provided")
# The only provenances the language model is allowed to write.
MODEL_PROVENANCES = ("ai_suggestion", "assumption")


# The life of an assistant turn. A turn waits ("pending") for the single inference slot, runs,
# may wait for the person to approve something, and ends completed, failed, cancelled or
# interrupted (the server stopped under it).
RUN_STATUSES = (
    "pending",
    "running",
    "waiting_for_confirmation",
    "interrupted",
    "failed",
    "cancelled",
    "completed",
)

# Facts the assistant never changes on a plain statement: the person must say so explicitly
# or confirm the change.
IMPORTANT_FACT_KEYS = (
    "idea",
    "business_type",
    "budget_inr",
    "location",
    "target_customers",
    "timeline",
    "team",
    "objective",
)


class Conversation(Base):
    """A private conversation between one user and the assistant about one venture."""

    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_startup_user", "startup_id", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("startups.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(Text, nullable=False, default="New conversation")
    # Rolling summary of the messages up to `summarized_through`; replaces them in prompts.
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    summarized_through: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Topics (fact keys) the user chose to skip, so they are not asked again.
    skipped_topics: Mapped[list] = mapped_column(
        JSONVariant, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_conversation_seq", "conversation_id", "seq"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("conversations.id", ondelete="CASCADE")
    )
    # Position within the conversation, starting at 1.
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    # "user" or "assistant".
    role: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # "complete", "cancelled", "error" or "awaiting_approval".
    status: Mapped[str] = mapped_column(Text, nullable=False, default="complete")
    # Tool calls made for this message, their results and any pending approval.
    tool_calls: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Run(Base):
    """The durable record of one assistant turn: what was planned, each step and its outcome.

    It is written as the turn progresses (not at the end), so a crash leaves a visible
    "running" row that is marked interrupted at the next start."""

    __tablename__ = "assistant_runs"
    __table_args__ = (
        Index("ix_assistant_runs_conversation", "conversation_id", "started_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("conversations.id", ondelete="CASCADE")
    )
    user_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    assistant_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True
    )
    # One of RUN_STATUSES.
    status: Mapped[str] = mapped_column(Text, nullable=False, default="running")
    # Capabilities chosen for this turn and the tools they allow.
    plan: Mapped[dict] = mapped_column(JSONVariant, nullable=False, default=dict)
    # [{"name", "status", "detail", "at"}] in the order they happened.
    steps: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    # Checks that found something the user should know about.
    notes: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    # Tool calls that already ran, [{"key", "name", "record"}]; a resumed run reuses these
    # instead of running them again.
    calls: Mapped[list] = mapped_column(JSONVariant, nullable=False, default=list)
    # The interrupted run this one continues, if any.
    resumed_from: Mapped[uuid.UUID | None] = mapped_column(UUIDType, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class FactProposal(Base):
    """A change to something the user already told us, waiting for their decision.

    A plain statement that disagrees with a remembered fact is not written over it: it is
    held here until the person applies it or keeps the current value."""

    __tablename__ = "fact_proposals"
    __table_args__ = (
        Index("ix_fact_proposals_startup_status", "startup_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("startups.id", ondelete="CASCADE")
    )
    key: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_value: Mapped[str] = mapped_column(Text, nullable=False)
    # What the fact was when the proposal was made, to show both sides.
    current_value: Mapped[str] = mapped_column(Text, nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False)
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
    # "pending", "applied" or "dismissed".
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class VentureFact(Base):
    """One version of one remembered item. The current version has `is_current` set."""

    __tablename__ = "venture_facts"
    __table_args__ = (
        Index("ix_venture_facts_startup_key", "startup_id", "key"),
        # At most one current version per key; older versions stay as history.
        Index(
            "uq_venture_facts_current_key",
            "startup_id",
            "key",
            unique=True,
            sqlite_where=text("is_current"),
            postgresql_where=text("is_current"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUIDType, ForeignKey("startups.id", ondelete="CASCADE")
    )
    key: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False, default="fact")
    value: Mapped[str] = mapped_column(Text, nullable=False)
    provenance: Mapped[str] = mapped_column(Text, nullable=False)
    # Where it came from: a message id, a tool name or a source URL.
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The user's own words that support it, when it was extracted from chat.
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUIDType, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
