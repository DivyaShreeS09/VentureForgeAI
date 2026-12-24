"""Pricing intelligence for venture assessment."""

from __future__ import annotations

import re

from app.ml.revenue_defaults import DOMAIN_BASIS, resolve_default_assumptions

PRICING_INTELLIGENCE_VERSION = "v1"

# Fixed planning figure, not a live exchange rate. The defaults in app.ml.revenue_defaults are
# rupee amounts (their field keeps its older name, `price_per_customer_usd`, for saved data);
# this rate restates them in dollars for ventures selling outside India.
USD_TO_INR_REFERENCE_RATE = 83.0

# Range multipliers applied around a point estimate whenever confidence is not high — wide enough
# to be honest about the uncertainty, narrow enough to still be a useful anchor.
_RANGE_LOW_MULTIPLIER = 0.6
_RANGE_HIGH_MULTIPLIER = 1.6

_INDIA_KEYWORDS = (
    "india",
    "indian",
    "bharat",
    "bengaluru",
    "bangalore",
    "mumbai",
    "delhi",
    "ncr",
    "chennai",
    "hyderabad",
    "pune",
    "kolkata",
    "ahmedabad",
    "gurugram",
    "gurgaon",
    "noida",
    "inr",
    "rupee",
    "₹",
)
_INTERNATIONAL_KEYWORDS = (
    "united states",
    "u.s.",
    "america",
    "europe",
    "european",
    "united kingdom",
    "canada",
    "australia",
    "global market",
    "worldwide",
    "international customers",
    "usd",
    "dollar",
    "nigeria",
    "kenya",
    "brazil",
    "vietnam",
    "singapore",
    "indonesia",
    "philippines",
    "mexico",
    "germany",
    "france",
    "japan",
    "china",
    "southeast asia",
    "africa",
    "latin america",
)
# Short, ambiguous abbreviations that would false-positive as a substring match inside ordinary
# words (e.g. "us" inside "business", "uk" inside "truck", "usa" inside "usage") — matched with
# word boundaries only.
_INTERNATIONAL_WORD_BOUNDARY_KEYWORDS = ("us", "uk", "usa")


def _detect_target_market(startup_description: str, market_evidence: dict) -> dict:
    """Detect target market."""
    haystack_parts = [
        startup_description or "",
        market_evidence.get("target_market") or "",
        market_evidence.get("customer_type") or "",
        market_evidence.get("geography") or "",
    ]
    haystack = " ".join(haystack_parts).lower()

    india_hits = [kw for kw in _INDIA_KEYWORDS if kw in haystack]
    intl_hits = [kw for kw in _INTERNATIONAL_KEYWORDS if kw in haystack]
    intl_hits += [
        kw
        for kw in _INTERNATIONAL_WORD_BOUNDARY_KEYWORDS
        if re.search(rf"\b{re.escape(kw)}\b", haystack)
    ]

    if india_hits and not intl_hits:
        return {"market": "india", "is_assumption": False, "evidence": india_hits}
    if intl_hits and not india_hits:
        return {
            "market": "international",
            "is_assumption": False,
            "evidence": intl_hits,
        }
    if india_hits and intl_hits:
        # Both present (e.g. "expanding from India to the US") — genuinely mixed signal, not a
        # confident single-market call either way.
        return {
            "market": "unclear",
            "is_assumption": True,
            "evidence": india_hits + intl_hits,
        }
    # No signal either way — per the product's explicit primary-market assumption, default to
    # India, but this is honestly disclosed as an assumption, not a detected fact.
    return {"market": "india", "is_assumption": True, "evidence": []}


PILOT_TIER_MULTIPLIER = 0.5
PREMIUM_TIER_MULTIPLIER = 2.0


def _money(amount: float) -> float:
    """Whole units, except small amounts, where rounding would change the price itself."""
    return round(amount) if amount >= 10 else round(amount, 2)


def _build_tiers(anchor: float, venture_signals: dict | None) -> dict:
    """Build tiers."""
    signals = venture_signals or {}
    has_traction = bool(signals.get("has_traction"))
    has_prototype = bool(signals.get("has_prototype"))

    if has_traction:
        recommended_starting_tier = "launch"
        starting_tier_reason = "You already have real traction, so pricing at the launch tier (rather than a discounted pilot rate) is defensible now."
    elif has_prototype:
        recommended_starting_tier = "pilot"
        starting_tier_reason = "You have a working prototype but no confirmed traction yet — price a pilot low enough to remove cost as an objection while you prove the outcome."
    else:
        recommended_starting_tier = "pilot"
        starting_tier_reason = "With no prototype or traction confirmed yet, don't anchor on a number at all until a pilot validates the workflow — the pilot tier below is a placeholder for that conversation, not a quote to send out yet."

    return {
        "pilot": _money(anchor * PILOT_TIER_MULTIPLIER),
        "launch": _money(anchor),
        "premium": _money(anchor * PREMIUM_TIER_MULTIPLIER),
        "recommended_starting_tier": recommended_starting_tier,
        "starting_tier_reason": starting_tier_reason,
    }


def build_pricing_intelligence(
    venture_positioning: dict | None,
    model_category: dict | None,
    market_evidence: dict | None,
    startup_description: str,
    venture_signals: dict | None = None,
) -> dict:
    """Produce the founder-facing pricing recommendation. Always returns a complete dict — never `None` — mirroring app.ml.revenue_scenario's "always produce a scenario" design."""
    market_evidence = market_evidence or {}
    primary_domain = (venture_positioning or {}).get("primary_domain")
    model_category_label = (model_category or {}).get("label")

    base_defaults, basis = resolve_default_assumptions(
        primary_domain,
        model_category_label,
        (venture_positioning or {}).get("business_archetype"),
    )
    base_inr = base_defaults["price_per_customer_usd"]
    domain_rationale = base_defaults["explanation"]
    has_specific_comparator = basis == DOMAIN_BASIS

    target = _detect_target_market(startup_description, market_evidence)
    conversion_rationale = (
        "Restated the rupee starting figure in dollars at an approximate reference rate of "
        f"₹{USD_TO_INR_REFERENCE_RATE:.0f}/$1, with no adjustment for local price levels, so "
        "buyers abroad may well pay more — a disclosed heuristic, not a cited market study."
    )

    if target["market"] == "india":
        currency = "INR"
        point_estimate = base_inr
        market_rationale = (
            "Evidence in the founder's own description/answers points to an Indian market "
            f"(matched: {', '.join(target['evidence'])}) — recommending INR pricing."
            if not target["is_assumption"]
            else "No explicit target-market evidence was given; India is this product's assumed "
            "primary market, so INR is recommended by default — correct this if you're targeting "
            "elsewhere."
        )
        adjustment_rationale = (
            "The starting figure is already in rupees, so no conversion was applied — a "
            "disclosed heuristic, not a cited market study."
        )
    elif target["market"] == "international":
        currency = "USD"
        point_estimate = base_inr / USD_TO_INR_REFERENCE_RATE
        market_rationale = (
            "Evidence in the founder's own description/answers points to an international/"
            f"non-India market (matched: {', '.join(target['evidence'])}) — recommending USD "
            "pricing."
        )
        adjustment_rationale = conversion_rationale
    else:  # "unclear" — genuinely mixed signal
        currency = "USD/INR"
        point_estimate = base_inr / USD_TO_INR_REFERENCE_RATE
        market_rationale = (
            "The founder's own description mentions both Indian and international market signals "
            f"({', '.join(target['evidence'])}) — this looks like a multi-market venture, so no "
            "single currency is recommended yet. Figures below are shown in USD."
        )
        adjustment_rationale = conversion_rationale

    # A single confident number is only honest when the domain comparator itself is specific AND
    # the target market was actually detected (not assumed) AND it resolved to exactly one market.
    is_confident = (
        has_specific_comparator
        and not target["is_assumption"]
        and target["market"]
        in (
            "india",
            "international",
        )
    )

    personalization = []
    signals = venture_signals or {}
    if signals.get("customer_type"):
        personalization.append(
            f'You described your customer as: "{signals["customer_type"]}" — price relative to what that specific buyer already spends solving this problem manually, not just the category average below.'
        )
    if signals.get("known_competitors"):
        personalization.append(
            f"You already listed {', '.join(signals['known_competitors'][:3])} as alternatives — "
            "find out what they actually charge before finalizing your own number; undercutting "
            "blindly is as risky as overpricing blindly."
        )
    if (
        signals.get("revenue_streams")
        and "placeholder" not in str(signals.get("revenue_streams")).lower()
    ):
        personalization.append(
            f"Your business-model answers already imply: {signals['revenue_streams']} — reconcile that with the comparator-based figures below rather than treating them as two unrelated numbers."
        )

    result = {
        "pricing_intelligence_version": PRICING_INTELLIGENCE_VERSION,
        "currency": currency,
        "target_market": target["market"],
        "target_market_is_assumption": target["is_assumption"],
        "confidence": "high" if is_confident else "low",
        "rationale": [domain_rationale, market_rationale, adjustment_rationale],
        "pricing_tiers": _build_tiers(point_estimate, venture_signals),
        "personalization": personalization,
        "source": "deterministic heuristic (category comparator as a secondary signal; this founder's own evidence drives tier/framing) — never live market data or a cited study",
        "evidence_used": (
            "None from retrieval — this project's retrieved-venture dataset has no pricing/revenue "
            "field for any company, so pricing can never be retrieval-backed. This figure is a "
            "deterministic category-comparator heuristic plus this founder's own submitted evidence, "
            "not evidence from similar real ventures' actual prices."
        ),
    }

    if is_confident:
        result["recommended_price_per_customer"] = _money(point_estimate)
        result["recommended_price_range"] = None
    else:
        result["recommended_price_per_customer"] = None
        result["recommended_price_range"] = {
            "low": _money(point_estimate * _RANGE_LOW_MULTIPLIER),
            "high": _money(point_estimate * _RANGE_HIGH_MULTIPLIER),
        }
        result["rationale"].append(
            "Shown as a range rather than one number because "
            + (
                "the target market isn't confidently established yet"
                if not has_specific_comparator
                or target["market"] not in ("india", "international")
                else "there's no specific pricing comparator for this exact category yet"
            )
            + " — narrow it down as you gather more evidence."
        )

    return result
