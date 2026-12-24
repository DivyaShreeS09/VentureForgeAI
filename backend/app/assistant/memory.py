"""Versioned venture memory.

Every change creates a new version of a key; the previous version stays as history. The
language model may only write `ai_suggestion` and `assumption` items and can never replace
something the user said or confirmed.
"""

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.assistant import policy
from app.models.assistant import (
    FACT_KINDS,
    IMPORTANT_FACT_KEYS,
    MODEL_PROVENANCES,
    PROVENANCES,
    USER_PROVENANCES,
    FactProposal,
    VentureFact,
)
from app.services.auth_service import utcnow

_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,59}$")
MAX_VALUE_CHARS = 2000

# Facts the assistant needs before it can plan well, with the reason it gives for asking.
ESSENTIAL_TOPICS: tuple[tuple[str, str], ...] = (
    ("idea", "what the business sells or does"),
    ("target_customers", "who you expect to buy from you"),
    ("budget_inr", "how much money you can start with"),
    ("location", "where it will operate"),
    ("experience", "how much business experience you have"),
)

_LABELS = {
    "confirmed": "confirmed by you",
    "user_provided": "you said",
    "retrieved": "retrieved evidence",
    "calculated": "calculated",
    "ai_suggestion": "AI suggestion, not verified",
    "assumption": "assumption, not verified",
}


class InvalidMemory(ValueError):
    """Raised for invalid memory input (bad key, kind, provenance or value)."""


def normalize_key(raw: str) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")
    if not _KEY_PATTERN.match(key):
        raise InvalidMemory("A memory key must be 2-60 letters, digits or underscores.")
    return key


def current_facts(db: Session, startup_id: uuid.UUID) -> list[VentureFact]:
    return list(
        db.scalars(
            select(VentureFact)
            .where(VentureFact.startup_id == startup_id, VentureFact.is_current)
            .order_by(VentureFact.key)
        )
    )


def current_fact(db: Session, startup_id: uuid.UUID, key: str) -> VentureFact | None:
    return db.scalar(
        select(VentureFact).where(
            VentureFact.startup_id == startup_id,
            VentureFact.key == key,
            VentureFact.is_current,
        )
    )


def history(db: Session, startup_id: uuid.UUID, key: str) -> list[VentureFact]:
    return list(
        db.scalars(
            select(VentureFact)
            .where(VentureFact.startup_id == startup_id, VentureFact.key == key)
            .order_by(VentureFact.version.desc())
        )
    )


# The message being answered, kept on the session for the length of a turn. Every write below
# checks it, so no tool or model answer can get past a request not to save something.
_TURN_TEXT = "turn_text"


def set_turn_text(db: Session, text: str | None) -> None:
    db.info[_TURN_TEXT] = text


def _refuse_if_kept_out(db: Session, quote: str | None) -> None:
    text = db.info.get(_TURN_TEXT)
    if text and policy.kept_out(text, quote):
        raise InvalidMemory("The person asked for this not to be saved.")


@dataclass(frozen=True)
class WriteResult:
    fact: VentureFact
    changed: bool
    # True when the write was refused because it would replace something the user said.
    blocked: bool = False


def write_fact(
    db: Session,
    startup_id: uuid.UUID,
    key: str,
    value: str,
    *,
    provenance: str,
    kind: str = "fact",
    user_id: uuid.UUID | None = None,
    source: str | None = None,
    quote: str | None = None,
    from_model: bool = False,
) -> WriteResult:
    """Create the first version of a key or a new version of it.

    With `from_model`, only model provenances are accepted and an existing item the user
    said or confirmed is left untouched.
    """
    _refuse_if_kept_out(db, quote)
    key = normalize_key(key)
    value = value.strip()
    if not value or len(value) > MAX_VALUE_CHARS:
        raise InvalidMemory(f"A memory value must be 1-{MAX_VALUE_CHARS} characters.")
    if provenance not in PROVENANCES:
        raise InvalidMemory(f"Unknown provenance: {provenance}")
    if kind not in FACT_KINDS:
        raise InvalidMemory(f"Unknown kind: {kind}")
    if from_model and provenance not in MODEL_PROVENANCES:
        raise InvalidMemory("The assistant may only record suggestions or assumptions.")

    existing = current_fact(db, startup_id, key)
    if existing is not None:
        if from_model and existing.provenance in USER_PROVENANCES:
            return WriteResult(existing, changed=False, blocked=True)
        if existing.value == value and existing.provenance == provenance:
            return WriteResult(existing, changed=False)
        existing.is_current = False
        db.flush()  # free the key before the new version is inserted
    fact = VentureFact(
        startup_id=startup_id,
        key=key,
        kind=kind,
        value=value,
        provenance=provenance,
        source=source,
        quote=quote,
        version=(existing.version + 1) if existing is not None else 1,
        is_current=True,
        created_by=user_id,
        created_at=utcnow(),
    )
    db.add(fact)
    db.flush()
    return WriteResult(fact, changed=True)


def _same(a: str, b: str) -> bool:
    return (
        re.sub(r"\W+", " ", a).strip().lower() == re.sub(r"\W+", " ", b).strip().lower()
    )


def _is_refinement(key: str, old: str, new: str) -> bool:
    """The new wording only adds detail to (or drops detail from) the old one, as in
    "open a cafe" and "open a cafe near a college". Amounts are never refinements."""
    if key.endswith("_inr"):
        return False
    a = re.sub(r"\W+", " ", old).strip().lower()
    b = re.sub(r"\W+", " ", new).strip().lower()
    return bool(a and b and (a in b or b in a))


@dataclass(frozen=True)
class StatementResult:
    """What happened to something the user stated: "written", "unchanged" or "proposed"."""

    status: str
    fact: VentureFact | None = None
    proposal: FactProposal | None = None


def record_statement(
    db: Session,
    startup_id: uuid.UUID,
    key: str,
    value: str,
    *,
    user_id: uuid.UUID,
    source: str,
    quote: str,
    kind: str = "fact",
    is_correction: bool = False,
) -> StatementResult:
    """Store something the user said, without silently replacing what they said before.

    A new topic, or one the assistant only assumed, is written. A different value for a topic
    the user already stated or confirmed is written only when they said it was a correction,
    or when the topic is not an important one, or when the new wording merely refines the old.
    Otherwise it is held as a proposal for the person to apply or dismiss."""
    key = normalize_key(key)
    existing = current_fact(db, startup_id, key)
    if existing is not None and existing.provenance in USER_PROVENANCES:
        if _same(existing.value, value):
            return StatementResult("unchanged", existing)
        if (
            not is_correction
            and key in IMPORTANT_FACT_KEYS
            and not _is_refinement(key, existing.value, value)
        ):
            return StatementResult(
                "proposed",
                proposal=_propose(
                    db, startup_id, existing, value, user_id, source, quote
                ),
            )
    result = write_fact(
        db,
        startup_id,
        key,
        value,
        provenance="user_provided",
        kind=kind,
        user_id=user_id,
        source=source,
        quote=quote,
    )
    return StatementResult("written" if result.changed else "unchanged", result.fact)


def _propose(
    db: Session,
    startup_id: uuid.UUID,
    existing: VentureFact,
    value: str,
    user_id: uuid.UUID,
    source: str,
    quote: str,
) -> FactProposal:
    _refuse_if_kept_out(db, quote)
    pending = pending_proposals(db, startup_id, existing.key)
    for older in pending:
        if _same(older.proposed_value, value):
            return older  # already waiting; do not ask twice
        older.status = "superseded"
        older.resolved_at = utcnow()
    proposal = FactProposal(
        startup_id=startup_id,
        key=existing.key,
        proposed_value=value.strip()[:MAX_VALUE_CHARS],
        current_value=existing.value,
        current_version=existing.version,
        quote=quote,
        source=source,
        status="pending",
        created_by=user_id,
        created_at=utcnow(),
    )
    db.add(proposal)
    db.flush()
    return proposal


def pending_proposals(
    db: Session, startup_id: uuid.UUID, key: str | None = None
) -> list[FactProposal]:
    query = select(FactProposal).where(
        FactProposal.startup_id == startup_id, FactProposal.status == "pending"
    )
    if key is not None:
        query = query.where(FactProposal.key == key)
    return list(db.scalars(query.order_by(FactProposal.created_at)))


def get_proposal(
    db: Session, startup_id: uuid.UUID, proposal_id: uuid.UUID
) -> FactProposal | None:
    return db.scalar(
        select(FactProposal).where(
            FactProposal.id == proposal_id, FactProposal.startup_id == startup_id
        )
    )


class StaleProposal(ValueError):
    """The fact changed after the proposal was made, so applying it could undo a newer edit."""


def apply_proposal(
    db: Session, proposal: FactProposal, user_id: uuid.UUID
) -> VentureFact:
    """The person agrees: the proposed value becomes a new, confirmed version."""
    if proposal.status != "pending":
        raise InvalidMemory("This change was already decided.")
    existing = current_fact(db, proposal.startup_id, proposal.key)
    if existing is not None and existing.version != proposal.current_version:
        raise StaleProposal(
            "This item changed after the suggestion was made; review it again."
        )
    fact = write_fact(
        db,
        proposal.startup_id,
        proposal.key,
        proposal.proposed_value,
        provenance="confirmed",
        user_id=user_id,
        source=f"{proposal.source}; change confirmed by the user",
        quote=proposal.quote,
    ).fact
    proposal.status = "applied"
    proposal.resolved_at = utcnow()
    return fact


def dismiss_proposal(db: Session, proposal: FactProposal) -> None:
    if proposal.status != "pending":
        raise InvalidMemory("This change was already decided.")
    proposal.status = "dismissed"
    proposal.resolved_at = utcnow()


def restore_version(
    db: Session, startup_id: uuid.UUID, key: str, version: int, user_id: uuid.UUID
) -> VentureFact | None:
    """Roll a key back by writing an old version's value as a new version; nothing in the
    history is rewritten."""
    old = db.scalar(
        select(VentureFact).where(
            VentureFact.startup_id == startup_id,
            VentureFact.key == key,
            VentureFact.version == version,
        )
    )
    if old is None:
        return None
    return write_fact(
        db,
        startup_id,
        key,
        old.value,
        provenance=old.provenance,
        kind=old.kind,
        user_id=user_id,
        source=f"restored from version {old.version}",
        quote=old.quote,
    ).fact


def confirm_fact(
    db: Session, startup_id: uuid.UUID, key: str, user_id: uuid.UUID
) -> VentureFact | None:
    """The user confirms the current value; this is the only way an assumption or
    suggestion becomes a confirmed fact."""
    existing = current_fact(db, startup_id, key)
    if existing is None:
        return None
    if existing.provenance == "confirmed":
        return existing
    return write_fact(
        db,
        startup_id,
        key,
        existing.value,
        provenance="confirmed",
        kind=existing.kind,
        user_id=user_id,
        source=f"confirmed version {existing.version}",
    ).fact


def delete_key(db: Session, startup_id: uuid.UUID, key: str) -> int:
    """Remove a key, all of its history and any change waiting for a decision."""
    db.execute(
        delete(FactProposal).where(
            FactProposal.startup_id == startup_id, FactProposal.key == key
        )
    )
    result = db.execute(
        delete(VentureFact).where(
            VentureFact.startup_id == startup_id, VentureFact.key == key
        )
    )
    return result.rowcount or 0


def known_topics(facts: list[VentureFact]) -> set[str]:
    """Keys the user has actually supplied or confirmed (assumptions do not count)."""
    return {f.key for f in facts if f.provenance in USER_PROVENANCES}


def missing_essentials(
    facts: list[VentureFact], skipped: list[str]
) -> list[tuple[str, str]]:
    known = known_topics(facts)
    if "startup_budget" in known:  # a range or a limit answers the question too
        known.add("budget_inr")
    digital = any(
        f.key in ("business_type", "venture_type", "business_mode")
        and re.search(r"digital|online|software|app|saas", f.value, re.I)
        for f in facts
    )
    out = []
    for key, reason in ESSENTIAL_TOPICS:
        if key in known or key in skipped:
            continue
        if key == "location" and digital:
            continue
        out.append((key, reason))
    return out


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def render_for_prompt(
    facts: list[VentureFact], query: str, budget_tokens: int
) -> tuple[str, int]:
    """Memory as prompt text within a token budget, and how many items were left out.

    Things the user said come first, then calculated results and evidence, then unverified
    items; within a group, items related to the user's latest message come first.
    """
    order = {
        "confirmed": 0,
        "user_provided": 0,
        "calculated": 1,
        "retrieved": 1,
        "assumption": 2,
        "ai_suggestion": 2,
    }
    wanted = _words(query)

    def rank(f: VentureFact) -> tuple[int, int, str]:
        overlap = len(wanted & _words(f"{f.key.replace('_', ' ')} {f.value}"))
        return (order.get(f.provenance, 3), -overlap, f.key)

    lines: list[str] = []
    used = 0
    omitted = 0
    for fact in sorted(facts, key=rank):
        line = f"- {fact.key}: {fact.value} [{_LABELS[fact.provenance]}]"
        cost = _estimate_tokens(line)
        if used + cost > budget_tokens:
            omitted += 1
            continue
        lines.append(line)
        used += cost
    return "\n".join(lines), omitted
