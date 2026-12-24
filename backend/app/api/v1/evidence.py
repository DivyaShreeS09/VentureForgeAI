"""A venture's private evidence files. Viewers can read and download, editors can add and
describe, and only the owner or the person who added a file can delete it."""

import uuid
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import Access, current_user, read_limited, require_startup
from app.core.config import settings
from app.database.session import get_db
from app.models.user import User
from app.services import evidence, rate_limit

router = APIRouter(prefix="/startups/{startup_id}/evidence", tags=["evidence"])


@router.get("")
def list_evidence(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.VIEWER)
    return {
        "items": evidence.listing(db, startup_id),
        "max_bytes": settings.evidence_max_bytes,
        "accepted": evidence.KINDS_TEXT,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def add_evidence(
    startup_id: uuid.UUID,
    request: Request,
    x_filename: str = Header(default=""),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """The request body is the file itself; X-Filename holds its percent-encoded name."""
    require_startup(db, startup_id, user, Access.EDITOR)
    rate_limit.enforce(db, "evidence", f"user:{user.id}")
    limit = settings.evidence_max_bytes
    content = await read_limited(
        request, limit, f"The file is larger than {limit // 1_000_000} MB."
    )
    return evidence.add(db, startup_id, user, unquote(x_filename), content)


@router.put("/{evidence_id}")
def describe_evidence(
    startup_id: uuid.UUID,
    evidence_id: uuid.UUID,
    body: evidence.Details,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    item = evidence.find(db, startup_id, evidence_id)
    return evidence.describe(db, item, user, body)


@router.get("/{evidence_id}/file")
def download_evidence(
    startup_id: uuid.UUID,
    evidence_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> Response:
    require_startup(db, startup_id, user, Access.VIEWER)
    return evidence.download(evidence.find(db, startup_id, evidence_id))


@router.delete("/{evidence_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evidence(
    startup_id: uuid.UUID,
    evidence_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> None:
    startup = require_startup(db, startup_id, user, Access.EDITOR)
    item = evidence.find(db, startup_id, evidence_id)
    if user.id not in (startup.owner_id, item.uploaded_by):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only the venture's owner or the person who added this can delete it.",
        )
    evidence.remove(db, item, user)
