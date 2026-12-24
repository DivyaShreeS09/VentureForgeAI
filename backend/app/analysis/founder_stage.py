"""Founder stage."""

from __future__ import annotations

_STAGE_ALIASES: dict[str, str] = {
    "just an idea": "idea",
    "validating": "validating",
    "building": "building",
    "early customers": "early_customers",
    "growing": "growing",
}

# Human-readable label for each normalized key — the one place this spelling is decided, so
# nothing downstream needs to re-title-case or re-punctuate a raw founder string.
STAGE_LABELS: dict[str, str] = {
    "idea": "Idea",
    "validating": "Validating",
    "building": "Building",
    "early_customers": "Early Customers",
    "growing": "Growing",
}

# A founder at either of these two stages has not been asked to show traction/revenue/a finished
# product yet — see app.analysis.founder_guidance's docstring for exactly what this softens (tone
# only, never a dimension's category).
_EARLY_STAGE_KEYS = ("idea", "validating")

_STAGE_ORDER = ("idea", "validating", "building", "early_customers", "growing")
_NEXT_STAGE: dict[str, str | None] = {
    "idea": "validating",
    "validating": "building",
    "building": "early_customers",
    "early_customers": "growing",
    "growing": None,
}

# A founder who declared "Early customers" or "Growing"
# has told us, unambiguously, that the concept is already proven; this product must never advise
# them as if they're still validating an idea. See app.analysis.business_plan, which uses this as
# the single authoritative "is this business already established" signal instead of the
# evidence-derived funding_stage_ladder.current_stage (which answers a different question —
# "how much evidence exists" — and must never silently override what the founder actually said).
ESTABLISHED_STAGE_KEYS = ("early_customers", "growing")


def founder_stage_next_label(raw: str | None) -> str | None:
    """The clean display label for the stage after the founder's declared one, or `None` when the
    stage is unrecognized or already the last one ("Growing" has no next stage in this ladder)."""
    normalized = normalize_founder_stage(raw)
    if normalized is None:
        return None
    next_key = _NEXT_STAGE.get(normalized)
    return STAGE_LABELS.get(next_key) if next_key else None


def is_established_stage(raw: str | None) -> bool:
    """True only when the founder explicitly declared "Early customers" or "Growing" — never
    inferred from evidence answers. Absent/unrecognized input defaults to False (the safer
    default: never assume an unstated founder is further along than they said)."""
    normalized = normalize_founder_stage(raw)
    return normalized in ESTABLISHED_STAGE_KEYS if normalized else False


def normalize_founder_stage(raw: str | None) -> str | None:
    """Returns one of "idea"/"validating"/"building"/"early_customers"/"growing", or `None` when
    `raw` is empty or doesn't resemble a known stage — never guessed. Matches bidirectionally
    (substring either direction) so both the frontend's exact option text ("Just an idea") and a
    shorter free-form equivalent ("Idea") resolve to the same key."""
    if not raw:
        return None
    key = raw.strip().lower()
    if key in _STAGE_ALIASES:
        return _STAGE_ALIASES[key]
    for alias, normalized in _STAGE_ALIASES.items():
        if alias in key or key in alias:
            return normalized
    return None


def founder_stage_label(raw: str | None) -> str | None:
    """The clean display label for a raw founder-submitted stage, or `None` if unrecognized."""
    normalized = normalize_founder_stage(raw)
    return STAGE_LABELS.get(normalized) if normalized else None


def is_early_stage(raw: str | None) -> bool:
    """True when the founder is at "Just an idea"/"Validating", or didn't report a stage at all
    (the safer default — never assume a founder who skipped this question is further along).
    Falls back to a plain "idea" substring check for text that doesn't normalize to a known stage,
    matching this function's pre-normalization behavior for unrecognized-but-non-empty input."""
    if not raw:
        return True
    normalized = normalize_founder_stage(raw)
    if normalized is not None:
        return normalized in _EARLY_STAGE_KEYS
    return "idea" in raw.lower()
