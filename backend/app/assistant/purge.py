"""Deleting assistant data. Explicit deletes because SQLite test databases do not enforce
ON DELETE CASCADE; PostgreSQL would cascade anyway."""

import uuid
from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.assistant import (
    Conversation,
    FactProposal,
    Message,
    Run,
    VentureFact,
)
from app.models.evidence import VentureEvidence
from app.models.workspace import VentureDocument


def _delete_conversations(db: Session, condition) -> None:
    ids = select(Conversation.id).where(condition)
    db.execute(delete(Run).where(Run.conversation_id.in_(ids)))
    db.execute(delete(Message).where(Message.conversation_id.in_(ids)))
    db.execute(delete(Conversation).where(condition))


def delete_conversation(db: Session, conversation_id: uuid.UUID) -> None:
    _delete_conversations(db, Conversation.id == conversation_id)


def purge_startups(db: Session, startup_ids: Iterable[uuid.UUID]) -> None:
    ids = list(startup_ids)
    if not ids:
        return
    _delete_conversations(db, Conversation.startup_id.in_(ids))
    db.execute(delete(VentureFact).where(VentureFact.startup_id.in_(ids)))
    db.execute(delete(FactProposal).where(FactProposal.startup_id.in_(ids)))
    db.execute(delete(VentureDocument).where(VentureDocument.startup_id.in_(ids)))
    db.execute(delete(VentureEvidence).where(VentureEvidence.startup_id.in_(ids)))


def purge_user(db: Session, user_id: uuid.UUID) -> None:
    """Conversations the user had, including in ventures owned by other people."""
    _delete_conversations(db, Conversation.user_id == user_id)
