"""Gathers a venture's saved records for the Blueprint and keeps the versions people save of it.

The Blueprint is read from the records each time, so it cannot disagree with Finance, the launch
plan or a studio. Saving stores the document as it stood, together with the founder's own
introduction."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import blueprint as document
from app.analysis import (
    design_product,
    design_scene,
    design_software,
    execution,
    location_evidence,
)
from app.analysis import position as standpoint
from app.analysis import readiness as levels
from app.analysis.financial_model import rupees_text
from app.assistant import extraction, memory
from app.models.analysis import Analysis
from app.models.startup import Startup
from app.models.user import User
from app.schemas.venture_plans import FinanceDocument
from app.services import (
    design_modes,
    design_procurement,
    documents,
    evidence,
    guidance,
    ideas,
    location,
    planning,
)
from app.services.auth_service import audit

KIND = "blueprint"
SOURCES = "sources"


def sources(db: Session, startup_id: uuid.UUID) -> list[dict]:
    """Publications and patents the founder kept from Research."""
    saved = documents.current(db, startup_id, SOURCES)
    return saved.data["items"] if saved else []


def _assessment(db: Session, startup_id: uuid.UUID) -> Analysis | None:
    return db.scalars(
        select(Analysis)
        .where(Analysis.startup_id == startup_id, Analysis.status == "COMPLETED")
        .order_by(Analysis.created_at.desc())
        .limit(1)
    ).first()


def _day_if_older(
    db: Session, startup: Startup, analysis: Analysis | None
) -> str | None:
    """The day of the assessment, if the idea or a saved record has changed since."""
    if analysis is None:
        return None
    saved = documents.last_saved(db, startup.id)
    changed = max(startup.updated_at, saved) if saved else startup.updated_at
    return (
        analysis.created_at.date().isoformat()
        if changed > analysis.updated_at
        else None
    )


_VENUE = {"generic": "space", "cafe": "café"}


def _designs(db: Session, startup_id: uuid.UUID) -> list[dict]:
    """Saved designs only: a suggestion nobody approved is not part of the plan."""
    found = []
    if row := documents.current(db, startup_id, "design_scene"):
        scene = design_scene.Scene.model_validate(row.data)
        problems = len(design_scene.check(scene))
        found.append(
            {
                "studio": "space",
                "text": f"Space: {scene.room.width:g} × {scene.room.depth:g} m "
                f"{_VENUE.get(scene.venue, scene.venue)} with {len(scene.objects)} objects",
                "detail": _state("space", row.version, problems),
            }
        )
    # A product whose parts were all removed has no shape to describe.
    saved = design_modes.current(design_modes.PRODUCT, db, startup_id)
    if saved and saved[0].parts:
        product, version = saved
        size = " × ".join(f"{x:.0f}" for x in design_product.overall(product))
        parts = sum(p.quantity for p in product.parts)
        # As the studio counts them, with the prices the purchase list has.
        problems = design_modes.product_extra(product, db, startup_id)["issues"]
        found.append(
            {
                "studio": "product",
                "text": f"Product: {product.name}, {size} mm, {parts} parts",
                "detail": _state("product", version, len(problems)),
            }
        )
    if saved := design_modes.current(design_modes.SOFTWARE, db, startup_id):
        app, version = saved
        found.append(
            {
                "studio": "software",
                "text": f"App: {app.name}, {len(app.screens)} screens and "
                f"{len(app.journeys)} journeys",
                "detail": _state("software", version, len(design_software.check(app))),
            }
        )
    return found


def _design_gaps(db: Session, startup_id: uuid.UUID) -> list[dict]:
    """What a saved design still lacks before it could work, however good it looks."""
    return _product_gaps(db, startup_id) + _software_gaps(db, startup_id)


def _software_gaps(db: Session, startup_id: uuid.UUID) -> list[dict]:
    view = design_modes.view(design_modes.SOFTWARE, db, startup_id)
    if not view["document"]:
        return []
    name, needs = view["document"]["name"], view["needs"]
    missing = [n["name"].lower() for n in needs if n["state"] == "missing"]
    reviews = [n["name"].lower() for n in needs if n["state"] == "to_test"]
    gaps = []
    if missing:
        absent = "; ".join(missing)
        gaps.append(
            {
                "text": f"The {name} design does not show yet: {absent}.",
                "detail": "The screens are drawn, but these decide whether real records are "
                "safe in it. Add them in the Product plan.",
                "tab": "design&studio=software",
            }
        )
    if reviews:
        unseen = ", ".join(reviews)
        gaps.append(
            {
                "text": f"Nobody has reviewed {name} for: {unseen}.",
                "detail": "Screens and a data model do not show this. Use made-up records "
                "until a qualified person has looked.",
                "tab": "design&studio=software",
            }
        )
    return gaps


def _product_gaps(db: Session, startup_id: uuid.UUID) -> list[dict]:
    view = design_modes.view(design_modes.PRODUCT, db, startup_id)
    if not view["document"]:
        return []
    name, needs = view["document"]["name"], view["needs"]
    missing = [n["name"] for n in needs if n["state"] == "missing"]
    tests = [n["name"] for n in needs if n["state"] == "to_test"]
    gaps = []
    if missing:
        gaps.append(
            {
                "text": f"The {name} design has no {_listed(missing)}.",
                "detail": "The shape is drawn, but it cannot work without them. Add them to "
                "the design or the purchase list.",
                "tab": "design",
            }
        )
    if tests:
        untested = ", ".join(tests).lower()
        gaps.append(
            {
                "text": f"Nobody has tested the {name} for: {untested}.",
                "detail": "A drawing does not show this. A prototype or a qualified person "
                "has to.",
                "tab": "design",
            }
        )
    return gaps


def _listed(names: list[str]) -> str:
    low = [n[0].lower() + n[1:] for n in names]
    return low[0] if len(low) == 1 else ", ".join(low[:-1]) + " or " + low[-1]


# What each studio's own checks look at. None of them is an engineer's or a lawyer's check.
_CLEAR = {
    "space": "No layout conflicts detected.",
    "product": "No geometric conflicts detected.",
    "software": "No broken links or unreachable screens detected.",
}


def _state(studio: str, version: int, problems: int) -> str:
    found = _CLEAR[studio]
    if problems == 1:
        found = f"{problems} thing to look at in the studio."
    elif problems:
        found = f"{problems} things to look at in the studio."
    return f"Version {version}. {found}"


def standing(db: Session, startup_id: uuid.UUID) -> str:
    """Where the saved records stand, as the Overview and this document show it, in a few
    lines for the assistant. Comparisons are made here, not left to the model."""
    lines = _told(position(db, db.get(Startup, startup_id)))
    lines += [
        f"{'Not ready' if c['status'] == 'gap' else 'To watch'}, {c['area']}: "
        f"{c['found']}"
        for c in planning.venture_checkup(db, startup_id)
        if c["status"] in ("gap", "watch")
    ]
    finance = planning.finance_view(db, startup_id)
    fit = finance.result.get("fit_to_budget") or {}
    if fit.get("reduce_first"):
        lines.append(
            "To close the opening shortfall, first price a smaller, used or rented version "
            "of the largest set-up costs: "
            + ", ".join(
                f"{x['name']} {rupees_text(x['amount'])}" for x in fit["reduce_first"]
            )
            + ". Cutting reserves comes last."
        )
    if steps := fit.get("steps"):
        lines.append(
            "What closes the opening shortfall, in order (more sales or higher prices do "
            "not, as they come after opening): "
            + "; then ".join(
                f"{s['action']}, saving {rupees_text(s['saves'])}, which leaves "
                f"{rupees_text(s['needed_after'])} needed"
                + (" but a thinner safety margin" if s["reduces_safety_margin"] else "")
                for s in steps
            )
            + "."
        )
    differ = _conflicts(db, startup_id, finance.result if finance.saved else None)
    lines += [f"Records that disagree: {c['text']}" for c in differ]
    if not differ:
        lines.append("No two saved records were found to contradict each other.")
    for key in documents.keys(db, startup_id, "location_search"):
        snapshot = location.saved_view(db, startup_id, key)["snapshot"]
        lines += _compared(snapshot["areas"], snapshot["radius_m"])
    if plan := documents.current(db, startup_id, "execution"):
        doc = execution.Execution.model_validate(plan.data)
        lines += [
            f'{f.source or "Someone"} said on {f.on}: "{f.text}" ({f.sentiment})'
            for f in doc.feedback[-5:]
        ]
        lines += [
            f"Tested: {e.hypothesis} Result: {e.result}"
            for e in doc.experiments[-5:]
            if e.result
        ]
    return "\n".join(f"- {line}" for line in lines)


def conflict_checks(db: Session, startup_id: uuid.UUID) -> list[dict]:
    """The same contradictions, as rows for the Overview."""
    finance = planning.finance_view(db, startup_id)
    return [
        {
            "area": "Records that disagree",
            "status": "watch",
            "found": c["text"],
            "why": "When two records differ, one of them is out of date.",
            "based_on": "Your saved design, procurement list and finance plan",
            "next": "Open it, compare the two and keep the right one.",
            "tab": c["tab"],
        }
        for c in _conflicts(db, startup_id, finance.result if finance.saved else None)
    ]


def _compared(areas: list[dict], radius_m: int) -> list[str]:
    """One line for each kind of place, the area with the most first."""
    lines = []
    for role, title in location_evidence.ROLE_TITLES.items():
        counts = [
            (a["profile"]["roles"][role]["count"], a["label"])
            for a in areas
            if role in a["profile"]["roles"]
        ]
        if counts:
            counts.sort(key=lambda c: -c[0])
            most, least = counts[0], counts[-1]
            listed = ", ".join(f"{label} {n}" for n, label in counts)
            verdict = (
                f"{most[1]} has the most" if most[0] > least[0] else "no difference"
            )
            lines.append(
                f"{title.capitalize()} within {radius_m} m: {listed} ({verdict})."
            )
    return lines


def _conflicts(db: Session, startup_id: uuid.UUID, finance: dict | None) -> list[dict]:
    """Places where two saved records cannot both be right."""
    twice = ((finance or {}).get("procurement_included") or {}).get("counted_twice", [])
    found = [
        {
            "text": f"“{d['cost']}” in Finance and “{d['item']}” in Procurement look like "
            "the same cost, so it may be counted twice.",
            "tab": "finance",
        }
        for d in twice
    ]
    planned = ((finance or {}).get("capital") or {}).get("available")
    for fact in memory.current_facts(db, startup_id):
        if fact.key != "startup_budget" or not (fact.source or "").startswith(
            "message:"
        ):
            continue
        told = extraction.parse_inr(fact.value)
        if planned and told and told != planned:
            found.append(
                {
                    "text": f"You told the assistant {rupees_text(told)}, but Finance has "
                    f"{rupees_text(planned)} available.",
                    "tab": "finance",
                }
            )
    if not documents.current(db, startup_id, "procurement"):
        return found
    for source, name in (("space", "space"), ("product", "product")):
        try:
            changes = design_procurement.view(db, startup_id, source)["changes"]
        except ValueError:  # nothing is designed there
            continue
        differ = sum(c["action"] != "unchanged" for c in changes)
        if differ:
            found.append(
                {
                    "text": f"The {name} design and the procurement list differ on "
                    f"{differ} {'item' if differ == 1 else 'items'}.",
                    "tab": f"design&studio={source}",
                }
            )
    return found


def _told(p: dict) -> list[str]:
    """The position in lines for the assistant."""
    step = p["next"]
    lines = [
        f"Direction: {p['direction']['title']}. Why: "
        + " ".join(x["text"] for x in p["direction"]["reasons"]),
        f"What would change it: {p['direction']['changes_if']}",
        f"Demand: {p['demand']['title']}. {p['demand']['does_not_show']}",
        f"Next: {step['title']}. {step['why']} Done when: {step['done_when']}",
    ]
    lines += [f"Another way: {a['text']} {a['detail']}" for a in p["alternatives"]]
    lines += [f"Unresolved: {x['text']} {x['detail']}" for x in p["unresolved"]]
    return lines


def position(db: Session, startup: Startup) -> dict:
    """Where the venture stands, as every workspace shows it."""
    return gather(db, startup)["position"]


def gather(db: Session, startup: Startup) -> dict:
    records = _records(db, startup)
    records["position"] = standpoint.read(records)
    return records


def _records(db: Session, startup: Startup) -> dict:
    sid = startup.id
    guide = guidance.guide(db, startup)
    needs = guidance.described(db, startup).get("needs") or {}
    saved_finance = documents.current(db, sid, "finance")
    finance = None
    units = None
    procured = planning.load_procurement(db, sid)
    if saved_finance:
        inputs = FinanceDocument.model_validate(saved_finance.data)
        finance = planning.finance_result(inputs, procured)
        units = inputs.inputs.units_per_month
    saved_plan = documents.current(db, sid, "execution")
    plan = execution.Execution.model_validate(saved_plan.data if saved_plan else {})
    analysis = _assessment(db, sid)
    ready = documents.current(db, sid, "readiness")
    return {
        "name": startup.name,
        "description": startup.description,
        "kind": guide["label"],
        "answers": guide["answers"],
        "facts": [
            {
                "name": f.key.replace("_", " ").capitalize(),
                "value": f.value,
                "provenance": f.provenance,
            }
            for f in memory.current_facts(db, sid)
            # What a tool worked out or looked up in a chat is out of date once the plans
            # change; Finance and Location hold the current figures.
            if f.source != "discovery"
            and f.provenance not in ("calculated", "retrieved")
        ],
        "assessment": (analysis.business_plan if analysis else None) or {},
        "assessed": _day_if_older(db, startup, analysis),
        "designs": _designs(db, sid),
        "finance": finance,
        "ideas": ideas.current(db, sid),
        "growth": ((analysis.strategic_opportunity if analysis else None) or {}).get(
            "future_expansion"
        )
        or [],
        "units_per_month": units,
        "procurement": planning.procurement_result(procured) if procured else None,
        "plan": plan,
        "summary": execution.summary(plan),
        "searches": [
            view
            for key in documents.keys(db, sid, "location_search")
            if (view := location.saved_view(db, sid, key))
        ],
        "sources": sources(db, sid),
        "files": evidence.listing(db, sid),
        "readiness": levels.assess(
            levels.Readiness.model_validate(ready.data),
            evidence.count_by_level(db, sid),
        )
        if ready
        else None,
        "needs": needs,
        "design_gaps": _design_gaps(db, sid),
        "conflicts": _conflicts(db, sid, finance),
        "needs_place": bool(needs.get("location")),
        "needs_buying": bool(needs.get("procurement")),
    }


def view(db: Session, startup: Startup) -> dict:
    built = document.assemble(gather(db, startup))
    rows = documents.history(db, startup.id, KIND)
    assessment = _assessment(db, startup.id)
    return {
        "document": built,
        "basis": document.tally(built),
        "introduction": rows[0].data["introduction"] if rows else "",
        "assessment_id": assessment.id if assessment else None,
        "versions": [
            {"version": r.version, "created_at": r.created_at, "summary": r.summary}
            for r in rows
        ],
        "changed": not rows or rows[0].data["document"] != built,
    }


def save(
    db: Session,
    startup: Startup,
    user: User,
    introduction: str,
    summary: str,
    base: int | None = None,
) -> dict:
    built = document.assemble(gather(db, startup))
    data = {"document": built, "introduction": introduction}
    documents.save(db, startup.id, KIND, data, summary or "Saved", user.id, base=base)
    audit(db, "blueprint.saved", user.id, "startup", startup.id)
    return view(db, startup)


def version(db: Session, startup: Startup, number: int) -> dict | None:
    row = next(
        (r for r in documents.history(db, startup.id, KIND) if r.version == number),
        None,
    )
    if row is None:
        return None
    return {
        **row.data,
        "basis": document.tally(row.data["document"]),
        "version": row.version,
        "created_at": row.created_at,
    }
