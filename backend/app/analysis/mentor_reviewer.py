"""Mentor reviewer for venture assessment."""

from __future__ import annotations

import json
import logging
import re

from app.ai.factory import get_llm_provider
from app.ai.grounding_validator import find_track_violation
from app.ai.india_context import find_geography_violation
from app.ai.optional_call import ask_optional
from app.ai.output_safety import title_case_names
from app.ai.schemas import _CITATION_CLAIM_PATTERN, GeneratedMentorAdvice, MentorContext
from app.analysis.business_plan import founder_priority_label, strategic_question_for
from app.analysis.discovery import stated_budget
from app.analysis.vocabulary import confident_archetype_label
from app.ml.business_archetype import track_of

logger = logging.getLogger(__name__)

_NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?")


def _numbers_in(text: str) -> set[str]:
    return set(_NUMBER_PATTERN.findall(text or ""))


def _known_names_from_baseline(baseline: dict, startup_name: str) -> set[str]:
    """Every legitimate multi-word Title-Case sequence an advice item is allowed to contain: the
    startup's own name, plus anything already present anywhere in the deterministic baseline
    (rubric dimension labels, capability labels, the venture positioning domain, any
    founder-submitted competitor name already recorded, etc.) — since none of that was invented by
    the model, it's definitionally safe. Anything else that looks like a two-or-more-word proper noun
    is treated as a possible invented company/claim."""
    known: set[str] = set()
    known |= title_case_names(startup_name)
    known |= title_case_names(json.dumps(baseline))
    return known


def _safe_advice_items(
    advice: GeneratedMentorAdvice,
    baseline: dict,
    startup_name: str,
    startup_description: str,
    business_track: str | None = None,
) -> list[dict]:
    """Safe advice items."""
    allowed_numbers = _numbers_in(startup_description) | _numbers_in(
        json.dumps(baseline)
    )
    known_names = _known_names_from_baseline(baseline, startup_name)

    safe_items: list[dict] = []
    for item in advice.advice:
        if _numbers_in(item.text) - allowed_numbers:
            logger.info(
                "Generated mentor advice item rejected: introduced an unsupported numeric claim"
            )
            continue
        unattested = [
            seq for seq in title_case_names(item.text) if seq not in known_names
        ]
        if unattested:
            logger.info(
                "Generated mentor advice item rejected: unattested proper-noun sequence %r",
                unattested,
            )
            continue
        if _CITATION_CLAIM_PATTERN.search(item.text):
            logger.info(
                "Generated mentor advice item rejected: citation/research-claim pattern"
            )
            continue
        violation = find_track_violation(item.text, business_track)
        if violation:
            logger.info(
                "Generated mentor advice item rejected: business-track-inappropriate term %r",
                violation,
            )
            continue
        geography_violation = find_geography_violation(item.text)
        if geography_violation:
            logger.info(
                "Generated mentor advice item rejected: non-Indian platform/currency term %r",
                geography_violation,
            )
            continue
        safe_items.append(item.model_dump())
    return safe_items


def build_mentor_context(
    startup_name: str,
    startup_description: str,
    baseline: dict,
    business_archetype: dict | None = None,
    market_evidence: dict | None = None,
    success_prediction: dict | None = None,
) -> MentorContext:
    """Build mentor context."""
    market_evidence = market_evidence or {}
    track = track_of(business_archetype)
    return MentorContext(
        startup_name=startup_name,
        startup_description=startup_description,
        venture_positioning_text=baseline["venture_positioning"],
        strengths=baseline["strengths"],
        real_weaknesses=baseline["real_weaknesses"],
        funding_level=baseline["mentor_verdict"]["readiness_level"],
        customer_and_market_facts=baseline["customer_and_market"],
        business_model_facts=baseline["business_model"],
        competitor_landscape_facts=baseline["competitor_landscape"],
        revenue_scenarios_facts=baseline["revenue_scenarios"],
        mvp_single_core_problem_facts=baseline["mvp_recommendation"][
            "single_core_problem"
        ],
        mvp_minimum_workflow_facts=baseline["mvp_recommendation"]["minimum_workflow"],
        mvp_success_metric_facts=baseline["mvp_recommendation"]["success_metric"],
        mvp_pilot_environment_facts=baseline["mvp_recommendation"]["pilot_environment"],
        idea_understanding_facts=baseline["idea_understanding"],
        business_archetype_label=confident_archetype_label(business_archetype),
        business_track=track,
        location_context=market_evidence.get("geography"),
        budget=stated_budget(market_evidence)["text"],
        stage=market_evidence.get("startup_stage"),
        success_predictor_signal=(success_prediction or {}).get(
            "pattern_signal_sentence"
        ),
        strategic_question=strategic_question_for(business_archetype, market_evidence),
        founder_priority_label=founder_priority_label(
            market_evidence.get("key_constraint")
        ),
    )


def review_mentor_safely(
    context: MentorContext,
    baseline: dict,
    startup_name: str,
    startup_description: str,
    prefetched: GeneratedMentorAdvice | None = None,
    allow_request: bool = True,
) -> dict:
    """Review mentor safely."""
    result = dict(baseline)
    result.setdefault("mentor_advice_items", [])

    if prefetched is not None:
        result["mentor_advice_items"] = _safe_advice_items(
            prefetched,
            baseline,
            startup_name,
            startup_description,
            context.business_track,
        )
        return result

    if not allow_request:
        return result

    provider_response = ask_optional(
        get_llm_provider(),
        "the mentor advisor call",
        lambda p: p.generate_mentor_advice(context),
    )
    if provider_response is None:
        return result

    result["mentor_advice_items"] = _safe_advice_items(
        provider_response,
        baseline,
        startup_name,
        startup_description,
        context.business_track,
    )
    return result
