"""What a venture should look at next, from its founder's answers and what its idea involves.

The dashboard, the blueprint, the studios, the checkup and the assistant all read this, so they
agree about what matters for a venture. Nothing is locked: it recommends, it never hides."""

import uuid

from sqlalchemy.orm import Session

from app.ai.schemas import VentureReading
from app.analysis import discovery, nature
from app.assistant import memory
from app.geo import categories
from app.models.startup import Startup
from app.schemas.discovery import Discovery
from app.services import documents

KIND = "nature"
_STUDIOS = {
    "space": "Lay out your space in 3D",
    "product": "Design your product in 3D",
    "software": "Sketch your app's screens",
}


def answers_of(startup: Startup) -> Discovery | None:
    saved = (startup.market_evidence or {}).get("discovery")
    return Discovery.model_validate(saved) if saved else None


def _reading(db: Session, startup: Startup) -> VentureReading | None:
    row = documents.current(db, startup.id, KIND)
    if row and row.data["description"] == startup.description:
        return VentureReading.model_validate(row.data["reading"])
    return None


def described(db: Session, startup: Startup, ask: bool = False) -> dict:
    """What kind of venture this is. With `ask`, a description not read yet is read now."""
    reading = _reading(db, startup)
    if reading is None and ask:
        answers = answers_of(startup)
        # A description put together from the answers says nothing the answers do not.
        if answers is None or answers.has_idea:
            reading = nature.read(startup.description)
        if reading:
            data = {
                "description": startup.description,
                "reading": reading.model_dump(),
            }
            documents.save(db, startup.id, KIND, data, reading.label, None)
    return nature.describe(startup.description, startup.market_evidence, reading)


def venture_text(db: Session, startup: Startup) -> str:
    """What the venture is, in the founder's own words.

    The answer "a physical business" says nothing about the idea, so it is left out."""
    known = {f.key: f.value.strip() for f in memory.current_facts(db, startup.id)}
    idea = known.get("idea") or startup.description.strip()
    kind = known.get("business_type", "")
    generic = set(kind.split(", ")) <= {"", *discovery.TYPES.values()}
    if generic or kind.casefold() in idea.casefold():
        return idea
    return f"{idea.rstrip('.')}. {kind}"


def place_kinds(db: Session, startup: Startup, text: str = "") -> dict:
    """Kinds of mapped place for the venture, from `text` or else its own description, read
    together with the founder's discovery answers."""
    said = text.strip() or venture_text(db, startup)
    d = answers_of(startup)
    needs = described(db, startup)["needs"] or {}

    def kinds(words: str) -> dict:
        return categories.suggest_roles(
            f"{words}. {d.customers_other}" if d else words,
            d.customers if d else (),
            bool(needs.get("software"))
            and not (needs.get("space") or needs.get("product")),
            bool(d and "manufacturing" in d.operating),
        )

    signals = kinds(said)
    if not text.strip() and not signals["competitors"]:
        # A short remembered idea can say less than the description it came from.
        fuller = kinds(startup.description)
        signals = fuller if fuller["competitors"] else signals
    return {"description": said, "signals": signals}


def understand(description: str, d: Discovery) -> dict:
    found = nature.describe(
        description,
        {"discovery": d.model_dump()},
        nature.read(description) if d.has_idea else None,
    )
    return {
        "label": found["label"] if found["needs"] else None,
        "workspaces": nature.workspaces(found),
        "reach": found.get("reach", ""),
        "suppliers": found.get("suppliers", ""),
    }


def _step(title: str, why: str, to: str) -> dict:
    return {"title": title, "why": why, "to": to}


# The record each first-time step leaves behind; once it is saved the step is finished.
_LEAVES = {
    "Work out what it costs": "finance",
    "List what you need to buy": "procurement",
    "Build your launch plan": "execution",
    "Plan the build": "execution",
    _STUDIOS["space"]: "design_scene",
    _STUDIOS["product"]: "design_product",
    _STUDIOS["software"]: "design_software",
}


def next_steps(
    startup_id: uuid.UUID,
    d: Discovery | None,
    needs: dict | None,
    saved: frozenset[str] | set[str] = frozenset(),
) -> list:
    """Up to four places to go, in the order the founder's own priorities put them.

    Work whose record is already `saved` is not suggested again."""
    needs = needs or {}

    def plan(tab: str) -> str:
        return f"/ventures/{startup_id}/plan?tab={tab}"

    assistant = f"/ventures/{startup_id}/assistant"
    # With a team already, what is missing is more likely a supplier than a person.
    supplier = d and "team" in d.resources and needs.get("procurement")
    network = f"/network?kind={'supplier' if supplier else 'collaboration'}"
    studios = [
        _step(title, "You want to design it", plan(f"design&studio={studio}"))
        for studio, title in _STUDIOS.items()
        if needs.get(studio)
        # Someone who makes a thing designs the thing; the workshop is only where it is made.
        and not (studio == "space" and needs.get("product"))
    ]
    where = d.location_need if d else None
    location = _step(
        "Compare your locations" if where == "comparing" else "Look at the area",
        "See mapped customers and competitors nearby",
        plan("location"),
    )
    by_priority = {
        "find_idea": [
            _step(
                "Explore ideas with the assistant",
                "It compares options against your budget and resources",
                assistant,
            )
        ],
        "understand_market": [location] * bool(needs.get("location"))
        + [
            _step(
                "Read the research on your market",
                "Published studies on your customers and field",
                plan("research"),
            )
        ],
        "evaluate_costs": [
            _step(
                "Work out what it costs",
                "Your own prices and costs give the capital needed and break-even",
                plan("finance"),
            )
        ],
        "design": studios,
        "build": [
            *(s for s in studios if "studio=space" not in s["to"]),
            _step(
                "Plan the build", "Turn the first version into tasks", plan("launch")
            ),
        ],
        "find_partners": [
            _step("Find a supplier", "Ask listed suppliers for quotes", network)
            if supplier
            else _step(
                "Find people to work with",
                "Search collaborators, mentors and investors",
                network,
            )
        ]
        + [
            _step(
                "List what you need to buy",
                "Quotes compare better against a list",
                plan("procurement"),
            )
        ]
        * bool(needs.get("procurement")),
        "launch": [
            _step("Build your launch plan", "Milestones and tasks", plan("launch"))
        ],
        "grow": [
            _step(
                "Check how the venture is doing",
                "The checkup reads your own records",
                plan("overview"),
            ),
            _step(
                "Test a change in Finance",
                "Try a price or cost before you commit",
                plan("finance"),
            ),
        ],
    }
    wanted = [p for p in (d.priorities if d else []) if p in by_priority]
    if not wanted:
        # Undecided: go by how far along the venture is.
        stage = d.stage if d else None
        if stage in ("operating", "expanding"):
            wanted = ["grow", "find_partners"]
        elif stage in ("building", "launching"):
            wanted = ["build", "launch", "evaluate_costs"]
        elif stage == "exploring" or (d and not d.has_idea):
            wanted = ["find_idea", "understand_market"]
        else:
            wanted = ["understand_market", "evaluate_costs", "design"]
    if d and d.budget and d.budget.kind == "unsure" and "evaluate_costs" not in wanted:
        wanted.append("evaluate_costs")  # they asked for help estimating
    if d and where == "find" and "understand_market" not in wanted:
        wanted.insert(1, "understand_market")
    steps: list[dict] = []
    for priority in wanted:
        steps += [
            s
            for s in by_priority[priority]
            if s not in steps and _LEAVES.get(s["title"]) not in saved
        ]
    return steps[:4] or by_priority["grow"]


def guide(db: Session, startup: Startup, ask: bool = False) -> dict:
    found = described(db, startup, ask)
    d = answers_of(startup)
    saved = {k for k in _LEAVES.values() if documents.current(db, startup.id, k)}
    return {
        "label": found["label"] if found.get("needs") else None,
        # Without a reading the label is only a broad trade, too wide to search with.
        "topic": found["label"] if nature.was_read(found) else None,
        "workspaces": nature.workspaces(found),
        "next_steps": next_steps(startup.id, d, found["needs"], saved),
        "answers": discovery.answers(d) if d else [],
        "discovery": d.model_dump() if d else None,
    }


def for_assistant(db: Session, startup: Startup) -> str:
    """The same in a few plain lines for the assistant's instructions."""
    found = described(db, startup)
    d = answers_of(startup)
    lines = []
    if names := [w for w in nature.workspaces(found) if w not in nature.ALWAYS]:
        lines.append(f"Workspaces that fit this venture: {', '.join(names)}.")
    if found.get("needs"):
        if missing := [k for k, needed in found["needs"].items() if not needed]:
            lines.append(
                f"It does not seem to need: {', '.join(missing)}. Do not bring these up "
                "unless asked."
            )
    if d:
        rows = discovery.answers(d)
        wants = [
            f"{r['topic']}: {r['value']}" for r in rows if r["standing"] == "preference"
        ]
        undecided = [r["topic"].lower() for r in rows if r["standing"] == "open"]
        if wants:
            lines.append(
                f"What the founder wants (not settled facts): {'; '.join(wants)}."
            )
        if undecided:
            lines.append(
                f"Undecided: {', '.join(undecided)}. Offer options when one of these "
                "matters; never state it as decided."
            )
    return "\n".join(lines)


def remember(
    db: Session, startup: Startup, user_id: uuid.UUID, before: Discovery | None = None
) -> None:
    """Keep the decided answers in the venture's memory, where every workspace looks.

    Only answers that changed are written, so a fact corrected elsewhere since is kept."""
    d = answers_of(startup)
    old = discovery.facts(before) if before else {}
    new = discovery.facts(d) if d else {}
    for key, value in new.items():
        if old.get(key) != value:
            memory.write_fact(
                db,
                startup.id,
                key,
                value,
                provenance="user_provided",
                user_id=user_id,
                source="discovery",
            )
    for key in old.keys() - new.keys():
        fact = memory.current_fact(db, startup.id, key)
        if fact and fact.source == "discovery":
            memory.delete_key(db, startup.id, key)
