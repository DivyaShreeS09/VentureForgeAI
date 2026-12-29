"""The home page of each role: what is waiting for this person, taken from saved records.

Every role answers with the same shape, a list of sections whose entries link to the place
where the work is done, so one page displays all six. Nothing is invented: a section with no
records is empty and says what would fill it."""

import uuid
from collections.abc import Callable
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analysis import network as rules
from app.analysis.execution import Execution
from app.analysis.financial_model import rupees_text
from app.models.analysis import Analysis
from app.models.network import NetworkFeedback, NetworkProfile
from app.models.user import User
from app.models.workspace import VentureDocument
from app.schemas.sharing import StartupSummary
from app.services import documents, network, sharing_service

REQUESTS = "/network?tab=requests"
PLANS = {
    "finance": "finance",
    "procurement": "procurement",
    "design_scene": "space design",
    "design_product": "product design",
    "design_software": "software design",
    "execution": "launch plan",
}


# The saved documents a person would recognise as their work, and where each one opens.
SAVED = {
    "finance": ("Finance plan", "finance"),
    "procurement": ("Procurement list", "procurement"),
    "design_scene": ("Space design", "design&studio=space"),
    "design_product": ("Product design", "design&studio=product"),
    "design_software": ("Software design", "design&studio=software"),
    "execution": ("Launch plan", "launch"),
    "location_search": ("Location search", "location"),
    "readiness": ("Technology readiness", "readiness"),
    "sources": ("Kept sources", "research"),
    "blueprint": ("Blueprint version", "blueprint"),
}


def _entry(title: str, detail: str = "", to: str = "", state: str = "") -> dict:
    return {"title": title, "detail": detail, "to": to, "state": state}


def _section(title: str, empty: str, entries: list[dict]) -> dict:
    return {"title": title, "empty": empty, "entries": entries}


def _plan(startup_id, tab: str) -> str:
    return f"/ventures/{startup_id}/plan?tab={tab}"


def _execution(db: Session, startup_id: uuid.UUID) -> Execution:
    saved = documents.current(db, startup_id, "execution")
    return Execution.model_validate(saved.data) if saved else Execution()


def _progress(doc: Execution) -> str:
    if not doc.tasks:
        return "No tasks recorded yet"
    done = sum(t.status == "done" for t in doc.tasks)
    today = date.today().isoformat()
    late = sum(t.status != "done" and bool(t.due) and t.due < today for t in doc.tasks)
    return f"{done} of {len(doc.tasks)} tasks done" + (
        f", {late} overdue" if late else ""
    )


class _Person:
    """The caller with the records several sections read."""

    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user
        self.ventures = sharing_service.list_visible_startups(db, user, 100, 0)
        self.requests = network.list_requests(db, user)
        self.profile = db.get(NetworkProfile, user.id) or network.empty_profile(user)

    def owned(self) -> list[StartupSummary]:
        return [v for v in self.ventures if v.access == "owner"]

    def shared(self) -> list[StartupSummary]:
        return [v for v in self.ventures if v.access != "owner"]

    def asked(self, kind: str, direction: str, *states: str) -> list[dict]:
        return [
            r
            for r in self.requests
            if r["kind"] == kind
            and r["direction"] == direction
            and (not states or r["status"] in states)
        ]

    def request_entries(self, rows: list[dict]) -> list[dict]:
        return [
            _entry(
                r["subject"],
                f"{'From' if r['direction'] == 'received' else 'To'} {r['other']['name']}",
                f"{REQUESTS}&open={r['id']}",
                f"{r['unread']} new" if r["unread"] else r["status"],
            )
            for r in rows
        ]

    def opportunities(self, kind: str) -> list[dict]:
        """Other people's open listings, the ones that share something with this profile
        first, each saying what is shared."""
        me = {
            k: getattr(self.profile, k)
            for k in ("skills", "interests", "industries", "location")
        }
        me["interests"] = [*me["interests"], *self.profile.expertise]
        found = []
        for row in network.search_listings(self.db, self.user, kind=kind):
            if row["owner"]["user_id"] == str(self.user.id):
                continue
            theirs = {**row, "interests": row["skills"]}
            reasons = rules.explain(me, theirs)
            found.append((not reasons, row, reasons))
        found.sort(key=lambda f: f[0])
        return [
            _entry(
                row["title"],
                " ".join([f"{row['owner']['name']}.", *reasons]),
                f"/network?tab=discover&kind={kind}",
            )
            for _, row, reasons in found[:10]
        ]

    def shared_entries(self, tab: str) -> list[dict]:
        return [
            _entry(
                v.name,
                _progress(_execution(self.db, v.id)),
                _plan(v.id, tab),
                "can edit" if v.access == "editor" else "view only",
            )
            for v in self.shared()
        ]


def _founder(p: _Person) -> list[dict]:
    ventures = []
    for v in p.owned():
        saved = [
            label
            for kind, label in PLANS.items()
            if documents.current(p.db, v.id, kind) is not None
        ]
        detail = _progress(_execution(p.db, v.id))
        detail += f". Saved: {', '.join(saved)}" if saved else ". No plans saved yet"
        ventures.append(_entry(v.name, detail, _plan(v.id, "finance")))
    waiting = [
        r
        for r in p.requests
        if (r["direction"] == "received" and r["status"] == "pending")
        or (r["kind"] == "quotation" and r["status"] == "quoted")
    ]
    feedback = [
        _entry(
            f"Feedback from {r['other']['name']}",
            (f["next_steps"] or f["concerns"] or f["strengths"])[:160],
            f"{REQUESTS}&open={r['id']}",
        )
        for r in p.asked("mentorship", "sent", "accepted")
        for f in network.list_feedback(p.db, p.user, uuid.UUID(r["id"]))
        if f["acted_on_at"] is None
    ]
    interest = p.asked("interest", "received")
    summaries = [
        _entry(
            x["title"],
            "Investors interested: "
            f"{sum(r['listing_id'] == x['id'] for r in interest)}",
            "/network?tab=listings",
            x["status"],
        )
        for x in network.my_listings(p.db, p.user)
        if x["kind"] == "venture_summary"
    ]
    suppliers = [
        _entry(
            s["listing"]["title"] if s["listing"] else "A listing no longer available",
            s["note"],
            "/network?tab=suppliers",
        )
        for s in network.saved_suppliers(p.db, p.user)
    ]
    return [
        _section("Your ventures", "Start a venture to begin planning.", ventures),
        _section(
            "Waiting for your answer",
            "No requests or quotes are waiting.",
            p.request_entries(waiting),
        ),
        _section(
            "Mentor feedback to act on",
            "Ask a mentor for feedback from the Network.",
            feedback,
        ),
        _section(
            "Funding summaries you approved",
            "Publish a summary when you want investors to find you.",
            summaries,
        ),
        _section(
            "Saved suppliers", "Save a supplier listing to find it here.", suppliers
        ),
    ]


def _collaborator(p: _Person) -> list[dict]:
    me = p.user.display_name.casefold()
    work = [
        _entry(
            t.title,
            v.name + (f", due {t.due}" if t.due else ""),
            _plan(v.id, "execution"),
            t.status,
        )
        for v in p.shared()
        for t in _execution(p.db, v.id).tasks
        if t.assignee.strip().casefold() == me and t.status != "done"
    ]
    return [
        _section(
            "Assigned to you",
            f"Tasks assigned to “{p.user.display_name}” in a shared venture appear here.",
            work,
        ),
        _section(
            "Ventures shared with you",
            "A founder can share a venture after you both accept a request.",
            p.shared_entries("execution"),
        ),
        _section(
            "Open opportunities",
            "No collaboration has been listed yet.",
            p.opportunities("collaboration"),
        ),
        _section(
            "Collaboration requests",
            "You have not sent or received any.",
            p.request_entries(
                p.asked("collaboration", "received") + p.asked("collaboration", "sent")
            ),
        ),
    ]


def _researcher(p: _Person) -> list[dict]:
    wanted = {
        "a headline": p.profile.headline,
        "expertise": p.profile.expertise,
        "industries": p.profile.industries,
        "publications": p.profile.publications,
    }
    missing = [name for name, value in wanted.items() if not value]
    profile = _entry(
        p.profile.headline or p.user.display_name,
        f"Still empty: {', '.join(missing)}" if missing else "Complete",
        "/network?tab=profile",
        "visible to others" if p.profile.listed else "hidden",
    )
    publications = [
        _entry(x["title"], str(x.get("year") or ""), x.get("url") or "")
        for x in p.profile.publications
    ]
    research = [
        _entry(x["title"], x["summary"][:160], "/network?tab=listings", x["status"])
        for x in network.my_listings(p.db, p.user)
        if x["kind"] == "research"
    ]
    asked = p.asked("research", "received") + p.asked("research", "sent")
    return [
        _section("Your research profile", "", [profile]),
        _section(
            "Your publications",
            "Add publications you wrote to your profile.",
            publications,
        ),
        _section(
            "Commercialisation opportunities",
            "No founder has listed a need yet.",
            p.opportunities("collaboration"),
        ),
        _section(
            "Research you offer", "List work you would like to see used.", research
        ),
        _section(
            "Research requests",
            "You have not sent or received any.",
            p.request_entries(asked),
        ),
        _section(
            "Ventures shared with you",
            "Research tools and evidence open here once a founder shares a venture.",
            p.shared_entries("research"),
        ),
    ]


def _mentor(p: _Person) -> list[dict]:
    mentees = []
    for r in p.asked("mentorship", "received", "accepted"):
        given, acted = p.db.execute(
            select(func.count(), func.count(NetworkFeedback.acted_on_at)).where(
                NetworkFeedback.request_id == uuid.UUID(r["id"])
            )
        ).one()
        mentees.append(
            _entry(
                r["other"]["name"],
                f"{r['subject']}. Feedback given {given}, acted on {acted}",
                f"{REQUESTS}&open={r['id']}",
                f"{r['unread']} new" if r["unread"] else "",
            )
        )
    return [
        _section(
            "Mentorship requests",
            "No one is waiting for an answer.",
            p.request_entries(p.asked("mentorship", "received", "pending")),
        ),
        _section(
            "Ventures to review",
            "Founders choose whether to share a venture with you, view only.",
            p.shared_entries("execution"),
        ),
        _section(
            "People you mentor", "Accept a request to start giving feedback.", mentees
        ),
    ]


def _investor(p: _Person) -> list[dict]:
    sent = p.asked("interest", "sent")
    ready = [r for r in sent if r["status"] == "accepted"]
    return [
        _section(
            "Founder-approved summaries",
            "No founder has published a summary yet.",
            p.opportunities("venture_summary"),
        ),
        _section(
            "Ready to review",
            "When a founder accepts your interest, what they chose to share opens here.",
            p.request_entries(ready),
        ),
        _section(
            "Interest you expressed",
            "No other founder is waiting to answer you."
            if ready
            else "You have not contacted a founder yet.",
            p.request_entries([r for r in sent if r["status"] != "accepted"]),
        ),
    ]


def _supplier(p: _Person) -> list[dict]:
    def quotes(*states: str) -> list[dict]:
        rows = []
        for r in p.asked("quotation", "received", *states):
            ask, offer = r["payload"], r["payload"].get("quote")
            detail = (
                f"{ask.get('item')} × {ask.get('quantity', 1)} for {r['other']['name']}"
            )
            if offer:
                detail += f", you quoted {rupees_text(offer['unit_price'])} each"
            if ask.get("applied_version"):
                detail += ". In their procurement plan"
            rows.append(
                _entry(r["subject"], detail, f"{REQUESTS}&open={r['id']}", r["status"])
            )
        return rows

    listings = [
        _entry(x["title"], x["summary"][:160], "/network?tab=listings", x["status"])
        for x in network.my_listings(p.db, p.user)
    ]
    return [
        _section(
            "Quotation requests to answer", "None are waiting.", quotes("pending")
        ),
        _section("Quotes awaiting a decision", "None are open.", quotes("quoted")),
        _section(
            "Accepted quotes", "Quotes a founder accepts stay here.", quotes("accepted")
        ),
        _section(
            "Your products and services",
            "List what you supply so founders can ask for a quote.",
            listings,
        ),
    ]


_ROLES: dict[str, Callable[[_Person], list[dict]]] = {
    "founder": _founder,
    "collaborator": _collaborator,
    "researcher": _researcher,
    "mentor": _mentor,
    "investor": _investor,
    "supplier": _supplier,
}


def home(db: Session, user: User, role: str) -> dict:
    role = role or user.primary_role
    if role not in network.roles_of(user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Your account does not have that role."
        )
    return {"role": role, "sections": _ROLES[role](_Person(db, user))}


def history(db: Session, user: User, limit: int = 200) -> list[dict]:
    """What was saved in every venture the person can open, newest first."""
    names = {
        v.id: v.name for v in sharing_service.list_visible_startups(db, user, 100, 0)
    }
    doc = VentureDocument
    saved = db.execute(
        select(doc.startup_id, doc.kind, doc.version, doc.summary, doc.created_at)
        .where(doc.startup_id.in_(names), doc.kind.in_(SAVED))
        .order_by(doc.created_at.desc())
        .limit(limit)
    )
    rows = [
        {
            "startup_id": r.startup_id,
            "venture": names[r.startup_id],
            "what": SAVED[r.kind][0],
            "version": r.version,
            "detail": r.summary,
            "at": r.created_at,
            "to": _plan(r.startup_id, SAVED[r.kind][1]),
        }
        for r in saved
    ]
    assessed = db.execute(
        select(Analysis.id, Analysis.startup_id, Analysis.created_at)
        .where(Analysis.startup_id.in_(names), Analysis.status == "COMPLETED")
        .order_by(Analysis.created_at.desc())
        .limit(limit)
    )
    rows += [
        {
            "startup_id": a.startup_id,
            "venture": names[a.startup_id],
            "what": "First assessment",
            "version": None,
            "detail": "",
            "at": a.created_at,
            "to": f"/analyses/{a.id}",
        }
        for a in assessed
    ]
    return sorted(rows, key=lambda r: r["at"], reverse=True)[:limit]
