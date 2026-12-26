"""Competitor reviewer."""

from __future__ import annotations

import logging

from app.ai.factory import get_llm_provider
from app.ai.grounding_validator import find_track_violation
from app.ai.india_context import find_geography_violation
from app.ai.optional_call import ask_optional
from app.ai.schemas import CompetitorPossibilitiesContext
from app.analysis.discovery import stated_budget
from app.analysis.vocabulary import confident_archetype_label
from app.ml.business_archetype import track_of

logger = logging.getLogger(__name__)


def suggest_competitor_possibilities_safely(
    startup_description: str,
    model_category_label: str | None,
    venture_positioning_primary_domain: str | None,
    business_archetype: dict | None = None,
    market_evidence: dict | None = None,
) -> list[dict]:
    """Suggest competitor possibilities safely."""
    market_evidence = market_evidence or {}
    track = track_of(business_archetype)

    def ask(provider):
        context = CompetitorPossibilitiesContext(
            startup_description=startup_description,
            model_category_label=model_category_label or "unknown",
            venture_positioning_primary_domain=venture_positioning_primary_domain,
            business_archetype_label=confident_archetype_label(business_archetype),
            business_track=track,
            location_context=market_evidence.get("geography"),
            budget=stated_budget(market_evidence)["text"],
            stage=market_evidence.get("startup_stage"),
        )
        return provider.suggest_competitor_possibilities(context)

    result = ask_optional(get_llm_provider(), "competitor possibilities", ask)
    if result is None:
        return []
    return [
        p.model_dump()
        for p in result.possibilities
        if not find_track_violation(f"{p.category} {p.reason}", track)
        and not find_geography_violation(f"{p.category} {p.reason}")
    ]
