"""Research for a venture: publications, patent documents and technology readiness. Searches
contact public services, so they need edit access and are rate limited."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.analysis import readiness
from app.api.deps import (
    Access,
    base_version,
    current_user,
    require_startup,
    source_failure,
)
from app.database.session import get_db
from app.models.user import User
from app.research import openalex, patents
from app.services import documents, evidence, guidance, rate_limit
from app.services.source_cache import SourceError

router = APIRouter(prefix="/startups/{startup_id}/research", tags=["research"])


@router.get("/publications")
def publications(
    startup_id: uuid.UUID,
    q: str = Query(min_length=3, max_length=200),
    from_year: int | None = Query(default=None, ge=1900, le=2100),
    limit: int = Query(default=5, ge=1, le=10),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    startup = require_startup(db, startup_id, user, Access.EDITOR)
    rate_limit.enforce(db, "research", f"user:{user.id}")
    about = guidance.venture_text(db, startup)
    try:
        found = openalex.search(db, q, from_year, limit, about)
        return found.model_dump(mode="json")
    except SourceError as exc:
        raise source_failure(exc) from exc


@router.get("/patents")
def patent_documents(
    startup_id: uuid.UUID,
    q: str = Query(min_length=3, max_length=200),
    limit: int = Query(default=10, ge=1, le=25),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    startup = require_startup(db, startup_id, user, Access.EDITOR)
    rate_limit.enforce(db, "research", f"user:{user.id}")
    about = guidance.venture_text(db, startup)
    try:
        return patents.search(db, q, limit, about).model_dump(mode="json")
    except SourceError as exc:
        error = source_failure(exc)
        error.detail["search_elsewhere"] = patents.search_pages(q)
        raise error from exc


def _readiness_view(db: Session, startup_id: uuid.UUID) -> dict:
    saved = documents.current(db, startup_id, "readiness")
    doc = readiness.Readiness.model_validate(saved.data if saved else {})
    return {
        "saved": {"version": saved.version, "created_at": saved.created_at}
        if saved
        else None,
        "document": doc.model_dump(mode="json"),
        "assessment": readiness.assess(doc, evidence.count_by_level(db, startup_id)),
    }


@router.get("/readiness")
def get_readiness(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.VIEWER)
    return _readiness_view(db, startup_id)


@router.put("/readiness")
def save_readiness(
    startup_id: uuid.UUID,
    body: readiness.Readiness,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    base: int | None = Depends(base_version),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    level = readiness.assess(body, evidence.count_by_level(db, startup_id))
    documents.save(
        db,
        startup_id,
        "readiness",
        body.model_dump(mode="json"),
        f"Self-assessed readiness level supported by evidence: {level['supported_level']}.",
        user.id,
        base=base,
    )
    return _readiness_view(db, startup_id)
