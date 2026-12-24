"""India context."""

from __future__ import annotations

import re

DEFAULT_COUNTRY = "India"
DEFAULT_CURRENCY = "INR"

# Keyed by app.ml.business_archetype.question_track. Each list names vocabulary that is a real,
# confirmed contradiction for that track — the same categories of leak already caught live and
# regression-tested in tests/test_demo_scenarios.py (SaaS/MVP/cloud/LOI for physical businesses,
# physical-store language for digital businesses, generic cloud partnerships for services). This
# is deliberately a short, evidence-backed list, not an attempt to ban every conceivable word —
# each entry maps to a concrete, previously-observed bad recommendation.
FORBIDDEN_TERMS_BY_TRACK: dict[str, list[str]] = {
    "physical_local": [
        "saas",
        "cloud infrastructure",
        "aws",
        "google cloud",
        "microsoft azure",
        "letter of intent",
        "procurement",
        "mvp",
        "prototype",
        "data moat",
        "network effects",
        "enterprise pilot",
        "venture capital",
        "series a",
    ],
    "ecommerce": [
        "kitchen equipment",
        "food license",
        "fssai",
        "letter of intent",
        "procurement",
        "enterprise pilot",
        "venture capital",
        "series a",
    ],
    "service": [
        "cloud infrastructure",
        "aws",
        "google cloud",
        "microsoft azure",
        "letter of intent",
        "procurement",
        "kitchen equipment",
        "food license",
        "fssai",
        "venture capital",
        "series a",
    ],
    "digital": [
        "shop rent",
        "kitchen equipment",
        "food license",
        "fssai",
        "walk-in footfall",
        "foot traffic",
        "store layout",
    ],
    "general": [],
}


def forbidden_terms_for_track(business_track: str | None) -> list[str]:
    return FORBIDDEN_TERMS_BY_TRACK.get(business_track or "general", [])


GEOGRAPHY_FORBIDDEN_TERMS: list[str] = [
    "kickstarter",
    "gofundme",
    "indiegogo",
    "y combinator",
    "angellist",
    "usd",
    "us dollars",
    "dollars",
]


def find_geography_violation(text: str) -> str | None:
    """Returns the first non-Indian platform/currency term found in `text` (whole word/phrase,
    case-insensitive), or None. A literal `$` is checked separately since it isn't a word."""
    lowered = (text or "").lower()
    for term in GEOGRAPHY_FORBIDDEN_TERMS:
        if re.search(r"\b" + re.escape(term) + r"\b", lowered):
            return term
    if "$" in (text or ""):
        return "$"
    return None


def format_inr(amount: float | int | None) -> str | None:
    """Format a plain INR number using Indian lakh/crore convention: ₹50,000 / ₹1.5 lakh /
    ₹10 lakh / ₹1 crore. Returns None for a missing amount rather than fabricating a figure."""
    if amount is None:
        return None
    amount = float(amount)
    if amount >= 1_00_00_000:
        return f"₹{amount / 1_00_00_000:g} crore"
    if amount >= 1_00_000:
        return f"₹{amount / 1_00_000:g} lakh"
    return f"₹{amount:,.0f}"


def venture_facts_block(
    *,
    business_archetype_label: str | None,
    business_track: str | None,
    country: str = DEFAULT_COUNTRY,
    state_region: str | None = None,
    city: str | None = None,
    location_context: str | None = None,
    budget_amount: float | None = None,
    currency: str = DEFAULT_CURRENCY,
    stage: str | None = None,
    customer_context: str | None = None,
    top_risk: str | None = None,
    success_predictor_signal: str | None = None,
    strategic_question: str | None = None,
    founder_priority_label: str | None = None,
) -> str:
    """A compact, factual "VENTURE FACTS" block for prompt construction — only ever states facts
    already known to the deterministic system; never invents a figure or place. Fields that are
    unknown are simply omitted rather than guessed."""
    lines = [
        f"- Country: {country}",
        f"- Currency: {currency} (Indian Rupees) — every amount below is already in {currency}, never USD/$",
    ]
    if business_archetype_label:
        lines.append(f"- Business type: {business_archetype_label}")
    if business_track:
        lines.append(f"- Business track: {business_track}")
    if city:
        location = city if not state_region else f"{city}, {state_region}"
        lines.append(f"- City: {location}")
    if location_context:
        lines.append(f"- Location context: {location_context}")
    formatted_budget = format_inr(budget_amount)
    if formatted_budget:
        lines.append(f"- Founder's stated budget: {formatted_budget}")
    if stage:
        lines.append(f"- Founder-reported stage: {stage}")
    if customer_context:
        lines.append(f"- Target customer (founder-stated): {customer_context}")
    if top_risk:
        lines.append(f"- Highest-ranked current risk (deterministic): {top_risk}")
    if success_predictor_signal:
        lines.append(
            f"- Historical-pattern reliability (deterministic model, not a verdict on the idea): {success_predictor_signal}"
        )
    if strategic_question:
        lines.append(
            f"- The one strategic question this founder actually needs answered right now: {strategic_question}"
        )
    if founder_priority_label:
        lines.append(
            f"- What the founder themselves said they need the most help with right now: {founder_priority_label}. "
            "Your advice should prioritize this, not contradict it with a different focus."
        )
    return "\n".join(lines)


def do_not_block(business_track: str | None) -> str:
    """A prompt-ready DO NOT list derived from the same forbidden-terms table the post-hoc
    validator checks against, so the instruction Generated receives and the check applied to its
    response are never allowed to drift apart."""
    terms = forbidden_terms_for_track(business_track)
    lines = [
        "- invent precise statistics, prices, or competitor names not already given to you",
        "- recommend a budget or investment above the founder's stated capacity without explicitly "
        "flagging that it requires raising additional funding first",
        "- assume venture capital or institutional fundraising is the default next step for an "
        "early-stage, low-capital venture",
    ]
    if terms:
        lines.append(
            f"- use or recommend any of the following (not appropriate for this business type): {', '.join(terms)}"
        )
    return "\n".join(lines)
