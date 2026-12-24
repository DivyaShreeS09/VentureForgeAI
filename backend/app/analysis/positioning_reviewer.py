"""Positioning reviewer."""

from __future__ import annotations

import logging

from app.ai.factory import get_llm_provider
from app.ai.optional_call import ask_optional
from app.ai.schemas import GeneratedPositioningRecommendation, PositioningReviewContext

logger = logging.getLogger(__name__)


def review_positioning_safely(
    startup_description: str,
    model_category: dict | None,
    taxonomy_candidate_domains: list[str],
    market_evidence: dict | None = None,
) -> GeneratedPositioningRecommendation | None:
    def ask(provider):
        context = PositioningReviewContext(
            startup_description=startup_description,
            model_category_label=(model_category or {}).get("label", "unknown"),
            model_category_confidence=(model_category or {}).get("confidence", 0.0),
            model_category_is_uncertain=(model_category or {}).get(
                "is_uncertain", True
            ),
            taxonomy_candidate_domains=taxonomy_candidate_domains,
            location_context=(market_evidence or {}).get("geography"),
        )
        return provider.review_positioning(context)

    return ask_optional(get_llm_provider(), "the positioning review", ask)
