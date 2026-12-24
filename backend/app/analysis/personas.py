"""Customer Persona Agent ()."""

from __future__ import annotations

from app.analysis.vocabulary import confident_archetype_label
from app.ml.business_archetype import track_of

AGENT_VERSION = "v2-track-aware-prospective-persona"

_TRACK_PROSPECTIVE_PERSONA: dict[str, dict[str, str]] = {
    "physical_local": {
        "why_they_would_buy": "Convenience and something {customer} want right now from a {industry} — this is an impulse/in-the-moment purchase, not a considered one.",
        "when_they_would_buy": "In the moment, triggered by a need at that time — not planned days in advance.",
        "what_stops_them": "Price relative to what's already familiar nearby, uncertainty about quality on a first try, or simply not noticing the {industry} yet.",
        "current_alternative": "Whatever is already closest, cheapest, or most familiar to {customer} — including doing it themselves.",
        "what_would_convince_them": "A low-risk first try (a small size, a sample, an introductory offer) more than any advertising claim.",
        "likely_first_acquisition_route": "Physical visibility where {customer} already are, then word-of-mouth from the first real customers.",
    },
    "ecommerce": {
        "why_they_would_buy": "Convenience of browsing/comparing without visiting a store, and a price or selection {customer} find appealing.",
        "when_they_would_buy": "When {customer} are already browsing online for this kind of product, often comparing several options before deciding.",
        "what_stops_them": "Uncertainty about fit/quality without seeing it in person, shipping cost/time, and lack of reviews from a new, unproven seller.",
        "current_alternative": "An established marketplace listing or a physical store {customer} already trust for this category.",
        "what_would_convince_them": "Clear photos/description, visible reviews or social proof, and a low-risk return policy.",
        "likely_first_acquisition_route": "A small, targeted social post or marketplace listing aimed at {customer}, not broad paid ads.",
    },
    "service": {
        "why_they_would_buy": "A specific problem {customer} can't or don't want to solve themselves, and not enough time/skill to do it.",
        "when_they_would_buy": "When the problem becomes urgent or repeated enough that doing it themselves stops being worth the effort.",
        "what_stops_them": "Trusting an unproven individual/provider with something personal, and uncertainty about price versus doing it themselves.",
        "current_alternative": "Doing it themselves, asking a friend/family member for help, or an established provider {customer} already know.",
        "what_would_convince_them": "A referral from someone {customer} trust, or a small first engagement that's easy to say yes to.",
        "likely_first_acquisition_route": "A direct referral ask to your first few real {customer}, not broad advertising.",
    },
    "digital": {
        "why_they_would_buy": "A recurring task or problem {customer} would rather automate/simplify than keep doing manually.",
        "when_they_would_buy": "When {customer}'s current manual approach becomes noticeably slow, frustrating, or unreliable.",
        "what_stops_them": "Uncertainty whether it actually works for their specific case before investing time to learn it, and subscription-fatigue if pricing feels unclear.",
        "current_alternative": "A manual workaround, a spreadsheet, or a general-purpose tool not built for what {customer} actually need.",
        "what_would_convince_them": "Being able to try the core value quickly with their own real use case, not a generic demo.",
        "likely_first_acquisition_route": "A relevant online community for {customer}, or direct outreach to early users, not broad brand marketing.",
    },
}


def generate_customer_persona(
    market_evidence: dict,
    industry_prediction: dict | None,
    business_archetype: dict | None = None,
) -> dict:
    customer_type = (market_evidence or {}).get("customer_type")
    target_market = (market_evidence or {}).get("target_market")
    # Prefer a confident business_archetype label over the raw classifier's predicted_industry —
    # see app.analysis.planning._display_domain for why: a juice-shop founder who didn't type an
    # explicit customer_type would otherwise get "a professional or buyer in the education space"
    # below, because "college"/"students" outvote "juice shop" in the trained classifier's
    # bag-of-words features.
    industry_label = confident_archetype_label(business_archetype) or (
        industry_prediction or {}
    ).get("predicted_industry")

    field_provenance: dict[str, str] = {}

    if customer_type:
        role_or_context = customer_type
        field_provenance["role_or_context"] = (
            "evidence-backed (user-submitted customer_type)"
        )
    elif industry_label:
        role_or_context = (
            f"a professional or buyer in the {industry_label.replace('_', ' ')} space"
        )
        field_provenance["role_or_context"] = (
            "inference (derived from industry classifier output)"
        )
    else:
        role_or_context = "unknown"
        field_provenance["role_or_context"] = "unknown"

    if target_market:
        goal = f"Achieve a better outcome within '{target_market}' than their current approach allows"
        field_provenance["goal"] = (
            "inference (derived from user-submitted target_market)"
        )
    else:
        goal = "unknown — requires customer discovery interviews"
        field_provenance["goal"] = "unknown"

    pain_point = "unknown — no direct evidence of a specific pain point was submitted"
    field_provenance["pain_point"] = "unknown"

    current_alternative = "unknown — see competitor_analysis for candidate alternatives"
    field_provenance["current_alternative"] = "unknown"

    decision_criteria = (
        "unknown — requires customer interviews to identify what drives adoption"
    )
    field_provenance["decision_criteria"] = "unknown"

    adoption_barrier = "unknown — requires customer interviews"
    field_provenance["adoption_barrier"] = "unknown"

    likely_channel = "unknown — requires go-to-market research"
    field_provenance["likely_channel"] = "unknown"

    assumptions_requiring_validation = [
        field
        for field, source in field_provenance.items()
        if source in ("unknown", "assumption") or source.startswith("inference")
    ]

    business_track = track_of(business_archetype)
    _traits_template = (
        _TRACK_PROSPECTIVE_PERSONA.get(business_track) if business_track else None
    )
    prospective_traits = None
    if _traits_template:
        customer_phrase = (customer_type or "your customer").lower()
        industry_phrase = (
            (industry_label or "business like this").replace("_", " ").lower()
        )
        prospective_traits = {
            field: text.format(customer=customer_phrase, industry=industry_phrase)
            for field, text in _traits_template.items()
        }
    persona_type = "prospective" if not customer_type else "evidence-backed"

    persona = {
        "persona_name": "Primary Target Customer",
        "persona_type": persona_type,
        "customer_type": customer_type or "unknown",
        "role_or_context": role_or_context,
        "goal": goal,
        "pain_point": pain_point,
        "current_alternative": current_alternative,
        "decision_criteria": decision_criteria,
        "adoption_barrier": adoption_barrier,
        "likely_channel": likely_channel,
        "evidence_source": "user-submitted market_evidence + industry classifier output",
        "confidence": "low" if not customer_type else "medium",
        "field_provenance": field_provenance,
        "assumptions_requiring_validation": assumptions_requiring_validation,
    }
    if prospective_traits:
        persona["prospective_persona_traits"] = prospective_traits
        persona["prospective_evidence_status"] = (
            "hypothesis — reasoned from the business type, not a verified customer finding; "
            "validate with real customers before treating any of this as settled"
        )

    return {
        "agent_version": AGENT_VERSION,
        "personas": [persona],
        "disclaimer": (
            "No demographic data (age, income, job title) is invented — this system has no source "
            "for it. Fields not directly backed by submitted evidence are marked 'unknown' or "
            "'inference' and must be validated with real customer interviews. "
            "`prospective_persona_traits`, when present, is a business-type-reasoned hypothesis "
            "about buyer psychology — never a claim about a specific real customer."
        ),
    }
