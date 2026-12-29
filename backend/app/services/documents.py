"""Versioned working documents of a venture. Saving adds a version; nothing is overwritten."""

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.workspace import VentureDocument
from app.services.auth_service import utcnow


class NewerVersion(Exception):
    """Someone saved after this change was started, so saving it would hide their work."""

    def __init__(self, version: int) -> None:
        super().__init__(f"version {version} is newer")
        self.version = version


def current(
    db: Session, startup_id: uuid.UUID, kind: str, key: str = "main"
) -> VentureDocument | None:
    return db.scalars(
        select(VentureDocument)
        .where(
            VentureDocument.startup_id == startup_id,
            VentureDocument.kind == kind,
            VentureDocument.key == key,
        )
        .order_by(VentureDocument.version.desc())
        .limit(1)
    ).first()


def history(
    db: Session, startup_id: uuid.UUID, kind: str, key: str = "main"
) -> list[VentureDocument]:
    return list(
        db.scalars(
            select(VentureDocument)
            .where(
                VentureDocument.startup_id == startup_id,
                VentureDocument.kind == kind,
                VentureDocument.key == key,
            )
            .order_by(VentureDocument.version.desc())
        )
    )


# What an answer about the venture is read from; versions of the Blueprint only copy it.
_RECORDS = (
    "finance",
    "procurement",
    "execution",
    "design_scene",
    "design_product",
    "design_software",
)


def last_saved(db: Session, startup_id: uuid.UUID) -> datetime | None:
    return db.scalar(
        select(func.max(VentureDocument.created_at)).where(
            VentureDocument.startup_id == startup_id, VentureDocument.kind.in_(_RECORDS)
        )
    )


def keys(db: Session, startup_id: uuid.UUID, kind: str) -> list[str]:
    """The keys that have a saved document of this kind, in alphabetical order."""
    return list(
        db.scalars(
            select(VentureDocument.key)
            .where(
                VentureDocument.startup_id == startup_id, VentureDocument.kind == kind
            )
            .group_by(VentureDocument.key)
            .order_by(VentureDocument.key)
        )
    )


def save(
    db: Session,
    startup_id: uuid.UUID,
    kind: str,
    data: dict,
    summary: str,
    user_id: uuid.UUID | None,
    key: str = "main",
    base: int | None = None,
) -> VentureDocument:
    """Add the next version. Two saves at the same moment can pick the same number; the
    unique constraint refuses the second, which then simply takes the following one.
    With `base`, the version the change was made from, anything newer raises instead."""
    for attempt in range(3):
        latest = db.scalar(
            select(func.max(VentureDocument.version)).where(
                VentureDocument.startup_id == startup_id,
                VentureDocument.kind == kind,
                VentureDocument.key == key,
            )
        )
        if base is not None and base != (latest or 0):
            raise NewerVersion(latest or 0)
        document = VentureDocument(
            startup_id=startup_id,
            kind=kind,
            key=key,
            version=(latest or 0) + 1,
            data=data,
            summary=summary,
            created_by=user_id,
            created_at=utcnow(),
        )
        db.add(document)
        try:
            db.commit()
            return document
        except IntegrityError:
            db.rollback()
            if attempt == 2:
                raise
    raise AssertionError("unreachable")
