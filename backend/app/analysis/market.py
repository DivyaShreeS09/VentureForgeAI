"""Market Intelligence Agent ()."""

from __future__ import annotations

from app.analysis.discovery import place_in_words, stated_budget
from app.analysis.founder_stage import normalize_founder_stage
from app.ml.business_archetype import track_of

AGENT_VERSION = "v1-deterministic"

_CAPITAL_GUIDANCE_BY_TRACK: dict[str, str] = {
    "physical_local": (
        "With a stated budget, the honest planning question is scope, not whether {amount} is "
        '"enough" in the abstract — that depends on rent, equipment, and licensing costs this '
        "system doesn't have real data on. Prioritize a small, lean pilot (a limited offering, "
        "a smaller or shared space, minimal upfront equipment) over a full commercial build-out, so "
        "you learn whether the concept works before committing the rest of this capital."
    ),
    "ecommerce": (
        "With a stated budget, prioritize a small initial inventory run or a low-commitment sourcing "
        "option (e.g. print-on-demand, dropshipping, or a small wholesale order) over a large upfront "
        "stock purchase — that keeps {amount} available to react to what actually sells rather than "
        "locking it into unsold inventory."
    ),
    "service": (
        "With a stated budget, prioritize your own time and a handful of real client engagements over "
        "spending {amount} on tooling, branding, or marketing before you've confirmed anyone will pay "
        "for this service at all."
    ),
    "digital": (
        "With a stated budget, prioritize reaching real users with the smallest working version over "
        "spending {amount} on infrastructure, design polish, or paid acquisition before the core "
        "problem/solution fit is confirmed."
    ),
    "general": (
        "With a stated budget, prioritize the smallest real test of this idea you can run over "
        "committing {amount} to a fuller build-out before you have evidence it's worth it."
    ),
}

_BUDGET_TIER_POSTURE: dict[str, str] = {
    "very_low": (
        "At this budget, treat every rupee as a validation budget, not a launch budget — "
        "avoid any fixed monthly commitment (rent, a long-term contract, bulk inventory) until you "
        "have real evidence people will pay, even if that means testing at a smaller scale than you "
        "originally pictured."
    ),
    "low": (
        "At this budget, a small, tightly scoped pilot is realistic — but keep it reversible: "
        "prefer short-term or shared commitments over anything that locks you in for months before "
        "you've seen real demand."
    ),
    "medium": (
        "At this budget, a more complete first launch becomes realistic — you can afford a "
        "proper (if still modest) setup, but it's still worth holding some of this back rather than "
        "spending all of it before your first real customer feedback."
    ),
    "high": (
        "At this budget, you can realistically afford a fuller launch and even a second "
        "parallel test (a different location, price point, or channel) rather than betting "
        "everything on one untested approach — the risk is moving too fast on unvalidated "
        "assumptions just because the budget allows it, not moving too slow."
    ),
}
_BUDGET_TIER_THRESHOLDS_INR = (
    50_000,
    200_000,
    1_000_000,
)  # very_low<50k, low<2L, medium<10L, else high


def _budget_tier(amount: float, currency: str | None) -> str | None:
    """Order-of-magnitude tier, INR-scale only (this system's compulsory default market) — returns
    None for a non-INR currency rather than silently applying an INR-calibrated threshold to a
    different currency's numbers."""
    if currency and currency.upper() != "INR":
        return None
    very_low, low, medium = _BUDGET_TIER_THRESHOLDS_INR
    if amount < very_low:
        return "very_low"
    if amount < low:
        return "low"
    if amount < medium:
        return "medium"
    return "high"


_NO_CAPITAL_GUIDANCE = (
    "Once you have a rough sense of your available capital, I can help you think through whether a "
    "lean pilot or a fuller launch fits it better — for now, assume lean until that's known."
)

# Keyed on app.analysis.founder_stage's normalized keys — previously keyed on
# "idea"/"mvp"/"early_traction"/"growth", values the founder-submitted `startup_stage` string
# never actually contains (it's one of "Just an idea"/"Validating"/"Building"/"Early customers"/
# "Growing"), so this lookup always missed and fell through to the "I don't recognize ... as a
# stage" branch below regardless of what the founder selected.
_STAGE_MATURITY = {
    "idea": "pre-market — no live market feedback yet",
    "validating": "pre-market — validating demand before committing to build",
    "building": "early market entry — building toward the first real users",
    "early_customers": "emerging market position — early paying or engaged customers",
    "growing": "established market position — scaling within a validated segment",
}


def generate_market_analysis(
    industry_prediction: dict | None,
    funding_assessment: dict,
    market_evidence: dict,
    business_archetype: dict | None = None,
) -> dict:
    target_market = (market_evidence or {}).get("target_market")
    geography = (market_evidence or {}).get("geography")
    customer_type = (market_evidence or {}).get("customer_type")
    startup_stage = (market_evidence or {}).get("startup_stage")
    budget = stated_budget(market_evidence)
    available_capital_currency = (market_evidence or {}).get(
        "available_capital_currency"
    )

    industry_is_uncertain = (industry_prediction or {}).get("is_uncertain", True)

    evidence_gaps: list[str] = []
    recommended_validation_actions: list[str] = []

    if target_market:
        market_summary = f"You're going after {target_market}"
    else:
        market_summary = "You haven't named a specific market yet"
        evidence_gaps.append("target_market")
        recommended_validation_actions.append(
            "Define the specific target market segment (not just the industry classification)."
        )

    if geography:
        market_summary += f", starting in {place_in_words(geography)}"
    else:
        evidence_gaps.append("geography")
        recommended_validation_actions.append(
            "Specify the geographic market(s) being targeted."
        )

    if industry_is_uncertain:
        market_summary += " — I'd hold my read on the broader industry loosely for now."
    else:
        market_summary += "."

    if customer_type:
        market_summary += f" The buyer I'd focus on: {customer_type}."
    else:
        evidence_gaps.append("customer_type")
        recommended_validation_actions.append(
            "Describe the primary customer type (B2B, B2C, enterprise, etc.)."
        )

    breakdown = {
        item["dimension"]: item for item in funding_assessment.get("breakdown", [])
    }
    market_size_evidence = breakdown.get("market_size_evidence", {})
    customer_pain_evidence = breakdown.get("customer_pain_evidence", {})

    opportunity_drivers: list[str] = []
    constraints: list[str] = []

    track = track_of(business_archetype)
    location_status = (market_evidence or {}).get("location_status")
    sourcing_model = (market_evidence or {}).get("sourcing_model")
    delivery_model = (market_evidence or {}).get("delivery_model")
    if track == "physical_local":
        if location_status and location_status.lower() not in (
            "not yet",
            "not_yet",
            "none",
        ):
            opportunity_drivers.append(f"Location status: {location_status}.")
        elif location_status:
            constraints.append(
                "You haven't secured a location yet — that's the next concrete unknown, not a flaw in the idea."
            )
        else:
            evidence_gaps.append("location_status")
    elif track == "ecommerce" and sourcing_model:
        opportunity_drivers.append(f"Sourcing approach: {sourcing_model}.")
    elif track == "service" and delivery_model:
        opportunity_drivers.append(f"Delivery approach: {delivery_model}.")

    if market_size_evidence.get("raw_score") == 2:
        opportunity_drivers.append(
            "You've already backed up how big this opportunity is — that's real work most founders skip."
        )
    elif market_size_evidence.get("raw_score") in (0, None):
        constraints.append(
            "You haven't sized this market yet, so I can't tell you how big the opportunity really is."
        )
        evidence_gaps.append("market_size_evidence")
        recommended_validation_actions.append(
            "Produce a sourced TAM/SAM/SOM estimate rather than an unsupported figure."
        )

    if customer_pain_evidence.get("raw_score") == 2:
        opportunity_drivers.append(
            "You have real documented evidence people feel this pain — that's the foundation everything else builds on."
        )
    elif customer_pain_evidence.get("raw_score") in (0, None):
        constraints.append(
            "There's no documented evidence yet that people actually feel this pain — worth confirming before you go further."
        )
        evidence_gaps.append("customer_pain_evidence")

    normalized_stage = normalize_founder_stage(startup_stage)
    if normalized_stage:
        market_maturity = _STAGE_MATURITY[normalized_stage]
    elif startup_stage:
        market_maturity = f"I don't recognize \"{startup_stage}\" as a stage, so I'm treating it as unknown for now."
        evidence_gaps.append("startup_stage")
    else:
        market_maturity = "You haven't told me what stage you're at yet, so I can't place this in the market's maturity curve."
        evidence_gaps.append("startup_stage")

    track = track_of(business_archetype)
    if budget["low"] is not None or budget["high"] is not None:
        if budget["available"] is not None:
            capital_context = f"You told me you have {budget['text']} to start with."
        elif budget["high"] == 0:
            capital_context = "You are planning without a starting budget."
        else:
            capital_context = (
                f"You plan to spend {budget['text']}. That is a limit you set, not money "
                "shown to be available; enter what you have in Finance."
            )
        amount_phrase = (
            "your budget" if budget["high"] == 0 else f"your {budget['text']} budget"
        )
        capital_guidance = _CAPITAL_GUIDANCE_BY_TRACK.get(
            track, _CAPITAL_GUIDANCE_BY_TRACK["general"]
        ).format(amount=amount_phrase)
        # The careful end of the range decides how cautious the advice is.
        tier = _budget_tier(
            budget["low"] or budget["high"] or 0, available_capital_currency
        )
        if tier:
            capital_guidance = f"{capital_guidance} {_BUDGET_TIER_POSTURE[tier]}"
    else:
        capital_context = "You haven't set a starting budget yet."
        capital_guidance = _NO_CAPITAL_GUIDANCE
        evidence_gaps.append("available_capital")
        recommended_validation_actions.append(
            "Decide roughly how much you can spend on starting, even as a range."
        )

    known_fields_present = sum(
        1 for v in (target_market, geography, customer_type, startup_stage) if v
    )
    if known_fields_present >= 3 and not industry_is_uncertain:
        confidence = "medium"
    else:
        confidence = "low"

    return {
        "agent_version": AGENT_VERSION,
        "market_summary": market_summary,
        "opportunity_drivers": opportunity_drivers,
        "constraints": constraints,
        "evidence_gaps": sorted(set(evidence_gaps)),
        "market_maturity": market_maturity,
        "capital_context": capital_context,
        "capital_guidance": capital_guidance,
        "available_capital_amount": budget["available"],
        "available_capital_currency": available_capital_currency,
        "confidence": confidence,
        "source_attribution": {
            "market_summary": "user-submitted market_evidence + industry classifier output",
            "opportunity_drivers_constraints": "deterministic funding-readiness rubric breakdown (market_size_evidence, customer_pain_evidence)",
            "market_maturity": "user-submitted startup_stage",
            "capital_context": "user-submitted budget answer, in the founder's own bounds",
            "capital_guidance": "deterministic, archetype-track-aware planning framing — never a fabricated cost estimate, see app.ml.business_archetype.track_of",
        },
        "recommended_validation_actions": recommended_validation_actions,
        "disclaimer": (
            "I don't have a live research feed to pull real market data from — everything above "
            "comes from what you've told me so far, not outside research. Treat it as a starting "
            "read, not a market report."
        ),
    }
