"""Venture profile."""

from __future__ import annotations

import logging
import re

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


# Amounts, percentages and counts of a hundred or more; and the cities a model reaches for.
_FIGURE = re.compile(
    r"(?:₹|rs\.?|inr|\$)\s*[\d,.]+|\d[\d,.]*\s*(?:%|percent)|\d{3,}", re.I
)
_CITY = re.compile(
    r"\b(?:mumbai|delhi|bengaluru|bangalore|chennai|hyderabad|kolkata|pune|ahmedabad)\b",
    re.I,
)
_CLAIM = re.compile(
    r"\b(?:growing|increasing|rising|booming|high|strong|huge) (?:\w+[ -]){0,3}"
    r"(?:demand|market|interest|population|adoption|footfall|traffic|volume)\b",
    re.I,
)


def invented(text: str, given: str) -> bool:
    """Whether the text states a figure, a city or a market trend the founder never gave."""
    known = re.sub(r"[,\s]", "", given).lower()
    figures = (re.sub(r"[^\d.]", "", m).strip(".") for m in _FIGURE.findall(text))
    return (
        any(f and f not in known for f in figures)
        or any(c.lower() not in known for c in _CITY.findall(text))
        or any(
            re.sub(r"\s", "", m[0]).lower() not in known for m in _CLAIM.finditer(text)
        )
    )


def _keep_grounded(profile: dict, context: VentureProfileContext) -> dict:
    """Leaves out what the model made up. An emptied field falls back to the fixed wording."""
    given = " ".join(
        str(x)
        for x in (
            context.startup_name,
            context.startup_description,
            context.budget,
            context.location_context,
            context.customer_context,
        )
        if x
    )
    return {
        key: [x for x in value if not invented(x, given)]
        if key == "reasons"
        else ""
        if isinstance(value, str) and invented(value, given)
        else value
        for key, value in profile.items()
    }


def build_venture_profile_safely(context: VentureProfileContext) -> dict | None:
    """Build venture profile safely."""
    profile: GeneratedVentureProfile | None = ask_optional(
        get_llm_provider(),
        "the venture profile call",
        lambda p: p.generate_venture_profile(context),
    )
    if profile is None:
        return None
    dumped = _keep_grounded(profile.model_dump(), context)
    dumped["source"] = "llm"
    return dumped
