"""Strategic opportunity reviewer for venture assessment."""

from __future__ import annotations

import logging

from app.ai.factory import get_llm_provider
from app.ai.optional_call import ask_optional
from app.ai.output_safety import is_safe_generated, title_case_names
from app.ai.schemas import (
    GeneratedStrategicOpportunity,
    StrategicOpportunityContext,
)
from app.analysis.business_plan import founder_priority_label
from app.analysis.discovery import stated_budget
from app.analysis.vocabulary import confident_archetype_label
from app.ml.business_archetype import track_of

logger = logging.getLogger(__name__)

_ITEM_CATEGORIES = ("adjacent_opportunities", "future_expansion")


def _known_names(context: StrategicOpportunityContext) -> set[str]:
    """Every legitimate multi-word Title-Case sequence a response is allowed to contain: this
    venture's own domain names, deployment sectors, capability labels, and its own startup name."""
    known: set[str] = set()
    texts = [
        context.startup_name,
        context.primary_domain or "",
        *context.secondary_domains,
        *context.deployment_sectors,
        *context.present_capability_labels,
    ]
    for text in texts:
        known |= title_case_names(text)
    return known


def build_strategic_opportunity_context(
    startup_name: str,
    startup_description: str,
    venture_positioning: dict,
    market_intelligence: dict | None,
    business_model: dict | None,
    competitor_analysis: dict | None,
    feature_gap: dict,
    funding_level: str,
    business_archetype: dict | None = None,
    market_evidence: dict | None = None,
) -> StrategicOpportunityContext:
    verified = (competitor_analysis or {}).get("verified_competitors") or []
    market_evidence = market_evidence or {}
    business_archetype = business_archetype or venture_positioning.get(
        "business_archetype"
    )
    track = track_of(business_archetype)
    return StrategicOpportunityContext(
        startup_name=startup_name,
        startup_description=startup_description,
        primary_domain=venture_positioning.get("primary_domain"),
        secondary_domains=venture_positioning.get("secondary_domains") or [],
        deployment_sectors=venture_positioning.get("deployment_sectors") or [],
        funding_level=funding_level,
        market_summary=(market_intelligence or {}).get("market_summary", ""),
        business_model_summary=(business_model or {}).get("value_proposition", ""),
        competitor_summary=", ".join(c["name"] for c in verified)
        if verified
        else "No verified competitors named.",
        present_capability_labels=[
            c["label"] for c in feature_gap.get("present_capabilities", [])
        ],
        business_archetype_label=confident_archetype_label(business_archetype),
        business_track=track,
        location_context=market_evidence.get("geography"),
        budget=stated_budget(market_evidence)["text"],
        stage=market_evidence.get("startup_stage"),
        founder_priority_label=founder_priority_label(
            market_evidence.get("key_constraint")
        ),
    )


def merge_provider_strategic_opportunity_into_baseline(
    provider: GeneratedStrategicOpportunity,
    baseline: dict,
    context: StrategicOpportunityContext | None = None,
) -> dict:
    """Returns a new dict — `baseline` plus any safety-checked model items appended to
    `adjacent_opportunities`/`future_expansion`/`strategic_risks`. `primary_opportunity` is always
    copied through unchanged. Never mutates `baseline` in place."""
    known_names = _known_names(context) if context is not None else set()
    business_track = context.business_track if context is not None else None
    merged = dict(baseline)
    any_added = False

    for category in _ITEM_CATEGORIES:
        accepted = [
            {
                "opportunity": item.opportunity,
                "reason": item.reason,
                "evidence": item.evidence,
                "confidence_tier": item.confidence_tier.value,
                "recommended_next_step": item.recommended_next_step,
                "potential_revenue": "Not yet quantified — a new opportunity requires its own validation.",
                "difficulty": "medium",
                "time_to_market": "3-6 months",
                "validation_effort": "1-2 discovery interviews",
                "suitable_stage": "pilot",
                "source": "ollama",
            }
            for item in getattr(provider, category)
            if is_safe_generated(
                (item.opportunity, item.reason, item.evidence),
                known_names,
                business_track,
            )
        ]
        if accepted:
            any_added = True
        merged[category] = [*merged.get(category, []), *accepted]

    accepted_risks = [
        {
            "risk": risk.risk,
            "category": risk.category.value,
            "why": risk.why,
            "likelihood": risk.likelihood.value,
            "impact": risk.impact.value,
            "mitigation": risk.mitigation,
            "confidence_tier": risk.confidence_tier.value,
            "source": "ollama",
        }
        for risk in provider.strategic_risks
        if is_safe_generated(
            (risk.risk, risk.why, risk.mitigation), known_names, business_track
        )
    ]
    if accepted_risks:
        any_added = True
    merged["strategic_risks"] = [*merged.get("strategic_risks", []), *accepted_risks]

    merged["source"] = (
        "ollama_enhanced" if any_added else merged.get("source", "deterministic")
    )
    return merged


def generate_strategic_opportunity_safely(
    context: StrategicOpportunityContext,
    baseline: dict,
    prefetched: GeneratedStrategicOpportunity | None = None,
    allow_request: bool = True,
) -> dict:
    """Generate strategic opportunity safely."""
    if prefetched is not None:
        return merge_provider_strategic_opportunity_into_baseline(
            prefetched, baseline, context
        )

    if not allow_request:
        return baseline

    provider_response = ask_optional(
        get_llm_provider(),
        "the strategic opportunity call",
        lambda p: p.generate_strategic_opportunity(context),
    )
    if provider_response is None:
        return baseline

    return merge_provider_strategic_opportunity_into_baseline(
        provider_response, baseline, context
    )
