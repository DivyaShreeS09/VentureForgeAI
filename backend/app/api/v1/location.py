"""Location searches for a venture: run one, save it, come back to it later.

Running a search contacts public OpenStreetMap services, so it needs edit access and is rate
limited; reading saved searches needs only view access. Results are always computed on the
server: a client cannot save evidence it made up."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api.deps import (
    Access,
    base_version,
    current_user,
    require_startup,
    source_failure,
)
from app.database.session import get_db
from app.geo import categories, local
from app.geo.client import GeoError
from app.models.user import User
from app.models.workspace import VentureDocument
from app.schemas.venture_plans import LocationSearch
from app.services import documents, guidance, location, rate_limit
from app.services.auth_service import audit

router = APIRouter(prefix="/startups/{startup_id}/location", tags=["location"])


def _name(raw: str) -> str:
    name = raw.strip()
    if not 1 <= len(name) <= 80:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Name the search.")
    return name


@router.get("/categories")
def list_categories(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """The kinds of place that can be searched for, the roles they can play and the map
    data held on this computer, if any."""
    require_startup(db, startup_id, user, Access.VIEWER)
    dataset = local.active_dataset(db)
    return {
        "offline_data": {"data_as_of": dataset.data_as_of} if dataset else None,
        "categories": [
            {"id": cid, "label": label}
            for cid, (label, _) in categories.CATEGORIES.items()
        ],
        "roles": list(categories.ROLES),
    }


@router.post("/suggest")
def suggest(
    startup_id: uuid.UUID,
    body: dict,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """A starting choice of place categories (fixed keywords) from a business description, or
    from what the venture has already recorded when none is given."""
    startup = require_startup(db, startup_id, user, Access.VIEWER)
    text = str(body.get("description") or "")[:2000]
    return guidance.place_kinds(db, startup, text)


@router.post("/search")
def search(
    startup_id: uuid.UUID,
    body: LocationSearch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Run a search and return the evidence; nothing is saved."""
    require_startup(db, startup_id, user, Access.EDITOR)
    rate_limit.enforce(db, "geo", f"user:{user.id}")
    try:
        return location.run_search(db, body)
    except GeoError as exc:
        raise source_failure(exc) from exc


@router.get("/searches")
def list_searches(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> list[dict]:
    require_startup(db, startup_id, user, Access.VIEWER)
    rows = []
    for key in documents.keys(db, startup_id, "location_search"):
        view = location.saved_view(db, startup_id, key)
        if view:
            rows.append(
                {
                    "name": key,
                    "version": view["version"],
                    "saved_at": view["saved_at"],
                    "outdated": view["outdated"],
                    "age_days": view["age_days"],
                }
            )
    return rows


@router.get("/searches/{name}")
def get_search(
    startup_id: uuid.UUID,
    name: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.VIEWER)
    view = location.saved_view(db, startup_id, _name(name))
    if view is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No saved search with that name")
    return view


@router.put("/searches/{name}")
def run_and_save(
    startup_id: uuid.UUID,
    name: str,
    body: LocationSearch,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    base: int = Depends(base_version),
) -> dict:
    """Run the search again and save the request with its fresh results as a new version."""
    require_startup(db, startup_id, user, Access.EDITOR)
    name = _name(name)
    rate_limit.enforce(db, "geo", f"user:{user.id}")
    try:
        snapshot = location.run_search(db, body)
    except GeoError as exc:
        raise source_failure(exc) from exc
    best = snapshot["comparison"]["areas"][0]["label"]
    documents.save(
        db,
        startup_id,
        "location_search",
        {"request": body.model_dump(mode="json"), "snapshot": snapshot},
        f"{len(snapshot['areas'])} areas compared; {best} comes first on the factors chosen.",
        user.id,
        key=name,
        base=base,
    )
    audit(db, "location.saved", user.id, "startup", startup_id)
    return location.saved_view(db, startup_id, name)


@router.put("/searches/{name}/notes")
def save_notes(
    startup_id: uuid.UUID,
    name: str,
    notes: dict[str, str],
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    """Replace the price notes you have typed for competitors in a saved search. The map
    results are kept as they were; only your notes change, as a new version."""
    require_startup(db, startup_id, user, Access.EDITOR)
    name = _name(name)
    saved = documents.current(db, startup_id, "location_search", name)
    if saved is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No saved search with that name")
    try:
        request = LocationSearch.model_validate(
            {**saved.data["request"], "competitor_notes": notes}
        )
    except ValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            [{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()],
        ) from exc
    documents.save(
        db,
        startup_id,
        "location_search",
        {
            "request": request.model_dump(mode="json"),
            "snapshot": saved.data["snapshot"],
        },
        "Competitor notes updated.",
        user.id,
        key=name,
        base=saved.version,
    )
    return location.saved_view(db, startup_id, name)


@router.delete("/searches/{name}", status_code=status.HTTP_204_NO_CONTENT)
def delete_search(
    startup_id: uuid.UUID,
    name: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> None:
    """Delete a saved search and all its versions."""
    require_startup(db, startup_id, user, Access.EDITOR)
    name = _name(name)
    removed = db.execute(
        delete(VentureDocument).where(
            VentureDocument.startup_id == startup_id,
            VentureDocument.kind == "location_search",
            VentureDocument.key == name,
        )
    ).rowcount
    db.commit()
    if not removed:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No saved search with that name")
    audit(db, "location.deleted", user.id, "startup", startup_id)
