"""The Network over HTTP: profiles, listings, requests, messages, blocking and reports."""

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.database.session import get_db
from app.models.user import User
from app.services import network

router = APIRouter(prefix="/network", tags=["network"])

Short = Field(max_length=120)
Tags = Field(default_factory=list, max_length=30)


class Publication(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    url: str = Field(default="", max_length=500, pattern=r"^(https?://\S+)?$")
    year: int | None = Field(default=None, ge=1900, le=2100)


class ProfileBody(BaseModel):
    headline: str | None = Field(default=None, max_length=160)
    bio: str | None = Field(default=None, max_length=2000)
    skills: list[str] | None = Field(default=None, max_length=40)
    expertise: list[str] | None = Field(default=None, max_length=40)
    interests: list[str] | None = Field(default=None, max_length=40)
    industries: list[str] | None = Field(default=None, max_length=20)
    availability: str | None = Field(default=None, max_length=200)
    location: str | None = Field(default=None, max_length=120)
    objectives: str | None = Field(default=None, max_length=1000)
    experience: str | None = Field(default=None, max_length=2000)
    publications: list[Publication] | None = Field(default=None, max_length=50)
    listed: bool | None = None


class ListingBody(BaseModel):
    kind: Literal["collaboration", "research", "supplier", "venture_summary"]
    title: str = Field(min_length=3, max_length=160)
    summary: str = Field(default="", max_length=3000)
    industries: list[str] = Field(default_factory=list, max_length=20)
    skills: list[str] = Field(default_factory=list, max_length=30)
    location: str = Field(default="", max_length=120)
    details: dict[str, str | int | float | bool | list[str]] = Field(
        default_factory=dict
    )
    startup_id: uuid.UUID | None = None


class ListingEdit(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=160)
    summary: str | None = Field(default=None, max_length=3000)
    industries: list[str] | None = Field(default=None, max_length=20)
    skills: list[str] | None = Field(default=None, max_length=30)
    location: str | None = Field(default=None, max_length=120)
    details: dict[str, str | int | float | bool | list[str]] | None = None
    status: Literal["active", "archived"] | None = None


class RequestBody(BaseModel):
    kind: Literal["collaboration", "mentorship", "quotation", "research", "interest"]
    listing_id: uuid.UUID | None = None
    recipient_id: uuid.UUID | None = None
    startup_id: uuid.UUID | None = None
    subject: str = Field(min_length=3, max_length=160)
    message: str = Field(default="", max_length=3000)
    payload: dict[str, str | int | float] = Field(default_factory=dict)


class QuoteBody(BaseModel):
    unit_price: float = Field(ge=0, le=100_000_000)
    delivery: float = Field(default=0, ge=0, le=100_000_000)
    lead_time_days: int | None = Field(default=None, ge=0, le=730)
    valid_until: str = Field(default="", max_length=20)
    note: str = Field(default="", max_length=300)


class ApplyBody(BaseModel):
    procurement_version: int = Field(ge=0)


class ShareBody(BaseModel):
    startup_id: uuid.UUID
    access: Literal["viewer", "editor"] = "viewer"


class MessageBody(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


class FeedbackBody(BaseModel):
    strengths: str = Field(default="", max_length=3000)
    concerns: str = Field(default="", max_length=3000)
    next_steps: str = Field(default="", max_length=3000)


class ActedOnBody(BaseModel):
    acted_on: bool


class PackBody(BaseModel):
    finance: bool = False
    evidence: list[uuid.UUID] = Field(default_factory=list, max_length=20)


class NoteBody(BaseModel):
    note: str = Field(default="", max_length=300)


class ReportBody(BaseModel):
    target_type: Literal["listing", "user", "message"]
    target_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=3, max_length=1000)


@router.get("/profile")
def my_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return network.get_profile(db, user)


@router.put("/profile")
def save_profile(
    body: ProfileBody, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    data = body.model_dump(exclude_unset=True)
    return network.save_profile(db, user, data)


@router.get("/people")
def find_people(
    role: str = "",
    q: str = Query("", max_length=80),
    industry: str = "",
    location: str = "",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.people(db, user, role, q, industry, location)


@router.get("/people/{user_id}")
def one_person(
    user_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.person(db, user, user_id)


@router.get("/matches")
def matches(
    listing_id: uuid.UUID | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return {
        "note": (
            "These people share something you both typed in. It explains why a person may be "
            "relevant; it does not predict how a collaboration would go."
        ),
        "matches": network.matches(db, user, listing_id),
    }


@router.get("/listings")
def find_listings(
    kind: str = "",
    q: str = "",
    industry: str = "",
    location: str = "",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.search_listings(db, user, kind, q, industry, location)


@router.get("/listings/mine")
def my_listings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return network.my_listings(db, user)


@router.post("/listings", status_code=201)
def create_listing(
    body: ListingBody, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    return network.create_listing(
        db, user, body.kind, body.model_dump(exclude={"kind"})
    )


@router.get("/listings/{listing_id}")
def one_listing(
    listing_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.get_listing(db, user, listing_id)


@router.patch("/listings/{listing_id}")
def edit_listing(
    listing_id: uuid.UUID,
    body: ListingEdit,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.edit_listing(
        db, user, listing_id, body.model_dump(exclude_unset=True)
    )


@router.get("/listings/{listing_id}/review-pack")
def my_review_pack(
    listing_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.my_review_pack(db, user, listing_id)


@router.put("/listings/{listing_id}/review-pack")
def set_review_pack(
    listing_id: uuid.UUID,
    body: PackBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.set_review_pack(db, user, listing_id, body.finance, body.evidence)


@router.get("/saved-suppliers")
def saved_suppliers(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return network.saved_suppliers(db, user)


@router.put("/saved-suppliers/{listing_id}")
def save_supplier(
    listing_id: uuid.UUID,
    body: NoteBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.save_supplier(db, user, listing_id, body.note)


@router.delete("/saved-suppliers/{listing_id}")
def remove_supplier(
    listing_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.remove_supplier(db, user, listing_id)


@router.get("/summary-draft/{startup_id}")
def summary_draft(
    startup_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.summary_draft(db, user, startup_id)


@router.get("/requests")
def requests(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return network.list_requests(db, user)


@router.post("/requests", status_code=201)
def send_request(
    body: RequestBody, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    return network.create_request(db, user, body.model_dump())


@router.get("/requests/{request_id}")
def one_request(
    request_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.get_request(db, user, request_id)


@router.post("/requests/{request_id}/respond/{action}")
def respond(
    request_id: uuid.UUID,
    action: Literal["accept", "decline", "withdraw"],
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.respond(db, user, request_id, action)


@router.post("/requests/{request_id}/quote")
def quote(
    request_id: uuid.UUID,
    body: QuoteBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.quote(db, user, request_id, body.model_dump())


@router.post("/requests/{request_id}/to-procurement")
def to_procurement(
    request_id: uuid.UUID,
    body: ApplyBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    try:
        return network.quote_to_procurement(
            db, user, request_id, body.procurement_version
        )
    except network.StaleProcurement as error:
        raise HTTPException(409, str(error)) from error


@router.post("/requests/{request_id}/share")
def share(
    request_id: uuid.UUID,
    body: ShareBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.grant_venture_access(
        db, user, request_id, body.startup_id, body.access
    )


@router.get("/requests/{request_id}/review-pack")
def review_pack(
    request_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.review_pack(db, user, request_id)


@router.get("/requests/{request_id}/review-pack/{evidence_id}/file")
def review_file(
    request_id: uuid.UUID,
    evidence_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.review_file(db, user, request_id, evidence_id)


@router.get("/requests/{request_id}/messages")
def messages(
    request_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.messages(db, user, request_id)


@router.post("/requests/{request_id}/messages", status_code=201)
def send_message(
    request_id: uuid.UUID,
    body: MessageBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.send_message(db, user, request_id, body.body)


@router.get("/requests/{request_id}/feedback")
def feedback(
    request_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.list_feedback(db, user, request_id)


@router.post("/requests/{request_id}/feedback", status_code=201)
def add_feedback(
    request_id: uuid.UUID,
    body: FeedbackBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.add_feedback(db, user, request_id, body.model_dump())


@router.put("/requests/{request_id}/feedback/{feedback_id}")
def mark_feedback(
    request_id: uuid.UUID,
    feedback_id: uuid.UUID,
    body: ActedOnBody,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.mark_feedback(db, user, request_id, feedback_id, body.acted_on)


@router.get("/blocks")
def blocks(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return network.blocked_list(db, user)


@router.put("/blocks/{user_id}")
def block(
    user_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.block(db, user, user_id, True)


@router.delete("/blocks/{user_id}")
def unblock(
    user_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.block(db, user, user_id, False)


@router.post("/reports", status_code=201)
def report(
    body: ReportBody, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    return network.report(db, user, body.target_type, body.target_id, body.reason)


@router.get("/moderation/reports")
def open_reports(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return network.open_reports(db, user)


@router.post("/moderation/reports/{report_id}/{action}")
def resolve_report(
    report_id: uuid.UUID,
    action: Literal["dismiss", "remove"],
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return network.resolve_report(db, user, report_id, action == "remove")
