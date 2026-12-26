"""Saved finance and procurement documents for a venture.

Viewers can read and run what-if calculations; editors save. Every calculation is done by the
deterministic engines in app/analysis, never by the language model."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.analysis import financial_model, procurement
from app.api.deps import Access, current_user, require_startup
from app.database.session import get_db
from app.models.user import User
from app.schemas.venture_plans import (
    FinanceDocument,
    PlanView,
    ProcurementDocument,
)
from app.services import design_procurement, documents, planning
from app.services.auth_service import audit

router = APIRouter(prefix="/startups/{startup_id}", tags=["planning"])


@router.get("/finance", response_model=PlanView)
def get_finance(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> PlanView:
    require_startup(db, startup_id, user, Access.VIEWER)
    return planning.finance_view(db, startup_id)


@router.get("/checkup")
def venture_checkup(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Rule-based checks over this venture's saved records; never a score or a prediction."""
    require_startup(db, startup_id, user, Access.VIEWER)
    return {
        "checks": planning.venture_checkup(db, startup_id),
        "note": "These rules read your own saved records. They are not a prediction of success.",
    }


@router.post("/finance/calculate")
def calculate_finance(
    startup_id: uuid.UUID,
    body: FinanceDocument,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """A what-if: calculated now from the body, saved nowhere."""
    require_startup(db, startup_id, user, Access.VIEWER)
    result = planning.finance_result(body, planning.load_procurement(db, startup_id))
    return {"result": result, "summary": financial_model.summarize(result)}


@router.put("/finance", response_model=PlanView)
def save_finance(
    startup_id: uuid.UUID,
    body: FinanceDocument,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> PlanView:
    require_startup(db, startup_id, user, Access.EDITOR)
    result = planning.finance_result(body, planning.load_procurement(db, startup_id))
    documents.save(
        db,
        startup_id,
        "finance",
        body.model_dump(mode="json"),
        financial_model.summarize(result),
        user.id,
    )
    audit(db, "finance.saved", user.id, "startup", startup_id)
    return planning.finance_view(db, startup_id)


@router.post("/finance/restore/{version}", response_model=PlanView)
def restore_finance(
    startup_id: uuid.UUID,
    version: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> PlanView:
    return _restore(db, startup_id, user, "finance", version, planning.finance_view)


@router.get("/procurement", response_model=PlanView)
def get_procurement(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> PlanView:
    require_startup(db, startup_id, user, Access.VIEWER)
    return planning.procurement_view(db, startup_id)


@router.post("/procurement/calculate")
def calculate_procurement(
    startup_id: uuid.UUID,
    body: ProcurementDocument,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """The totals for what is on screen, saved nowhere."""
    require_startup(db, startup_id, user, Access.VIEWER)
    return {"result": planning.procurement_result(body)}


@router.put("/procurement", response_model=PlanView)
def save_procurement(
    startup_id: uuid.UUID,
    body: ProcurementDocument,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> PlanView:
    require_startup(db, startup_id, user, Access.EDITOR)
    documents.save(
        db,
        startup_id,
        "procurement",
        body.model_dump(mode="json"),
        procurement.summarize(planning.procurement_result(body)),
        user.id,
    )
    audit(db, "procurement.saved", user.id, "startup", startup_id)
    return planning.procurement_view(db, startup_id)


@router.post("/procurement/purchase-tasks")
def add_purchase_tasks(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Add a "Buy {item}" task to the launch plan for each saved item it does not have yet."""
    require_startup(db, startup_id, user, Access.EDITOR)
    return {"added": design_procurement.add_purchase_tasks(db, startup_id, user)}


@router.post("/procurement/restore/{version}", response_model=PlanView)
def restore_procurement(
    startup_id: uuid.UUID,
    version: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> PlanView:
    return _restore(
        db, startup_id, user, "procurement", version, planning.procurement_view
    )


def _restore(db, startup_id, user, kind, version, view) -> PlanView:
    """Save an earlier version again as the newest one; history is never rewritten."""
    require_startup(db, startup_id, user, Access.EDITOR)
    old = next(
        (d for d in documents.history(db, startup_id, kind) if d.version == version),
        None,
    )
    if old is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That version does not exist")
    documents.save(
        db, startup_id, kind, old.data, f"Restored from version {version}", user.id
    )
    audit(db, f"{kind}.restored", user.id, "startup", startup_id)
    return view(db, startup_id)
