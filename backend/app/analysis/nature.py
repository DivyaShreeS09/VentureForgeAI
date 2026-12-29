"""What kind of venture an idea describes, read from the founder's own words.

The local model answers a few narrow questions about the idea, so a venture nobody planned for
is still understood. Without a model the keyword archetypes answer; when they do not recognise
the idea either, nothing is assumed and every workspace is offered equally."""

from __future__ import annotations

import re

from app.ai.factory import get_llm_provider
from app.ai.optional_call import ask_optional
from app.ai.schemas import IdeaText, VentureReading
from app.analysis import discovery
from app.ml.business_archetype import (
    ARCHETYPES,
    GENERIC_FALLBACK,
    apply_founder_declared_type,
    detect_business_archetype,
    question_track_for,
)
from app.schemas.discovery import Discovery

# Useful to any venture, whatever it sells.
ALWAYS = ("overview", "blueprint", "research", "finance", "launch")


def read(description: str) -> VentureReading | None:
    """The model's reading, or None when there is no model or no usable answer."""
    return ask_optional(
        get_llm_provider(),
        "reading the kind of venture",
        lambda p: p.read_nature(IdeaText(description=description)),
    )


# What is cooked, brewed or baked is made, but nobody draws it as a product.
_EATEN = re.compile(
    r"\b(food|meals?|snacks?|coffee|tea|juices?|drinks?|bak(?:ed|ery)|breads?|cakes?|"
    r"cookies|sweets|pickles|dish(?:es)?|lunch(?:es)?|tiffins?|spices?|catering)\b",
    re.IGNORECASE,
)


def _designed(reading: VentureReading) -> bool:
    return (
        reading.physical_goods == "makes"
        and reading.kind != "physical_local_business"
        and not _EATEN.search(f"{reading.label} {reading.sells}")
    )


def _needs(reading: VentureReading) -> dict:
    return {
        "location": reading.place_matters or reading.premises,
        "space": reading.premises,
        "product": _designed(reading),
        "software": reading.software,
        "procurement": reading.buys_goods,
    }


def _needs_from_keywords(found: dict) -> dict | None:
    if found["archetype"] == GENERIC_FALLBACK:
        return None
    return {
        "location": found["location_dependent"],
        "space": found["location_dependent"],
        "product": found["archetype"] == "manufacturing_hardware",
        "software": found["archetype"] in ("software_saas", "marketplace"),
        "procurement": found["physical_operations"],
    }


def _track(kind: str, needs: dict, customers_visit: bool) -> str:
    """Which set of planning questions fits: what the idea involves decides, not its sector."""
    # A walk-in place. A plant or an unusual site that people visit is not one.
    walk_in = kind not in ("manufacturing_hardware", GENERIC_FALLBACK)
    if needs["space"] and customers_visit and walk_in:
        return "physical_local"
    if kind == "retail_ecommerce":
        return "ecommerce"
    if needs["product"] or needs["space"]:
        return "general"
    if needs["software"]:
        return "digital"
    return "service" if question_track_for(kind) == "service" else "general"


_READ = "read from the founder's description"


def was_read(found: dict) -> bool:
    """Whether `describe` had a reading of the idea, not just its keywords."""
    return found.get("key_evidence") == [_READ]


def describe(
    description: str,
    evidence: dict | None = None,
    reading: VentureReading | None = None,
) -> dict:
    """The venture's archetype and what it needs, from the founder's answers, the model's
    reading and, without a reading, the keywords. Pure: it calls nothing."""
    evidence = evidence or {}
    answers = evidence.get("discovery")
    answers = Discovery.model_validate(answers) if answers else None
    found = detect_business_archetype(description, evidence.get("customer_type"))
    if reading is None:
        implied = _needs_from_keywords(found)
        found = apply_founder_declared_type(
            found, evidence.get("founder_declared_business_type")
        )
        if not answers:
            implied = _needs_from_keywords(found)
        return {**found, "needs": discovery.merge_needs(answers, implied)}
    kind = reading.kind if reading.kind in ARCHETYPES else GENERIC_FALLBACK
    needs = discovery.merge_needs(answers, _needs(reading))
    return {
        **found,
        "archetype": kind,
        "label": reading.label,
        "confidence": 0.6 if kind == GENERIC_FALLBACK else 0.8,
        "key_evidence": [_READ],
        "alternative_interpretations": [],
        "physical_operations": needs["procurement"],
        "location_dependent": needs["location"],
        "recurring_revenue_assumption_appropriate": reading.pays == "monthly",
        "is_uncertain": False,
        "question_track": _track(kind, needs, reading.customers_visit),
        "reach": reading.reach,
        "suppliers": reading.suppliers if needs["procurement"] else "",
        "needs": needs,
    }


def workspaces(found: dict) -> list[str]:
    """The workspaces this venture is likely to need; empty when nothing is known yet."""
    if not (needs := found.get("needs")):
        return []
    return [*ALWAYS, *(name for name, needed in needs.items() if needed)]
