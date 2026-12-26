"""Idea expansion reviewer for venture assessment."""

from __future__ import annotations

import logging

from app.ai.factory import get_llm_provider
from app.ai.optional_call import ask_optional
from app.ai.output_safety import is_safe_generated, title_case_names
from app.ai.schemas import (
    GeneratedIdeaExpansion,
    IdeaExpansionContext,
)
from app.analysis.business_plan import founder_priority_label
from app.analysis.discovery import stated_budget
from app.analysis.vocabulary import confident_archetype_label
from app.ml.business_archetype import track_of

logger = logging.getLogger(__name__)

_CATEGORIES = (
    "customer_segments",
    "adjacent_industries",
    "feature_ideas",
    "pricing_models",
    "pivot_opportunities",
    "partnerships",
    "go_to_market",
)

# Only `partnerships` is allowed to name a real organization — every other category is checked
# against the stricter proper-noun guard too.
_ALLOW_NAMED_ENTITIES = {"partnerships"}


def _known_names(context: IdeaExpansionContext) -> set[str]:
    """Every legitimate multi-word Title-Case sequence a response is allowed to contain: this
    venture's own domain names, deployment sectors, capability labels, and its own startup name —
    since none of that was invented by the model, it's definitionally safe."""
    known: set[str] = set()
    texts = [
        context.startup_name,
        context.primary_domain or "",
        *context.secondary_domains,
        *context.deployment_sectors,
        *context.present_capability_labels,
        *context.recommended_capability_labels,
    ]
    for text in texts:
        known |= title_case_names(text)
    return known


def build_idea_expansion_context(
    startup_name: str,
    startup_description: str,
    venture_positioning: dict,
    feature_gap: dict,
    mvp_recommendation: dict,
    funding_level: str,
    business_archetype: dict | None = None,
    market_evidence: dict | None = None,
) -> IdeaExpansionContext:
    market_evidence = market_evidence or {}
    business_archetype = business_archetype or venture_positioning.get(
        "business_archetype"
    )
    track = track_of(business_archetype)
    return IdeaExpansionContext(
        startup_name=startup_name,
        startup_description=startup_description,
        primary_domain=venture_positioning.get("primary_domain"),
        secondary_domains=venture_positioning.get("secondary_domains") or [],
        deployment_sectors=venture_positioning.get("deployment_sectors") or [],
        funding_level=funding_level,
        present_capability_labels=[
            c["label"] for c in feature_gap.get("present_capabilities", [])
        ],
        recommended_capability_labels=[
            c["label"] for c in feature_gap.get("recommended_capabilities", [])
        ],
        mvp_single_core_problem=mvp_recommendation.get("single_core_problem", ""),
        business_archetype_label=confident_archetype_label(business_archetype),
        business_track=track,
        location_context=market_evidence.get("geography"),
        budget=stated_budget(market_evidence)["text"],
        stage=market_evidence.get("startup_stage"),
        founder_priority_label=founder_priority_label(
            market_evidence.get("key_constraint")
        ),
    )


def merge_provider_idea_expansion_into_baseline(
    provider: GeneratedIdeaExpansion,
    baseline: dict,
    context: IdeaExpansionContext | None = None,
) -> dict:
    """Returns a new dict — `baseline` plus any safety-checked model items appended per category.
    Never mutates `baseline` in place. `context` supplies the "known names" an item is allowed to
    mention (see `_known_names`) — omit only when no venture context is available (every item is
    then held to the stricter "no multi-word Title-Case sequence at all" standard)."""
    known_names = _known_names(context) if context is not None else set()
    business_track = context.business_track if context is not None else None
    merged = dict(baseline)
    any_added = False

    for category in _CATEGORIES:
        allow_named = category in _ALLOW_NAMED_ENTITIES
        accepted = [
            {
                "title": item.title,
                "reason": item.reason,
                "confidence_tier": item.confidence_tier.value,
                "source": "ollama",
            }
            for item in getattr(provider, category)
            if is_safe_generated(
                (item.title, item.reason), known_names, business_track, allow_named
            )
        ]
        if accepted:
            any_added = True
        merged[category] = [*merged.get(category, []), *accepted]

    merged["source"] = (
        "ollama_enhanced" if any_added else merged.get("source", "deterministic")
    )
    return merged


def generate_idea_expansion_safely(
    context: IdeaExpansionContext,
    baseline: dict,
    prefetched: GeneratedIdeaExpansion | None = None,
    allow_request: bool = True,
) -> dict:
    """Generate idea expansion safely."""
    if prefetched is not None:
        return merge_provider_idea_expansion_into_baseline(
            prefetched, baseline, context
        )

    if not allow_request:
        return baseline

    provider_response = ask_optional(
        get_llm_provider(),
        "the idea expansion call",
        lambda p: p.generate_idea_expansion(context),
    )
    if provider_response is None:
        return baseline

    return merge_provider_idea_expansion_into_baseline(
        provider_response, baseline, context
    )
