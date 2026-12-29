"""The Venture Blueprint, its saved versions, and the sources kept from Research."""

import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import Access, base_version, current_user, require_startup
from app.assistant.llm import (
    AssistantBusy,
    ChatModel,
    ModelUnavailable,
    get_chat_model,
    inference_slot,
)
from app.database.session import get_db
from app.models.user import User
from app.services import blueprint, documents, ideas, rate_limit

router = APIRouter(prefix="/startups/{startup_id}", tags=["blueprint"])


class SaveBlueprint(BaseModel):
    introduction: str = Field(default="", max_length=2000)
    summary: str = Field(default="", max_length=200)


class Source(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    url: str = Field(max_length=500, pattern=r"^https?://\S+$")
    # "Publication, journal name" or "Patent, granted": what the record itself says.
    origin: str = Field(default="", max_length=200)
    year: int | None = Field(default=None, ge=1500, le=2200)
    # What the founder takes from it, in their own words.
    note: str = Field(default="", max_length=500)
    # The assumption it bears on, and which way, as the founder reads it.
    bears_on: Literal["", "demand", "price", "design", "rules", "competition"] = ""
    stance: Literal["", "supports", "against"] = ""
    kept_on: date | None = None


class Sources(BaseModel):
    items: list[Source] = Field(max_length=100)


class SavedSources(Sources):
    version: int


@router.get("/blueprint")
def get_blueprint(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    return blueprint.view(db, require_startup(db, startup_id, user, Access.VIEWER))


@router.post("/blueprint/ideas")
async def suggest_ideas(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    model: ChatModel = Depends(get_chat_model),
) -> dict:
    startup = require_startup(db, startup_id, user, Access.EDITOR)
    rate_limit.enforce(db, "design", f"user:{user.id}")
    try:
        async with inference_slot():
            records = blueprint.standing(db, startup_id)
            await ideas.write(db, startup, model, records, user.id)
    except (ModelUnavailable, AssistantBusy) as exc:
        raise HTTPException(503, str(exc)) from exc
    return blueprint.view(db, startup)


@router.post("/blueprint/versions")
def save_blueprint(
    startup_id: uuid.UUID,
    body: SaveBlueprint,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    base: int = Depends(base_version),
) -> dict:
    startup = require_startup(db, startup_id, user, Access.EDITOR)
    return blueprint.save(
        db, startup, user, body.introduction.strip(), body.summary.strip(), base
    )


@router.get("/blueprint/versions/{version}")
def get_blueprint_version(
    startup_id: uuid.UUID,
    version: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    startup = require_startup(db, startup_id, user, Access.VIEWER)
    found = blueprint.version(db, startup, version)
    if found is None:
        raise HTTPException(404, "That version does not exist")
    return found


@router.get("/sources", response_model=SavedSources)
def get_sources(
    startup_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    require_startup(db, startup_id, user, Access.VIEWER)
    saved = documents.current(db, startup_id, blueprint.SOURCES)
    return {
        "items": blueprint.sources(db, startup_id),
        "version": saved.version if saved else 0,
    }


@router.put("/sources", response_model=SavedSources)
def save_sources(
    startup_id: uuid.UUID,
    body: Sources,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    base: int = Depends(base_version),
) -> dict:
    require_startup(db, startup_id, user, Access.EDITOR)
    for item in body.items:
        item.kept_on = item.kept_on or datetime.now(UTC).date()
    saved = documents.save(
        db,
        startup_id,
        blueprint.SOURCES,
        body.model_dump(mode="json"),
        f"{len(body.items)} source(s) kept",
        user.id,
        base=base,
    )
    return {"items": body.items, "version": saved.version}
