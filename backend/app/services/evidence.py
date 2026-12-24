"""Private evidence files of a venture. What a file is gets decided from its contents, never
from its name or the browser's word, and nothing uploaded is ever opened or run here."""

import hashlib
import io
import re
import uuid
import zipfile
from datetime import date
from typing import Literal

from fastapi import HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis.execution import COLLECTIONS, Execution
from app.core.config import settings
from app.models.evidence import VentureEvidence
from app.models.user import User
from app.services import documents, rate_limit
from app.services.auth_service import audit, utcnow

Record = Literal[
    "venture", "finance", "procurement", "location", "research", "readiness", "design",
    "execution",
]  # fmt: skip
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# media type -> file endings it may carry
ALLOWED = {
    "application/pdf": ("pdf",),
    "image/png": ("png",),
    "image/jpeg": ("jpg", "jpeg"),
    "image/webp": ("webp",),
    WORD: ("docx",),
    EXCEL: ("xlsx",),
    "text/plain": ("txt", "md"),
    "text/csv": ("csv",),
}
KINDS_TEXT = "PDF, PNG, JPEG, WebP, Word (.docx), Excel (.xlsx), text or CSV"


class Details(BaseModel):
    description: str = Field(default="", max_length=500)
    source: str = Field(default="", max_length=300)
    dated: date | None = None
    record: Record = "venture"
    record_ref: str = Field(default="", max_length=40)


def _fail(code: int, text: str):
    raise HTTPException(code, text)


def clean_name(raw: str) -> str:
    """The last part of the name, without control or path characters."""
    name = re.split(r"[\\/]", raw)[-1]
    name = re.sub(r'[\x00-\x1f\x7f"<>|:*?]', "", name).strip(". ")
    stem, dot, ending = name.rpartition(".")
    return f"{stem[:100]}{dot}{ending[:10]}"


def _office(content: bytes) -> str | None:
    """Word or Excel, judged by the parts inside. Files that carry macros are refused."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, ValueError, NotImplementedError):
        return None
    if "[Content_Types].xml" not in names:
        return None
    if any(n.casefold().endswith("vbaproject.bin") for n in names):
        _fail(422, "This file contains macros. Save it without them and try again.")
    if "word/document.xml" in names:
        return WORD
    return EXCEL if "xl/workbook.xml" in names else None


def detect(filename: str, content: bytes) -> str:
    """The media type shown by the contents, if it is allowed and the name agrees with it."""
    ending = filename.rpartition(".")[2].casefold()
    found = None
    if content.startswith(b"%PDF-"):
        found = "application/pdf"
    elif content.startswith(b"\x89PNG\r\n\x1a\n"):
        found = "image/png"
    elif content.startswith(b"\xff\xd8\xff"):
        found = "image/jpeg"
    elif content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        found = "image/webp"
    elif content.startswith(b"PK\x03\x04"):
        found = _office(content)
    elif ending in ("txt", "md", "csv") and b"\x00" not in content:
        try:
            content.decode("utf-8")
            found = "text/csv" if ending == "csv" else "text/plain"
        except UnicodeDecodeError:
            pass
    if found is None or ending not in ALLOWED[found]:
        _fail(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"This file's contents and name must be one of: {KINDS_TEXT}.",
        )
    return found


def view(item: VentureEvidence, uploader: str | None = None) -> dict:
    return {
        "id": str(item.id),
        "filename": item.filename,
        "media_type": item.media_type,
        "size": item.size,
        "sha256": item.sha256,
        "description": item.description,
        "source": item.source,
        "dated": item.dated,
        "record": item.record,
        "record_ref": item.record_ref,
        "uploaded_by": uploader,
        "uploaded_by_id": str(item.uploaded_by) if item.uploaded_by else None,
        "created_at": item.created_at,
    }


def listing(db: Session, startup_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(VentureEvidence, User.display_name)
        .outerjoin(User, User.id == VentureEvidence.uploaded_by)
        .where(VentureEvidence.startup_id == startup_id)
        .order_by(VentureEvidence.created_at.desc())
    )
    return [view(item, name) for item, name in rows]


def find(db: Session, startup_id: uuid.UUID, evidence_id: uuid.UUID) -> VentureEvidence:
    item = db.get(VentureEvidence, evidence_id)
    if item is None or item.startup_id != startup_id:
        _fail(status.HTTP_404_NOT_FOUND, "Evidence not found")
    return item


def add(
    db: Session, startup_id: uuid.UUID, user: User, filename: str, content: bytes
) -> dict:
    name = clean_name(filename)
    if not content:
        _fail(422, "The file is empty.")
    rate_limit.ensure_room(db)
    media_type = detect(name, content)
    used = db.scalar(
        select(func.coalesce(func.sum(VentureEvidence.size), 0)).where(
            VentureEvidence.startup_id == startup_id
        )
    )
    if used + len(content) > settings.evidence_max_venture_bytes:
        _fail(413, "This venture's evidence storage is full. Delete something first.")
    item = VentureEvidence(
        startup_id=startup_id,
        uploaded_by=user.id,
        filename=name,
        media_type=media_type,
        size=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        content=content,
        created_at=utcnow(),
    )
    db.add(item)
    db.flush()
    audit(db, "evidence.added", user.id, "evidence", item.id)
    db.commit()
    return view(item, user.display_name)


def _check_reference(db: Session, startup_id: uuid.UUID, details: Details) -> None:
    ref = details.record_ref
    if details.record == "readiness":
        known = ref in {str(level) for level in range(1, 10)}
    elif details.record == "execution" and ref:
        saved = documents.current(db, startup_id, "execution")
        doc = Execution.model_validate(saved.data) if saved else Execution()
        known = any(i.id == ref for name in COLLECTIONS for i in getattr(doc, name))
    else:
        known = not ref
    if not known:
        _fail(422, "That entry does not exist in this venture.")


def describe(db: Session, item: VentureEvidence, user: User, details: Details) -> dict:
    _check_reference(db, item.startup_id, details)
    for key, value in details.model_dump().items():
        setattr(item, key, value)
    audit(db, "evidence.described", user.id, "evidence", item.id)
    db.commit()
    uploader = db.get(User, item.uploaded_by) if item.uploaded_by else None
    return view(item, uploader.display_name if uploader else None)


def remove(db: Session, item: VentureEvidence, user: User) -> None:
    audit(db, "evidence.deleted", user.id, "evidence", item.id)
    db.delete(item)
    db.commit()


def download(item: VentureEvidence) -> Response:
    """Always saved as a file, never displayed by the browser as part of this site."""
    plain = re.sub(r"[^A-Za-z0-9._ -]", "_", item.filename)
    return Response(
        content=item.content,
        media_type=item.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{plain}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, no-store",
        },
    )


def count_by_level(db: Session, startup_id: uuid.UUID) -> dict[int, int]:
    rows = db.execute(
        select(VentureEvidence.record_ref, func.count())
        .where(
            VentureEvidence.startup_id == startup_id,
            VentureEvidence.record == "readiness",
        )
        .group_by(VentureEvidence.record_ref)
    )
    return {int(ref): count for ref, count in rows}
