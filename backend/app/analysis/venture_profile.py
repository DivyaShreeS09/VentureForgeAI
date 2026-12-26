"""Venture profile."""

from __future__ import annotations

import logging

from app.ai.factory import get_llm_provider
from app.ai.optional_call import ask_optional
from app.ai.schemas import GeneratedVentureProfile, VentureProfileContext
from app.analysis.business_plan import founder_priority_label
from app.analysis.discovery import stated_budget

logger = logging.getLogger(__name__)


def build_venture_profile_context(
    *,
    startup_name: str | None,
    startup_description: str | None,
    business_archetype: dict | None,
    market_evidence: dict | None,
) -> VentureProfileContext:
    business_archetype = business_archetype or {}
    market_evidence = market_evidence or {}
    return VentureProfileContext(
        startup_name=startup_name or "",
        startup_description=startup_description or "",
        business_archetype_label=business_archetype.get("label"),
        business_track=business_archetype.get("question_track"),
        location_context=market_evidence.get("geography"),
        budget=stated_budget(market_evidence)["text"],
        currency=market_evidence.get("available_capital_currency") or "INR",
        stage=market_evidence.get("startup_stage"),
        customer_context=market_evidence.get("customer_type"),
        founder_priority_label=founder_priority_label(
            market_evidence.get("key_constraint")
        ),
    )


def build_venture_profile_safely(context: VentureProfileContext) -> dict | None:
    """Build venture profile safely."""
    profile: GeneratedVentureProfile | None = ask_optional(
        get_llm_provider(),
        "the venture profile call",
        lambda p: p.generate_venture_profile(context),
    )
    if profile is None:
        return None
    dumped = profile.model_dump()
    dumped["source"] = "llm"
    return dumped
