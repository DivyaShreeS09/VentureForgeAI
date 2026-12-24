"""Fetch combined provider output for independently validated review sections."""

from __future__ import annotations

import logging

from app.ai.factory import get_llm_provider
from app.ai.optional_call import ask_optional
from app.ai.schemas import (
    GeneratedUnifiedStrategicIntelligence,
    IdeaExpansionContext,
    MentorContext,
    StrategicOpportunityContext,
)

logger = logging.getLogger(__name__)


def fetch_unified_intelligence_safely(
    mentor_context: MentorContext,
    idea_expansion_context: IdeaExpansionContext,
    strategic_opportunity_context: StrategicOpportunityContext,
) -> GeneratedUnifiedStrategicIntelligence | None:
    """Fetch unified intelligence safely."""
    return ask_optional(
        get_llm_provider(),
        "the unified strategic intelligence call",
        lambda p: p.generate_unified_strategic_intelligence(
            mentor_context, idea_expansion_context, strategic_opportunity_context
        ),
    )
