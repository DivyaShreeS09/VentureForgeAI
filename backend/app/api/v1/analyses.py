import json
import queue
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import Access, current_user, require_analysis
from app.database.session import get_db, get_session_factory
from app.models.user import User
from app.schemas.analysis import (
    AnalysisResponse,
    IndustryCorrectionRequest,
    RevenueAssumptionsPatchRequest,
)
from app.services import analysis_events, analysis_service

router = APIRouter(prefix="/analyses", tags=["analyses"])

_TERMINAL_STATUSES = ("COMPLETED", "FAILED")


@router.get("/{analysis_id}", response_model=AnalysisResponse)
def get_analysis(
    analysis_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> AnalysisResponse:
    analysis = require_analysis(db, analysis_id, user, Access.VIEWER)
    return analysis_service.analysis_view(db, analysis)


@router.get("/{analysis_id}/events")
def stream_analysis_events(
    analysis_id: uuid.UUID,
    db: Session = Depends(get_db),
    session_factory: sessionmaker = Depends(get_session_factory),
    user: User = Depends(current_user),
):
    """Stream analysis events."""
    require_analysis(db, analysis_id, user, Access.VIEWER)

    def _snapshot() -> dict:
        session = session_factory()
        try:
            row = analysis_service.get_analysis(session, analysis_id)
            return analysis_service.analysis_view(session, row).model_dump(mode="json")
        finally:
            session.close()

    def event_stream():
        payload = _snapshot()
        yield f"data: {json.dumps(payload)}\n\n"
        if payload["status"] in _TERMINAL_STATUSES:
            return

        q = analysis_events.subscribe(str(analysis_id))
        try:
            while True:
                try:
                    q.get(timeout=15)
                except queue.Empty:
                    yield ": heartbeat\n\n"
                    continue
                payload = _snapshot()
                yield f"data: {json.dumps(payload)}\n\n"
                if payload["status"] in _TERMINAL_STATUSES:
                    break
        finally:
            analysis_events.unsubscribe(str(analysis_id), q)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/{analysis_id}/industry-correction", response_model=AnalysisResponse)
def correct_industry(
    analysis_id: uuid.UUID,
    payload: IndustryCorrectionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> AnalysisResponse:
    """Correct industry."""
    require_analysis(db, analysis_id, user, Access.EDITOR)
    analysis = analysis_service.apply_industry_correction(
        db, analysis_id, payload.primary_domain, payload.secondary_domains
    )
    if analysis is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    return analysis_service.analysis_view(db, analysis)


@router.patch("/{analysis_id}/revenue-assumptions", response_model=AnalysisResponse)
def update_revenue_assumptions(
    analysis_id: uuid.UUID,
    payload: RevenueAssumptionsPatchRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> AnalysisResponse:
    """Update revenue assumptions."""
    require_analysis(db, analysis_id, user, Access.EDITOR)
    updates = payload.model_dump(exclude_unset=True)
    analysis = analysis_service.apply_revenue_assumptions_update(
        db, analysis_id, updates
    )
    if analysis is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    return analysis_service.analysis_view(db, analysis)
