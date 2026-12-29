"""The Network: profiles, listings, requests, messages and the approvals that connect them to a
venture. Every statement here was typed in by a user and is shown as such; nothing is verified.

Private venture information is never exposed by this module on its own: a founder shares a
venture with one named person, at viewer or editor level, and only after a request was accepted.
"""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.analysis import network as rules
from app.analysis import procurement
from app.api.deps import Access, require_startup
from app.core.config import settings
from app.models.network import (
    NetworkBlock,
    NetworkFeedback,
    NetworkListing,
    NetworkMessage,
    NetworkProfile,
    NetworkReport,
    NetworkRequest,
    NetworkSavedSupplier,
)
from app.models.user import User
from app.schemas.venture_plans import ProcurementDocument
from app.services import documents, evidence, planning, rate_limit, sharing_service
from app.services.auth_service import audit, utcnow

VERIFICATION = "Typed in by the person; VentureForge has not verified it."
PROFILE_LISTS = ("skills", "expertise", "interests", "industries", "publications")
PROFILE_TEXT = (
    "headline",
    "bio",
    "availability",
    "location",
    "objectives",
    "experience",
)


def _fail(code: int, text: str):
    raise HTTPException(code, text)


def roles_of(user: User) -> set[str]:
    return set(user.roles or [user.primary_role])


def is_moderator(user: User) -> bool:
    return user.email.casefold() in {m.casefold() for m in settings.moderator_emails}


def blocked_between(db: Session, a: uuid.UUID, b: uuid.UUID) -> bool:
    return (
        db.scalar(
            select(NetworkBlock).where(
                or_(
                    (NetworkBlock.blocker_id == a) & (NetworkBlock.blocked_id == b),
                    (NetworkBlock.blocker_id == b) & (NetworkBlock.blocked_id == a),
                )
            )
        )
        is not None
    )


def _blocked_ids(db: Session, user: User) -> set[uuid.UUID]:
    rows = db.execute(
        select(NetworkBlock.blocker_id, NetworkBlock.blocked_id).where(
            or_(NetworkBlock.blocker_id == user.id, NetworkBlock.blocked_id == user.id)
        )
    )
    return {x for row in rows for x in row} - {user.id}


# --- profiles -------------------------------------------------------------------------------


def profile_view(profile: NetworkProfile, user: User) -> dict:
    """A profile as others see it: no email, and a plain note that nothing is verified."""
    return {
        "user_id": str(user.id),
        "name": user.display_name,
        "roles": sorted(roles_of(user)),
        **{k: getattr(profile, k) for k in PROFILE_TEXT + PROFILE_LISTS},
        "listed": profile.listed,
        "verification": VERIFICATION,
    }


def empty_profile(user: User) -> NetworkProfile:
    return NetworkProfile(
        user_id=user.id,
        **{k: "" for k in PROFILE_TEXT},
        **{k: [] for k in PROFILE_LISTS},
        listed=False,
        updated_at=utcnow(),
    )


def get_profile(db: Session, user: User) -> dict:
    found = db.get(NetworkProfile, user.id) or empty_profile(user)
    return {**profile_view(found, user), "moderator": is_moderator(user)}


def save_profile(db: Session, user: User, data: dict) -> dict:
    profile = db.get(NetworkProfile, user.id)
    if profile is None:
        profile = empty_profile(user)
        db.add(profile)
    for key in PROFILE_TEXT + PROFILE_LISTS + ("listed",):
        if key in data and data[key] is not None:
            setattr(profile, key, data[key])
    profile.updated_at = utcnow()
    audit(db, "network.profile", user.id, "user", user.id)
    db.commit()
    return profile_view(profile, user)


def person(db: Session, viewer: User, user_id: uuid.UUID) -> dict:
    profile, owner = db.get(NetworkProfile, user_id), db.get(User, user_id)
    hidden = (
        profile is None
        or owner is None
        or not profile.listed
        or user_id in _blocked_ids(db, viewer)
    )
    if hidden and user_id != viewer.id:
        _fail(status.HTTP_404_NOT_FOUND, "Profile not found")
    return profile_view(profile or empty_profile(owner), owner)


def _matches(text: str, wanted: str) -> bool:
    return wanted.casefold() in text.casefold()


def people(
    db: Session, viewer: User, role=None, q="", industry="", location=""
) -> list:
    """Listed profiles other than the caller's and blocked people's, filtered as asked."""
    skip = _blocked_ids(db, viewer) | {viewer.id}
    found = []
    for profile, owner in db.execute(
        select(NetworkProfile, User)
        .join(User, User.id == NetworkProfile.user_id)
        .where(NetworkProfile.listed.is_(True))
        .order_by(NetworkProfile.updated_at.desc())
        .limit(300)
    ):
        if owner.id in skip or (role and role not in roles_of(owner)):
            continue
        blob = " ".join(
            [owner.display_name, profile.headline, profile.bio]
            + [str(x) for k in PROFILE_LISTS[:4] for x in getattr(profile, k)]
        )
        if q and not _matches(blob, q):
            continue
        if industry and not any(_matches(i, industry) for i in profile.industries):
            continue
        if location and not _matches(profile.location, location):
            continue
        found.append(profile_view(profile, owner))
    return found


# --- listings -------------------------------------------------------------------------------


def listing_view(listing: NetworkListing, owner: User) -> dict:
    return {
        "id": str(listing.id),
        "kind": listing.kind,
        "title": listing.title,
        "summary": listing.summary,
        "industries": listing.industries,
        "skills": listing.skills,
        "location": listing.location,
        "details": listing.details,
        "startup_id": None,  # the venture itself is never named to other people
        "status": listing.status,
        "demonstration": listing.demo,
        "owner": {"user_id": str(owner.id), "name": owner.display_name},
        "verification": VERIFICATION,
        "created_at": listing.created_at,
    }


def create_listing(db: Session, user: User, kind: str, data: dict) -> dict:
    if kind not in rules.LISTINGS:
        _fail(422, "Unknown listing type.")
    if not roles_of(user) & rules.LISTINGS[kind]:
        _fail(
            403, f"Your account role cannot publish a {kind.replace('_', ' ')} listing."
        )
    startup_id = data.get("startup_id")
    if kind == "venture_summary":
        if startup_id is None:
            _fail(422, "Choose which of your ventures this summarises.")
        startup = require_startup(db, startup_id, user, Access.OWNER)
        startup_id = startup.id
    else:
        startup_id = None
    rate_limit.enforce(db, "network", str(user.id))
    now = utcnow()
    listing = NetworkListing(
        owner_id=user.id,
        kind=kind,
        title=data["title"],
        summary=data.get("summary", ""),
        industries=data.get("industries", []),
        skills=data.get("skills", []),
        location=data.get("location", ""),
        details=data.get("details", {}),
        startup_id=startup_id,
        created_at=now,
        updated_at=now,
    )
    db.add(listing)
    audit(db, "network.listing", user.id, "listing", listing.id, kind=kind)
    db.commit()
    return listing_view(listing, user)


def _owned_listing(db: Session, user: User, listing_id: uuid.UUID) -> NetworkListing:
    listing = db.get(NetworkListing, listing_id)
    if listing is None or listing.owner_id != user.id:
        _fail(status.HTTP_404_NOT_FOUND, "Listing not found")
    return listing


def edit_listing(db: Session, user: User, listing_id: uuid.UUID, data: dict) -> dict:
    listing = _owned_listing(db, user, listing_id)
    if listing.status == "removed":
        _fail(409, "A moderator removed this listing.")
    for key in ("title", "summary", "industries", "skills", "location", "details"):
        if data.get(key) is not None:
            setattr(listing, key, data[key])
    if data.get("status") in ("active", "archived"):
        listing.status = data["status"]
    listing.updated_at = utcnow()
    db.commit()
    return listing_view(listing, user)


def search_listings(
    db: Session, viewer: User, kind="", q="", industry="", location=""
) -> list:
    skip = _blocked_ids(db, viewer)
    query = select(NetworkListing, User).join(User, User.id == NetworkListing.owner_id)
    query = query.where(NetworkListing.status == "active")
    if kind:
        query = query.where(NetworkListing.kind == kind)
    found = []
    for listing, owner in db.execute(
        query.order_by(NetworkListing.created_at.desc()).limit(300)
    ):
        blob = " ".join(
            [listing.title, listing.summary] + [str(s) for s in listing.skills]
        )
        if owner.id in skip:
            continue
        if q and not _matches(blob, q):
            continue
        if industry and not any(_matches(i, industry) for i in listing.industries):
            continue
        if location and not _matches(listing.location, location):
            continue
        found.append(listing_view(listing, owner))
    return found


def my_listings(db: Session, user: User) -> list:
    rows = db.scalars(
        select(NetworkListing)
        .where(NetworkListing.owner_id == user.id)
        .order_by(NetworkListing.created_at.desc())
    )
    return [listing_view(x, user) for x in rows]


def get_listing(db: Session, viewer: User, listing_id: uuid.UUID) -> dict:
    listing = db.get(NetworkListing, listing_id)
    owner = db.get(User, listing.owner_id) if listing else None
    visible = listing is not None and (
        listing.owner_id == viewer.id
        or (listing.status == "active" and owner.id not in _blocked_ids(db, viewer))
    )
    if not visible:
        _fail(status.HTTP_404_NOT_FOUND, "Listing not found")
    return listing_view(listing, owner)


def summary_draft(db: Session, user: User, startup_id: uuid.UUID) -> dict:
    """The founder's own pitch text as a starting point. Nothing is published from here."""
    require_startup(db, startup_id, user, Access.OWNER)
    saved = documents.current(db, startup_id, "execution")
    pitch = ((saved.data if saved else {}) or {}).get("pitch", {})
    return {
        "details": {k: v for k, v in pitch.items() if isinstance(v, str)},
        "note": "Copied from your own pitch notes. Edit it; only what you publish is shared.",
    }


# --- what a founder lets an accepted investor review -------------------------------------------


def _summary_listing(db: Session, user: User, listing_id: uuid.UUID) -> NetworkListing:
    listing = _owned_listing(db, user, listing_id)
    if listing.kind != "venture_summary" or listing.startup_id is None:
        _fail(422, "Only a venture summary has a review pack.")
    require_startup(db, listing.startup_id, user, Access.OWNER)
    return listing


def set_review_pack(
    db: Session,
    user: User,
    listing_id: uuid.UUID,
    finance: bool,
    evidence_ids: list[uuid.UUID],
) -> dict:
    """Approve what an investor may see once the founder accepts their interest. Finance
    figures are copied now, so later edits stay private until approved again."""
    listing = _summary_listing(db, user, listing_id)
    for evidence_id in evidence_ids:
        evidence.find(db, listing.startup_id, evidence_id)
    pack: dict = {"evidence": [str(i) for i in evidence_ids]}
    if finance:
        saved = documents.current(db, listing.startup_id, "finance")
        if saved is None:
            _fail(409, "Save a finance plan before sharing it.")
        result = planning.finance_view(db, listing.startup_id).result
        pack["finance"] = {
            "plan_version": saved.version,
            "as_of": utcnow().isoformat(),
            **{
                k: result[k]
                for k in ("capital", "unit_economics", "break_even", "assumptions")
                if k in result
            },
            "sources": result["cost_sources"],
        }
    listing.review_pack, listing.updated_at = pack, utcnow()
    audit(db, "network.review_pack", user.id, "listing", listing.id)
    db.commit()
    return pack_view(db, listing)


def pack_view(db: Session, listing: NetworkListing) -> dict:
    """The approved figures and files. A file deleted or moved since is simply not there."""
    chosen = set(listing.review_pack.get("evidence", []))
    files = evidence.listing(db, listing.startup_id) if listing.startup_id else []
    return {
        "finance": listing.review_pack.get("finance"),
        "evidence": [
            {
                k: f[k]
                for k in ("id", "filename", "size", "description", "source", "dated")
            }
            for f in files
            if f["id"] in chosen
        ],
        "note": "Chosen by the founder. Figures are the founder's own assumptions and the "
        "files have not been checked by VentureForge.",
    }


def my_review_pack(db: Session, user: User, listing_id: uuid.UUID) -> dict:
    listing = _summary_listing(db, user, listing_id)
    return {**pack_view(db, listing), "startup_id": str(listing.startup_id)}


def _approved_listing(db: Session, user: User, request_id: uuid.UUID) -> NetworkListing:
    """The summary behind an accepted expression of interest, for its two people only.
    Archiving the summary ends the investor's access."""
    req = _own_request(db, user, request_id)
    listing = db.get(NetworkListing, req.listing_id) if req.listing_id else None
    if req.kind != "interest" or listing is None or listing.status != "active":
        _fail(status.HTTP_404_NOT_FOUND, "There is nothing to review here.")
    if req.status != "accepted":
        _fail(403, "The founder has not accepted this expression of interest.")
    if blocked_between(db, req.sender_id, req.recipient_id):
        _fail(403, "You cannot view this.")
    return listing


def review_pack(db: Session, user: User, request_id: uuid.UUID) -> dict:
    return pack_view(db, _approved_listing(db, user, request_id))


def review_file(db: Session, user: User, request_id: uuid.UUID, evidence_id: uuid.UUID):
    listing = _approved_listing(db, user, request_id)
    if (
        str(evidence_id) not in listing.review_pack.get("evidence", [])
        or listing.startup_id is None
    ):
        _fail(status.HTTP_404_NOT_FOUND, "Evidence not found")
    item = evidence.find(db, listing.startup_id, evidence_id)
    audit(db, "network.review_file", user.id, "evidence", item.id)
    db.commit()
    return evidence.download(item)


# --- saved suppliers --------------------------------------------------------------------------


def save_supplier(
    db: Session, user: User, listing_id: uuid.UUID, note: str = ""
) -> list[dict]:
    listing = get_listing(db, user, listing_id)
    if listing["kind"] != "supplier" or listing["owner"]["user_id"] == str(user.id):
        _fail(422, "Only another person's supplier listing can be saved.")
    saved = db.get(NetworkSavedSupplier, (user.id, listing_id))
    if saved is None:
        saved = NetworkSavedSupplier(
            user_id=user.id, listing_id=listing_id, created_at=utcnow()
        )
        db.add(saved)
    saved.note = note
    db.commit()
    return saved_suppliers(db, user)


def remove_supplier(db: Session, user: User, listing_id: uuid.UUID) -> list[dict]:
    saved = db.get(NetworkSavedSupplier, (user.id, listing_id))
    if saved is None:
        _fail(status.HTTP_404_NOT_FOUND, "Saved supplier not found")
    db.delete(saved)
    db.commit()
    return saved_suppliers(db, user)


def saved_suppliers(db: Session, user: User) -> list[dict]:
    """Saved suppliers, newest first. One that was archived, removed or blocked since is
    still listed, so it can be removed, but none of its details are shown."""
    hidden = _blocked_ids(db, user)
    rows = db.execute(
        select(NetworkSavedSupplier, NetworkListing, User)
        .join(NetworkListing, NetworkListing.id == NetworkSavedSupplier.listing_id)
        .join(User, User.id == NetworkListing.owner_id)
        .where(NetworkSavedSupplier.user_id == user.id)
        .order_by(NetworkSavedSupplier.created_at.desc())
    )
    return [
        {
            "listing_id": str(listing.id),
            "note": saved.note,
            "saved_at": saved.created_at,
            "listing": listing_view(listing, owner)
            if listing.status == "active" and owner.id not in hidden
            else None,
        }
        for saved, listing, owner in rows
    ]


# --- matching -------------------------------------------------------------------------------


def matches(db: Session, user: User, listing_id: uuid.UUID | None = None) -> list:
    """Listed people who share something with the caller (or with one of their listings)."""
    mine = db.get(NetworkProfile, user.id) or empty_profile(user)
    me = {k: getattr(mine, k) for k in PROFILE_LISTS + ("location",)}
    needs = None
    if listing_id is not None:
        listing = _owned_listing(db, user, listing_id)
        me = {
            "industries": listing.industries,
            "location": listing.location,
            "skills": [],
            "interests": listing.skills,
        }
        needs = listing.skills
    wanted = {r for role in roles_of(user) for r in rules.LOOKING_FOR[role]}
    others = [p for p in people(db, user) if wanted & set(p["roles"])]
    return rules.rank(me, others, needs)


# --- requests -------------------------------------------------------------------------------


def request_view(db: Session, req: NetworkRequest, viewer: User) -> dict:
    other_id = req.recipient_id if req.sender_id == viewer.id else req.sender_id
    other = db.get(User, other_id)
    unread = db.scalars(
        select(NetworkMessage.id).where(
            NetworkMessage.request_id == req.id,
            NetworkMessage.sender_id != viewer.id,
            NetworkMessage.read_at.is_(None),
        )
    ).all()
    return {
        "id": str(req.id),
        "kind": req.kind,
        "subject": req.subject,
        "message": req.message,
        "status": req.status,
        "payload": req.payload,
        "direction": "sent" if req.sender_id == viewer.id else "received",
        "other": {"user_id": str(other.id), "name": other.display_name},
        "listing_id": str(req.listing_id) if req.listing_id else None,
        "venture_shared": req.startup_id is not None and req.sender_id == viewer.id,
        "unread": len(unread),
        "created_at": req.created_at,
        "updated_at": req.updated_at,
    }


def _own_request(db: Session, user: User, request_id: uuid.UUID) -> NetworkRequest:
    req = db.get(NetworkRequest, request_id)
    if req is None or user.id not in (req.sender_id, req.recipient_id):
        _fail(status.HTTP_404_NOT_FOUND, "Request not found")
    return req


def create_request(db: Session, user: User, data: dict) -> dict:
    kind = data["kind"]
    if kind not in rules.REQUESTS:
        _fail(422, "Unknown request type.")
    senders, receivers = rules.REQUESTS[kind]
    listing = None
    if data.get("listing_id"):
        listing = db.get(NetworkListing, data["listing_id"])
        if listing is None or listing.status != "active":
            _fail(status.HTTP_404_NOT_FOUND, "Listing not found")
        if rules.LISTING_REQUEST[listing.kind] != kind:
            _fail(422, "That listing does not accept this kind of request.")
        recipient_id = listing.owner_id
    else:
        recipient_id = data.get("recipient_id")
    recipient = db.get(User, recipient_id) if recipient_id else None
    if recipient is None:
        _fail(status.HTTP_404_NOT_FOUND, "Recipient not found")
    if recipient.id == user.id:
        _fail(422, "This is your own listing or profile.")
    if not roles_of(user) & senders:
        _fail(403, "Your account role cannot send this kind of request.")
    if not roles_of(recipient) & receivers:
        _fail(422, "That person cannot receive this kind of request.")
    if blocked_between(db, user.id, recipient.id):
        _fail(403, "You cannot contact this person.")
    startup_id = data.get("startup_id")
    if startup_id is not None:
        require_startup(db, startup_id, user, Access.OWNER)
    if kind == "quotation" and (
        startup_id is None or not data.get("payload", {}).get("item")
    ):
        _fail(422, "A quotation request needs a venture and the item you need.")
    rate_limit.enforce(db, "network", str(user.id))
    now = utcnow()
    req = NetworkRequest(
        kind=kind,
        sender_id=user.id,
        recipient_id=recipient.id,
        listing_id=listing.id if listing else None,
        startup_id=startup_id,
        subject=data["subject"],
        message=data.get("message", ""),
        payload=data.get("payload", {}),
        created_at=now,
        updated_at=now,
    )
    db.add(req)
    audit(db, "network.request", user.id, "request", req.id, kind=kind)
    db.commit()
    return request_view(db, req, user)


def list_requests(db: Session, user: User) -> list:
    rows = db.scalars(
        select(NetworkRequest)
        .where(
            or_(
                NetworkRequest.sender_id == user.id,
                NetworkRequest.recipient_id == user.id,
            )
        )
        .order_by(NetworkRequest.updated_at.desc())
        .limit(200)
    )
    return [request_view(db, r, user) for r in rows]


def get_request(db: Session, user: User, request_id: uuid.UUID) -> dict:
    return request_view(db, _own_request(db, user, request_id), user)


def respond(db: Session, user: User, request_id: uuid.UUID, action: str) -> dict:
    req = _own_request(db, user, request_id)
    allowed = {
        "accept": (req.recipient_id, {"pending"}, "accepted"),
        "decline": (req.recipient_id, {"pending", "quoted"}, "declined"),
        "withdraw": (req.sender_id, {"pending", "quoted"}, "withdrawn"),
    }
    if action not in allowed:
        _fail(422, "Unknown action.")
    who, from_states, to = allowed[action]
    if req.kind == "quotation" and action == "accept":
        # Only the founder who asked can accept, and only a quoted price.
        who, from_states = req.sender_id, {"quoted"}
    if user.id != who or req.status not in from_states:
        _fail(409, f"This request cannot be {to} now.")
    req.status, req.updated_at = to, utcnow()
    audit(db, f"network.{action}", user.id, "request", req.id)
    db.commit()
    return request_view(db, req, user)


def quote(db: Session, user: User, request_id: uuid.UUID, data: dict) -> dict:
    req = _own_request(db, user, request_id)
    if req.kind != "quotation" or req.recipient_id != user.id:
        _fail(403, "Only the supplier asked can quote.")
    if req.status not in ("pending", "quoted"):
        _fail(409, "This request is closed.")
    req.payload = {
        **req.payload,
        "quote": {**data, "entered_by": "supplier", "verified": False},
    }
    req.status, req.updated_at = "quoted", utcnow()
    audit(db, "network.quote", user.id, "request", req.id)
    db.commit()
    return request_view(db, req, user)


class StaleProcurement(Exception):
    pass


def quote_to_procurement(
    db: Session, user: User, request_id: uuid.UUID, procurement_version: int
) -> dict:
    """The founder adds an accepted quotation to the saved procurement plan as one more option.
    Existing items, prices and the chosen option are untouched; the quote is marked supplier-
    entered. A second application of the same quote is refused."""
    req = _own_request(db, user, request_id)
    if req.kind != "quotation" or req.sender_id != user.id or req.status != "accepted":
        _fail(409, "Only an accepted quotation you requested can be added.")
    if req.payload.get("applied_version"):
        _fail(409, "This quotation is already in your procurement plan.")
    require_startup(db, req.startup_id, user, Access.EDITOR)
    saved = documents.current(db, req.startup_id, "procurement")
    if procurement_version != (saved.version if saved else 0):
        raise StaleProcurement("The procurement plan changed; review it again.")
    offer, ask = req.payload["quote"], req.payload
    supplier = db.get(User, req.recipient_id)
    document = (
        planning.load_procurement(db, req.startup_id) or ProcurementDocument()
    ).model_copy(deep=True)
    item = next(
        (
            i
            for i in document.items
            if i.name.strip().casefold() == ask["item"].strip().casefold()
        ),
        None,
    )
    if item is None:
        item = procurement.Item(
            name=ask["item"],
            quantity=int(ask.get("quantity") or 1),
            specification=ask.get("specification", ""),
        )
        document.items.append(item)
    item.options.append(
        procurement.Option(
            kind="new",
            unit_price=offer["unit_price"],
            delivery=offer.get("delivery", 0),
            supplier=supplier.display_name,
            source="quote",
            lead_time_days=offer.get("lead_time_days"),
            note="Supplier-entered quotation, not independently verified.",
        )
    )
    version = documents.save(
        db,
        req.startup_id,
        "procurement",
        document.model_dump(mode="json"),
        procurement.summarize(planning.procurement_result(document)),
        user.id,
        base=procurement_version,
    )
    req.payload = {**req.payload, "applied_version": getattr(version, "version", True)}
    audit(db, "network.quote_applied", user.id, "request", req.id)
    db.commit()
    return request_view(db, req, user)


def grant_venture_access(
    db: Session, user: User, request_id: uuid.UUID, startup_id: uuid.UUID, access: str
) -> dict:
    """Share one venture with the other person of an accepted request, after the founder says so."""
    req = _own_request(db, user, request_id)
    if req.status != "accepted":
        _fail(409, "Accept the request before sharing a venture.")
    if req.kind not in ("collaboration", "mentorship", "research"):
        _fail(422, "A venture is not shared through this kind of request.")
    other_id = req.recipient_id if req.sender_id == user.id else req.sender_id
    other = db.get(User, other_id)
    if req.kind == "mentorship" and access != "viewer":
        _fail(422, "Mentors get view access.")
    startup = require_startup(db, startup_id, user, Access.OWNER)
    sharing_service.grant_access(db, startup, user, other.email, access)
    audit(db, "network.venture_shared", user.id, "request", req.id, access=access)
    return {"shared_with": other.display_name, "access": access}


# --- messages, feedback ---------------------------------------------------------------------


def messages(db: Session, user: User, request_id: uuid.UUID) -> list:
    req = _own_request(db, user, request_id)
    rows = db.scalars(
        select(NetworkMessage)
        .where(NetworkMessage.request_id == req.id)
        .order_by(NetworkMessage.created_at)
    ).all()
    now = utcnow()
    for row in rows:
        if row.sender_id != user.id and row.read_at is None:
            row.read_at = now
    db.commit()
    return [
        {
            "id": str(m.id),
            "mine": m.sender_id == user.id,
            "body": m.body,
            "created_at": m.created_at,
            "read": m.read_at is not None,
        }
        for m in rows
    ]


def send_message(db: Session, user: User, request_id: uuid.UUID, body: str) -> list:
    req = _own_request(db, user, request_id)
    other = req.recipient_id if req.sender_id == user.id else req.sender_id
    if blocked_between(db, user.id, other):
        _fail(403, "You cannot message this person.")
    if req.status in ("declined", "withdrawn"):
        _fail(409, "This conversation is closed.")
    rate_limit.enforce(db, "network_message", str(user.id))
    db.add(
        NetworkMessage(
            request_id=req.id, sender_id=user.id, body=body, created_at=utcnow()
        )
    )
    req.updated_at = utcnow()
    db.commit()
    return messages(db, user, request_id)


def add_feedback(db: Session, user: User, request_id: uuid.UUID, data: dict) -> dict:
    req = _own_request(db, user, request_id)
    if (
        req.kind != "mentorship"
        or req.recipient_id != user.id
        or req.status != "accepted"
    ):
        _fail(
            403, "Only the mentor of an accepted mentorship request can give feedback."
        )
    item = NetworkFeedback(
        request_id=req.id, author_id=user.id, created_at=utcnow(), **data
    )
    db.add(item)
    audit(db, "network.feedback", user.id, "request", req.id)
    db.commit()
    return feedback_view(item)


def feedback_view(item: NetworkFeedback) -> dict:
    return {
        "id": str(item.id),
        "strengths": item.strengths,
        "concerns": item.concerns,
        "next_steps": item.next_steps,
        "acted_on_at": item.acted_on_at,
        "created_at": item.created_at,
    }


def mark_feedback(
    db: Session,
    user: User,
    request_id: uuid.UUID,
    feedback_id: uuid.UUID,
    acted_on: bool,
) -> dict:
    """The person who asked for mentoring records whether they acted on a review."""
    req = _own_request(db, user, request_id)
    item = db.get(NetworkFeedback, feedback_id)
    if item is None or item.request_id != req.id:
        _fail(status.HTTP_404_NOT_FOUND, "Feedback not found")
    if req.sender_id != user.id:
        _fail(403, "Only the person who asked for feedback can mark it.")
    item.acted_on_at = utcnow() if acted_on else None
    db.commit()
    return feedback_view(item)


def list_feedback(db: Session, user: User, request_id: uuid.UUID) -> list:
    req = _own_request(db, user, request_id)
    rows = db.scalars(
        select(NetworkFeedback)
        .where(NetworkFeedback.request_id == req.id)
        .order_by(NetworkFeedback.created_at.desc())
    )
    return [feedback_view(x) for x in rows]


# --- blocking, reports, moderation ----------------------------------------------------------


def block(db: Session, user: User, other_id: uuid.UUID, on: bool = True) -> dict:
    existing = db.get(NetworkBlock, (user.id, other_id))
    if on and existing is None and other_id != user.id:
        if db.get(User, other_id) is None:
            _fail(status.HTTP_404_NOT_FOUND, "Person not found")
        db.add(
            NetworkBlock(blocker_id=user.id, blocked_id=other_id, created_at=utcnow())
        )
    if not on and existing is not None:
        db.delete(existing)
    db.commit()
    return {"blocked": on}


def blocked_list(db: Session, user: User) -> list:
    ids = db.scalars(
        select(NetworkBlock.blocked_id).where(NetworkBlock.blocker_id == user.id)
    )
    return [str(i) for i in ids]


def report(
    db: Session, user: User, target_type: str, target_id: str, reason: str
) -> dict:
    if target_type not in ("listing", "user", "message"):
        _fail(422, "Unknown report target.")
    rate_limit.enforce(db, "network", str(user.id))
    item = NetworkReport(
        reporter_id=user.id,
        target_type=target_type,
        target_id=target_id,
        reason=reason,
        created_at=utcnow(),
    )
    db.add(item)
    audit(db, "network.report", user.id, target_type, target_id)
    db.commit()
    return {"id": str(item.id), "status": item.status}


def open_reports(db: Session, user: User) -> list:
    if not is_moderator(user):
        _fail(403, "Only a moderator can review reports.")
    rows = db.scalars(
        select(NetworkReport)
        .where(NetworkReport.status == "open")
        .order_by(NetworkReport.created_at)
    )
    return [
        {
            "id": str(r.id),
            "target_type": r.target_type,
            "target_id": r.target_id,
            "reason": r.reason,
            "created_at": r.created_at,
        }
        for r in rows
    ]


def resolve_report(db: Session, user: User, report_id: uuid.UUID, remove: bool) -> dict:
    """A moderator dismisses a report or removes the reported listing."""
    if not is_moderator(user):
        _fail(403, "Only a moderator can review reports.")
    item = db.get(NetworkReport, report_id)
    if item is None or item.status != "open":
        _fail(status.HTTP_404_NOT_FOUND, "Report not found")
    if remove and item.target_type == "listing":
        listing = db.get(NetworkListing, uuid.UUID(item.target_id))
        if listing is not None:
            listing.status = "removed"
    item.status = "actioned" if remove else "dismissed"
    audit(db, "network.moderation", user.id, "report", item.id, status=item.status)
    db.commit()
    return {"id": str(item.id), "status": item.status}


def purge_user(db: Session, user_id: uuid.UUID) -> None:
    """Remove everything the person put on the Network, including their side of any thread.
    Explicit deletes because SQLite test databases do not enforce ON DELETE CASCADE."""
    mine = select(NetworkRequest.id).where(
        or_(NetworkRequest.sender_id == user_id, NetworkRequest.recipient_id == user_id)
    )
    db.execute(delete(NetworkMessage).where(NetworkMessage.request_id.in_(mine)))
    db.execute(delete(NetworkFeedback).where(NetworkFeedback.request_id.in_(mine)))
    db.execute(
        delete(NetworkRequest).where(
            or_(
                NetworkRequest.sender_id == user_id,
                NetworkRequest.recipient_id == user_id,
            )
        )
    )
    listings = select(NetworkListing.id).where(NetworkListing.owner_id == user_id)
    db.execute(
        delete(NetworkSavedSupplier).where(
            or_(
                NetworkSavedSupplier.user_id == user_id,
                NetworkSavedSupplier.listing_id.in_(listings),
            )
        )
    )
    db.execute(delete(NetworkListing).where(NetworkListing.owner_id == user_id))
    db.execute(
        delete(NetworkBlock).where(
            or_(NetworkBlock.blocker_id == user_id, NetworkBlock.blocked_id == user_id)
        )
    )
    db.execute(delete(NetworkReport).where(NetworkReport.reporter_id == user_id))
    db.execute(delete(NetworkProfile).where(NetworkProfile.user_id == user_id))
