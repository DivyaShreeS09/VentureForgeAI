import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import Access, access_level, current_user, require_startup
from app.database.session import get_db, get_session_factory
from app.models.analysis import Analysis
from app.models.assistant import Conversation, FactProposal, Message, VentureFact
from app.models.startup import Startup
from app.models.user import User
from app.models.workspace import VentureDocument
from app.schemas.analysis import AnalysisResponse
from app.schemas.assistant import (
    ConversationResponse,
    FactResponse,
    MessageResponse,
    ProposalResponse,
)
from app.schemas.sharing import MemberRequest, MemberResponse, StartupSummary
from app.schemas.startup import (
    MarketEvidence,
    StartupCreateRequest,
    StartupResponse,
    StartupUpdateRequest,
    UnderstandRequest,
)
from app.services import (
    analysis_service,
    evidence,
    guidance,
    rate_limit,
    sharing_service,
)
from app.services.auth_service import audit, utcnow

router = APIRouter(prefix="/startups", tags=["startups"])


@router.post("", response_model=StartupResponse, status_code=status.HTTP_201_CREATED)
def create_startup(
    payload: StartupCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> StartupResponse:
    rate_limit.ensure_room(db)
    startup = analysis_service.create_startup(db, payload, user.id)
    guidance.remember(db, startup, user.id)
    db.commit()
    return StartupResponse.model_validate(startup)


@router.get("", response_model=list[StartupSummary])
def list_startups(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> list[StartupSummary]:
    """Ventures the caller owns or that were shared with them, newest first."""
    return sharing_service.list_visible_startups(db, user, limit, offset)


@router.get("/{startup_id}", response_model=StartupResponse)
def get_startup(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> StartupResponse:
    startup = require_startup(db, startup_id, user, Access.VIEWER)
    return StartupResponse.model_validate(startup)


@router.put("/{startup_id}", response_model=StartupResponse)
def update_startup(
    startup_id: uuid.UUID,
    payload: StartupUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> StartupResponse:
    """Change the name, description or discovery answers. Earlier analyses keep what they
    were given."""
    startup = require_startup(db, startup_id, user, Access.EDITOR)
    startup.name = payload.name.strip()
    startup.description = payload.description.strip()
    if payload.discovery:
        before = guidance.answers_of(startup)
        evidence = {**startup.market_evidence, "discovery": payload.discovery}
        startup.market_evidence = MarketEvidence.model_validate(evidence).model_dump()
        guidance.remember(db, startup, user.id, before)
    startup.updated_at = utcnow()
    audit(db, "startup.updated", user.id, "startup", startup_id)
    db.commit()
    return StartupResponse.model_validate(startup)


@router.post("/understand")
def understand_idea(
    payload: UnderstandRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """What the platform makes of an idea before the venture is saved, for the founder to
    check. An estimate, and nothing is stored."""
    rate_limit.enforce(db, "assistant", f"user:{user.id}")
    return guidance.understand(payload.description, payload.discovery)


@router.get("/{startup_id}/guide")
def startup_guide(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """What fits this venture and what to look at next. Recommends; never locks anything."""
    startup = require_startup(db, startup_id, user, Access.VIEWER)
    return guidance.guide(db, startup, ask=True)


@router.post(
    "/{startup_id}/analyze",
    response_model=AnalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
def analyze_startup(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    session_factory: sessionmaker = Depends(get_session_factory),
    user: User = Depends(current_user),
) -> AnalysisResponse:
    """Act IV (The Forging): returns immediately once the analysis row is created (status
    RUNNING) — the real orchestrator run continues in the background and reports genuine,
    incremental progress. See `GET /analyses/{id}/events` (SSE) and `GET /analyses/{id}` (poll
    fallback / final fetch) in app/api/v1/analyses.py.
    """
    startup = require_startup(db, startup_id, user, Access.EDITOR)
    rate_limit.enforce(db, "analysis", str(user.id))
    analysis = analysis_service.start_analysis_for_startup(db, startup, session_factory)
    return AnalysisResponse.model_validate(analysis)


@router.delete("/{startup_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_startup(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> None:
    startup = require_startup(db, startup_id, user, Access.OWNER)
    sharing_service.delete_startup(db, startup, user)


@router.get("/{startup_id}/export")
def export_startup(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> Response:
    """Download the venture, its analyses, memory and your own conversations as JSON."""
    startup = require_startup(db, startup_id, user, Access.VIEWER)
    analyses = db.scalars(
        select(Analysis)
        .where(Analysis.startup_id == startup.id)
        .order_by(Analysis.created_at)
    ).all()
    facts = db.scalars(
        select(VentureFact)
        .where(VentureFact.startup_id == startup.id)
        .order_by(VentureFact.key, VentureFact.version)
    ).all()
    changes = db.scalars(
        select(FactProposal)
        .where(FactProposal.startup_id == startup.id)
        .order_by(FactProposal.created_at)
    ).all()
    saved_documents = db.scalars(
        select(VentureDocument)
        .where(VentureDocument.startup_id == startup.id)
        .order_by(VentureDocument.kind, VentureDocument.key, VentureDocument.version)
    ).all()
    # Conversations are private: the export holds only the caller's own.
    conversations = db.scalars(
        select(Conversation)
        .where(Conversation.startup_id == startup.id, Conversation.user_id == user.id)
        .order_by(Conversation.created_at)
    ).all()
    document = {
        "startup": StartupResponse.model_validate(startup).model_dump(mode="json"),
        "analyses": [
            AnalysisResponse.model_validate(a).model_dump(mode="json") for a in analyses
        ],
        "memory": [
            FactResponse.model_validate(f).model_dump(mode="json") for f in facts
        ],
        "memory_changes": [
            ProposalResponse.model_validate(c).model_dump(mode="json") for c in changes
        ],
        "documents": [
            {
                "kind": d.kind,
                "key": d.key,
                "version": d.version,
                "data": d.data,
                "summary": d.summary,
                "created_at": d.created_at.isoformat(),
            }
            for d in saved_documents
        ],
        # Details only; the files themselves are downloaded one by one.
        "evidence": jsonable_encoder(evidence.listing(db, startup.id)),
        "conversations": [
            {
                **ConversationResponse.model_validate(c).model_dump(mode="json"),
                "summary": c.summary,
                "messages": [
                    MessageResponse.model_validate(m).model_dump(mode="json")
                    for m in db.scalars(
                        select(Message)
                        .where(Message.conversation_id == c.id)
                        .order_by(Message.seq)
                    )
                ],
            }
            for c in conversations
        ],
    }
    return Response(
        content=json.dumps(document, ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="venture-{startup.id}.json"'
        },
    )


@router.get("/{startup_id}/members", response_model=list[MemberResponse])
def list_members(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> list[MemberResponse]:
    require_startup(db, startup_id, user, Access.OWNER)
    return sharing_service.list_members(db, startup_id)


@router.put("/{startup_id}/members", response_model=MemberResponse)
def share_startup(
    startup_id: uuid.UUID,
    payload: MemberRequest,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> MemberResponse:
    """Grant (or change) another account's access to this venture. Owner only."""
    startup = require_startup(db, startup_id, user, Access.OWNER)
    return sharing_service.grant_access(
        db, startup, user, payload.email, payload.access
    )


@router.delete(
    "/{startup_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT
)
def remove_member(
    startup_id: uuid.UUID,
    member_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> None:
    """The owner can remove anyone; a member can remove themselves."""
    startup = db.get(Startup, startup_id)
    level = access_level(db, startup, user) if startup is not None else None
    if startup is None or level is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Startup not found")
    if level < Access.OWNER and member_id != user.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "You do not have permission to do that."
        )
    sharing_service.revoke_access(db, startup, user, member_id)
