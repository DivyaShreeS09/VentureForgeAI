"""Analysis workflow nodes that return state deltas; routing lives in orchestrator."""

from __future__ import annotations

import logging

from app.analysis import nature, planning
from app.analysis.ai_orchestration import fetch_unified_intelligence_safely
from app.analysis.business_model import generate_business_model
from app.analysis.business_plan import build_business_plan
from app.analysis.competitor_reviewer import suggest_competitor_possibilities_safely
from app.analysis.competitors import generate_competitor_analysis
from app.analysis.founder_dashboard import build_founder_dashboard
from app.analysis.idea_expansion import build_deterministic_idea_expansion
from app.analysis.idea_expansion_reviewer import (
    build_idea_expansion_context,
    generate_idea_expansion_safely,
)
from app.analysis.market import generate_market_analysis
from app.analysis.mentor_reviewer import build_mentor_context, review_mentor_safely
from app.analysis.mentor_synthesis import build_deterministic_mentor
from app.analysis.personas import generate_customer_persona
from app.analysis.positioning_reviewer import review_positioning_safely
from app.analysis.state import OrchestratorState, TraceStep
from app.analysis.strategic_opportunity import build_deterministic_strategic_opportunity
from app.analysis.strategic_opportunity_reviewer import (
    build_strategic_opportunity_context,
    generate_strategic_opportunity_safely,
)
from app.analysis.venture_positioning import (
    build_model_category,
    resolve_venture_positioning,
)
from app.analysis.venture_profile import (
    build_venture_profile_context,
    build_venture_profile_safely,
)
from app.analysis.vocabulary import confident_archetype_label
from app.core.config import settings
from app.ml.funding_readiness import assess_funding_readiness
from app.ml.positioning_taxonomy import score_taxonomy, taxonomy_is_ambiguous
from app.ml.predictor import IndustryClassifierUnavailable, predict_industry
from app.ml.revenue_scenario import estimate_revenue_scenario
from app.ml.success_predictor import SuccessPredictorUnavailable, predict_success

logger = logging.getLogger(__name__)

MIN_DESCRIPTION_LENGTH = 10


def _trace(node: str, status: str, detail: str | None = None) -> TraceStep:
    return {"node": node, "status": status, "detail": detail}


def input_validation_node(state: OrchestratorState) -> dict:
    errors: list[str] = []
    name = (state.get("startup_name") or "").strip()
    description = (state.get("startup_description") or "").strip()

    if not name:
        errors.append("startup_name is required")
    if len(description) < MIN_DESCRIPTION_LENGTH:
        errors.append(
            f"startup_description must be at least {MIN_DESCRIPTION_LENGTH} characters"
        )

    valid = not errors
    return {
        "validation": {"valid": valid, "errors": errors},
        "trace": [
            _trace(
                "input_validation",
                "ok" if valid else "error",
                "; ".join(errors) or None,
            )
        ],
    }


def industry_classification_node(state: OrchestratorState) -> dict:
    try:
        result = predict_industry(
            state.get("startup_name", ""), state.get("startup_description", "")
        )
        return {
            "industry_prediction": result,
            "trace": [_trace("industry_classification", "ok")],
        }
    except IndustryClassifierUnavailable as exc:
        logger.warning("Industry classifier unavailable: %s", exc)
        return {
            "industry_prediction": None,
            "trace": [_trace("industry_classification", "error", str(exc))],
        }


def funding_readiness_node(state: OrchestratorState) -> dict:
    assessment = assess_funding_readiness(state.get("funding_answers") or {})
    return {
        "funding_assessment": assessment,
        "trace": [_trace("funding_readiness", "ok")],
    }


def success_prediction_node(state: OrchestratorState) -> dict:
    metrics = state.get("company_metrics") or {}
    # The model reads a company's funding history. A new venture has none, and a figure made
    # from empty inputs would describe the training data, not this idea.
    if not any(metrics.get(k) for k in ("total_funding_usd", "funding_rounds")):
        return {
            "success_prediction": None,
            "trace": [
                _trace("success_prediction", "skipped", "no funding history was given")
            ],
        }
    industry_prediction = state.get("industry_prediction")
    try:
        result = predict_success(
            total_funding_usd=metrics.get("total_funding_usd"),
            funding_rounds=metrics.get("funding_rounds"),
            founded_year=metrics.get("founded_year"),
            country_code=metrics.get("country_code"),
            industry=(industry_prediction or {}).get("predicted_industry"),
        )
        return {
            "success_prediction": result,
            "trace": [_trace("success_prediction", "ok")],
        }
    except SuccessPredictorUnavailable as exc:
        logger.warning("Success predictor unavailable: %s", exc)
        return {
            "success_prediction": None,
            "trace": [_trace("success_prediction", "error", str(exc))],
        }


def revenue_estimate_node(state: OrchestratorState) -> dict:
    assumptions = state.get("revenue_assumptions") or {}
    venture_positioning = state.get("venture_positioning") or {}
    model_category = state.get("model_category") or {}
    business_archetype = state.get("business_archetype") or venture_positioning.get(
        "business_archetype"
    )
    result = estimate_revenue_scenario(
        price_per_customer_usd=assumptions.get("price_per_customer_usd"),
        initial_customers=assumptions.get("initial_customers"),
        monthly_growth_rate_pct=assumptions.get("monthly_growth_rate_pct"),
        gross_margin_pct=assumptions.get("gross_margin_pct"),
        primary_domain=venture_positioning.get("primary_domain"),
        model_category_label=model_category.get("label"),
        recurring_revenue_assumption_appropriate=(
            business_archetype.get("recurring_revenue_assumption_appropriate")
            if business_archetype
            else None
        ),
        business_archetype=business_archetype,
        founder_currency=(state.get("market_evidence") or {}).get(
            "available_capital_currency"
        ),
    )
    return {
        "revenue_estimate": result,
        "trace": [_trace("revenue_estimate", "ok")],
    }


def market_analysis_node(state: OrchestratorState) -> dict:
    venture_positioning = state.get("venture_positioning") or {}
    business_archetype = state.get("business_archetype") or venture_positioning.get(
        "business_archetype"
    )
    market_evidence = state.get("market_evidence") or {}
    result = generate_market_analysis(
        industry_prediction=state.get("industry_prediction"),
        funding_assessment=state.get("funding_assessment") or {},
        market_evidence=market_evidence,
        business_archetype=business_archetype,
    )
    result["live_market_context"] = {
        "summary": "No live market evidence was available for this analysis.",
        "citations": [],
        "grounded": False,
    }
    return {
        "market_intelligence": result,
        "trace": [_trace("market_analysis", "ok")],
    }


def competitor_analysis_node(state: OrchestratorState) -> dict:
    market_evidence = state.get("market_evidence") or {}
    known_competitors = market_evidence.get("known_competitors") or []
    model_category = state.get("model_category") or {}
    venture_positioning = state.get("venture_positioning") or {}

    # Only worth asking local model for category-level possibilities when the founder didn't already
    # name real competitors themselves — never invoked otherwise, keeping this deterministic and
    # network-free in the common case.
    unverified_possibilities: list[dict] = []
    if not known_competitors:
        unverified_possibilities = suggest_competitor_possibilities_safely(
            state.get("startup_description", ""),
            model_category.get("label"),
            venture_positioning.get("primary_domain"),
            business_archetype=_business_archetype(state),
            market_evidence=market_evidence,
        )

    result = generate_competitor_analysis(
        known_competitors=known_competitors,
        industry_prediction=state.get("industry_prediction"),
        unverified_possibilities=unverified_possibilities,
        business_archetype=_business_archetype(state),
    )
    return {
        "competitor_analysis": result,
        "trace": [_trace("competitor_analysis", "ok")],
    }


def customer_persona_node(state: OrchestratorState) -> dict:
    result = generate_customer_persona(
        market_evidence=state.get("market_evidence") or {},
        industry_prediction=state.get("industry_prediction"),
        business_archetype=_business_archetype(state),
    )
    return {
        "customer_personas": result,
        "trace": [_trace("customer_persona", "ok")],
    }


def business_model_node(state: OrchestratorState) -> dict:
    venture_positioning = state.get("venture_positioning") or {}
    business_archetype = (
        state.get("business_archetype")
        or venture_positioning.get("business_archetype")
        or {}
    )
    result = generate_business_model(
        startup_description=state.get("startup_description", ""),
        market_evidence=state.get("market_evidence") or {},
        revenue_estimate=state.get("revenue_estimate") or {},
        funding_assessment=state.get("funding_assessment") or {},
        recurring_revenue_model_appropriate=business_archetype.get(
            "recurring_revenue_assumption_appropriate", True
        ),
    )
    return {
        "business_model": result,
        "trace": [_trace("business_model", "ok")],
    }


def venture_positioning_node(state: OrchestratorState) -> dict:
    """Venture positioning node."""
    industry_prediction = state.get("industry_prediction")
    description = state.get("startup_description", "")
    model_category = build_model_category(industry_prediction)
    taxonomy_result = score_taxonomy(description)
    market_evidence = state.get("market_evidence") or {}
    answers = market_evidence.get("discovery") or {}
    business_archetype = nature.describe(
        description,
        market_evidence,
        nature.read(description) if answers.get("has_idea", True) else None,
    )

    needs_review = taxonomy_is_ambiguous(taxonomy_result["candidates"]) or (
        model_category or {}
    ).get("is_uncertain", True)
    provider_recommendation = None
    if needs_review and not settings.ollama_enabled:
        candidate_domains = [c["domain"] for c in taxonomy_result["candidates"][:5]]
        provider_recommendation = review_positioning_safely(
            description,
            model_category,
            candidate_domains,
            market_evidence=state.get("market_evidence"),
        )

    resolution = resolve_venture_positioning(
        taxonomy_result, model_category, provider_recommendation
    )
    # Nested inside venture_positioning (rather than a sibling top-level field) so it flows
    # through the exact same, already-persisted path — evaluation.synthesize passes venture_positioning
    # through unchanged into judge_summary, which is what's actually written to the analyses row.
    # No new DB column, no new API field to keep in sync; every existing consumer of
    # venture_positioning is unaffected since this only adds a key, never changes one.
    venture_positioning = {
        **resolution["venture_positioning"],
        "business_archetype": business_archetype,
    }

    return {
        "model_category": model_category,
        "taxonomy_candidates": taxonomy_result["candidates"],
        "business_archetype": business_archetype,
        "gemini_structured_recommendation": (
            provider_recommendation.model_dump()
            if provider_recommendation is not None
            else None
        ),
        "gemini_rationale": provider_recommendation.rationale
        if provider_recommendation is not None
        else None,
        "venture_positioning": venture_positioning,
        "positioning_correction_rationale": resolution["correction_rationale"],
        "trace": [_trace("venture_positioning", "ok")],
    }


def venture_profile_node(state: OrchestratorState) -> dict:
    """Venture profile node."""
    context = build_venture_profile_context(
        startup_name=state.get("startup_name"),
        startup_description=state.get("startup_description"),
        business_archetype=state.get("business_archetype"),
        market_evidence=state.get("market_evidence"),
    )
    venture_profile = build_venture_profile_safely(context)
    return {
        "venture_profile": venture_profile,
        "trace": [
            _trace(
                "venture_profile",
                "ok" if venture_profile else "skipped",
                None if venture_profile else "no provider or unvalidated response",
            )
        ],
    }


def mentor_synthesis_node(state: OrchestratorState) -> dict:
    """Full Mentor Orchestration phase: reconciles the Judge Agent's output plus every
    business-intelligence agent's output into one coherent MentorInterpretation (see
    app.analysis.mentor_synthesis). Always runs the deterministic synthesis first (the complete
    fallback — see that module's docstring), then optionally lets the model rephrase a narrow,
    safety-checked subset of it (app.analysis.mentor_reviewer) — never the other way around.
    """
    judge_summary = state.get("judge_summary")
    if judge_summary is None:
        # The judge node already failed upstream (see orchestrator._judge_node) — nothing to
        # synthesize a mentor result from.
        return {
            "mentor_interpretation": None,
            "trace": [
                _trace("mentor_synthesis", "skipped", "judge_summary unavailable")
            ],
        }

    startup_name = state.get("startup_name", "")
    startup_description = state.get("startup_description", "")
    baseline = build_deterministic_mentor(
        startup_name=startup_name,
        startup_description=startup_description,
        judge_summary=judge_summary,
        funding_assessment=state.get("funding_assessment") or {},
        success_prediction=state.get("success_prediction"),
        revenue_estimate=state.get("revenue_estimate"),
        market_intelligence=state.get("market_intelligence"),
        competitor_analysis=state.get("competitor_analysis"),
        customer_personas=state.get("customer_personas"),
        business_model=state.get("business_model"),
        market_evidence=state.get("market_evidence") or {},
        venture_profile=state.get("venture_profile"),
    )

    venture_positioning = judge_summary.get("venture_positioning") or {}
    business_archetype = venture_positioning.get("business_archetype")
    market_evidence = state.get("market_evidence")

    context = build_mentor_context(
        startup_name,
        startup_description,
        baseline,
        business_archetype=business_archetype,
        market_evidence=market_evidence,
        success_prediction=state.get("success_prediction"),
    )

    # AI Call-Site Consolidation: everything idea_expansion_node/strategic_opportunity_node need to
    # build their own contexts (feature_gap_analysis, mvp_recommendation, founder_guidance_items)
    # already exists in `baseline` at this point — built by build_deterministic_mentor above, before
    # any provider call — so all three contexts can be built here and answered by ONE combined
    # provider call instead of three separate ones. See app.analysis.ai_orchestration for the
    # never-raising wrapper and the fallback contract when this fails.
    feature_gap = baseline.get("feature_gap_analysis") or {}
    mvp_recommendation = baseline.get("mvp_recommendation") or {}
    funding_level = (baseline.get("mentor_verdict") or {}).get(
        "readiness_level", "early_stage"
    )
    idea_expansion_context = build_idea_expansion_context(
        startup_name,
        startup_description,
        venture_positioning,
        feature_gap,
        mvp_recommendation,
        funding_level,
        business_archetype=business_archetype,
        market_evidence=market_evidence,
    )
    strategic_opportunity_context = build_strategic_opportunity_context(
        startup_name,
        startup_description,
        venture_positioning,
        state.get("market_intelligence"),
        state.get("business_model"),
        state.get("competitor_analysis"),
        feature_gap,
        funding_level,
        business_archetype=business_archetype,
        market_evidence=market_evidence,
    )
    unified = fetch_unified_intelligence_safely(
        context, idea_expansion_context, strategic_opportunity_context
    )

    mentor_result = review_mentor_safely(
        context,
        baseline,
        startup_name,
        startup_description,
        prefetched=unified.mentor_advice if unified is not None else None,
        allow_request=False,
    )
    return {
        "mentor_interpretation": mentor_result,
        "_prefetched_idea_expansion_ai": unified.idea_expansion
        if unified is not None
        else None,
        "_prefetched_strategic_opportunity_ai": unified.strategic_opportunity
        if unified is not None
        else None,
        "trace": [_trace("mentor_synthesis", "ok")],
    }


def idea_expansion_node(state: OrchestratorState) -> dict:
    """Idea expansion node."""
    mentor = state.get("mentor_interpretation")
    if mentor is None:
        return {
            "idea_expansion": None,
            "trace": [
                _trace("idea_expansion", "skipped", "mentor_interpretation unavailable")
            ],
        }

    venture_positioning = (state.get("judge_summary") or {}).get(
        "venture_positioning"
    ) or {}
    feature_gap = mentor.get("feature_gap_analysis") or {}
    mvp_recommendation = mentor.get("mvp_recommendation") or {}
    funding_level = (mentor.get("mentor_verdict") or {}).get(
        "readiness_level", "early_stage"
    )
    startup_name = state.get("startup_name", "")
    startup_description = state.get("startup_description", "")

    baseline = build_deterministic_idea_expansion(
        venture_positioning,
        feature_gap,
        mvp_recommendation,
        state.get("market_evidence") or {},
    )
    context = build_idea_expansion_context(
        startup_name,
        startup_description,
        venture_positioning,
        feature_gap,
        mvp_recommendation,
        funding_level,
        business_archetype=venture_positioning.get("business_archetype"),
        market_evidence=state.get("market_evidence"),
    )
    result = generate_idea_expansion_safely(
        context,
        baseline,
        prefetched=state.get("_prefetched_idea_expansion_ai"),
        allow_request=False,
    )
    return {"idea_expansion": result, "trace": [_trace("idea_expansion", "ok")]}


def strategic_opportunity_node(state: OrchestratorState) -> dict:
    """Strategic opportunity node."""
    mentor = state.get("mentor_interpretation")
    if mentor is None:
        return {
            "strategic_opportunity": None,
            "trace": [
                _trace(
                    "strategic_opportunity",
                    "skipped",
                    "mentor_interpretation unavailable",
                )
            ],
        }

    judge_summary = state.get("judge_summary") or {}
    venture_positioning = judge_summary.get("venture_positioning") or {}
    feature_gap = mentor.get("feature_gap_analysis") or {}
    founder_guidance_items = mentor.get("founder_guidance_items") or []
    funding_assessment = state.get("funding_assessment") or {}
    funding_level = (mentor.get("mentor_verdict") or {}).get(
        "readiness_level", "early_stage"
    )
    market_intelligence = state.get("market_intelligence")
    customer_personas = state.get("customer_personas")
    business_model = state.get("business_model")
    competitor_analysis = state.get("competitor_analysis")
    startup_name = state.get("startup_name", "")
    startup_description = state.get("startup_description", "")

    baseline = build_deterministic_strategic_opportunity(
        venture_positioning,
        market_intelligence,
        customer_personas,
        business_model,
        competitor_analysis,
        feature_gap,
        founder_guidance_items,
        funding_assessment,
        startup_description=startup_description,
    )
    context = build_strategic_opportunity_context(
        startup_name,
        startup_description,
        venture_positioning,
        market_intelligence,
        business_model,
        competitor_analysis,
        feature_gap,
        funding_level,
        business_archetype=venture_positioning.get("business_archetype"),
        market_evidence=state.get("market_evidence"),
    )
    result = generate_strategic_opportunity_safely(
        context,
        baseline,
        prefetched=state.get("_prefetched_strategic_opportunity_ai"),
        allow_request=False,
    )
    return {
        "strategic_opportunity": result,
        "trace": [_trace("strategic_opportunity", "ok")],
    }


def business_plan_node(state: OrchestratorState) -> dict:
    """Founder Value & Output Quality Product Architecture Correction — see
    app.analysis.business_plan. Fully deterministic, no network call; wires already-computed signals
    (business_archetype, market_evidence, revenue_assumptions, capital guidance, funding stage
    ladder, pilot_roadmap, risk_assessment) into the founder-first plan the Reveal page now leads
    with.
    """
    mentor = state.get("mentor_interpretation")
    if mentor is None:
        return {
            "business_plan": None,
            "founder_dashboard": None,
            "trace": [
                _trace("business_plan", "skipped", "mentor_interpretation unavailable")
            ],
        }

    judge_summary = state.get("judge_summary") or {}
    venture_positioning = judge_summary.get("venture_positioning") or {}
    business_archetype = venture_positioning.get("business_archetype") or {}
    market_intelligence = state.get("market_intelligence") or {}
    funding_stage_ladder = mentor.get("funding_stage_ladder") or {}

    result = build_business_plan(
        business_archetype=business_archetype,
        market_evidence=state.get("market_evidence") or {},
        revenue_assumptions=state.get("revenue_assumptions") or {},
        capital_context=market_intelligence.get("capital_context"),
        capital_guidance=market_intelligence.get("capital_guidance"),
        current_stage_label=funding_stage_ladder.get("current_stage_label"),
        next_stage_label=funding_stage_ladder.get("next_stage_label"),
        risk_assessment=state.get("risk_assessment"),
        startup_description=state.get("startup_description"),
        current_stage=funding_stage_ladder.get("current_stage"),
        concise_verdict=(mentor.get("mentor_verdict") or {}).get("concise_verdict"),
        startup_name=state.get("startup_name"),
        venture_profile=state.get("venture_profile"),
    )
    founder_dashboard = build_founder_dashboard(result)
    return {
        "business_plan": result,
        "founder_dashboard": founder_dashboard,
        "trace": [_trace("business_plan", "ok")],
    }


def evidence_confidence_check_node(state: OrchestratorState) -> dict:
    notes: list[str] = []
    low_confidence = False

    prediction = state.get("industry_prediction")
    if prediction is None:
        notes.append("Industry classification unavailable — treat industry as unknown.")
        low_confidence = True
    elif prediction.get("is_uncertain"):
        low_confidence = True
        notes.extend(prediction.get("uncertainty_reasons", []))
        # This branch only runs when the classifier itself reports low confidence — exactly the
        # situation where a raw predicted_industry label is most likely to be dilution-driven
        # noise. Prefer the confident business_archetype label here too, same gate as
        # app.analysis.planning._display_domain, rather than quoting the shaky raw label verbatim.
        display_label = (
            confident_archetype_label(_business_archetype(state))
            or prediction["predicted_industry"]
        )
        notes.append(
            f"Top alternative(s) should be considered alongside '{display_label}'."
        )

    assessment = state.get("funding_assessment") or {}
    missing = assessment.get("missing_evidence", [])
    if missing:
        notes.append(
            f"Funding readiness score is penalized by {len(missing)} missing evidence field(s)."
        )

    return {
        "evidence_check": {"low_confidence": low_confidence, "notes": notes},
        "trace": [_trace("evidence_confidence_check", "ok")],
    }


def segment_customers_node(state: OrchestratorState) -> dict:
    segment = planning.customer_segment(
        state.get("industry_prediction"),
        state.get("funding_assessment") or {},
        customer_rfm=state.get("customer_rfm"),
        business_archetype=_business_archetype(state),
        customer_type=(state.get("market_evidence") or {}).get("customer_type"),
    )
    return {
        "customer_segment": segment,
        "trace": [_trace("customer_segmentation", "ok", segment["method"])],
    }


def _business_archetype(state: OrchestratorState) -> dict | None:
    """Business archetype."""
    return state.get("business_archetype") or (
        state.get("venture_positioning") or {}
    ).get("business_archetype")


def rank_actions_node(state: OrchestratorState) -> dict:
    actions = planning.ranked_actions(
        state.get("funding_assessment") or {},
        state.get("industry_prediction"),
        state.get("customer_segment") or {},
        business_archetype=_business_archetype(state),
        startup_stage=(state.get("market_evidence") or {}).get("startup_stage"),
    )
    return {
        "ranked_actions": actions,
        "trace": [_trace("recommendation_ranking", "ok", f"{len(actions)} action(s)")],
    }


def surface_innovation_node(state: OrchestratorState) -> dict:
    output = planning.innovation(
        state.get("industry_prediction"),
        state.get("funding_assessment") or {},
        business_archetype=_business_archetype(state),
        startup_stage=(state.get("market_evidence") or {}).get("startup_stage"),
    )
    return {"innovation_opportunities": output, "trace": [_trace("innovation", "ok")]}


def assess_risks_node(state: OrchestratorState) -> dict:
    output = planning.risks(
        state.get("funding_assessment") or {},
        state.get("industry_prediction"),
        business_archetype=_business_archetype(state),
        location=(state.get("market_evidence") or {}).get("geography"),
    )
    return {"risk_assessment": output, "trace": [_trace("risk_assessment", "ok")]}


def plan_growth_strategy_node(state: OrchestratorState) -> dict:
    output = planning.growth_strategy(
        state.get("customer_segment") or {},
        state.get("ranked_actions") or [],
        state.get("industry_prediction"),
        business_archetype=_business_archetype(state),
        startup_stage=(state.get("market_evidence") or {}).get("startup_stage"),
    )
    return {"growth_strategy": output, "trace": [_trace("growth_strategy", "ok")]}


def build_pitch_deck_node(state: OrchestratorState) -> dict:
    output = planning.pitch_deck(
        state.get("startup_name", ""),
        state.get("startup_description", ""),
        state.get("industry_prediction"),
        state.get("funding_assessment") or {},
        state.get("customer_segment") or {},
        state.get("ranked_actions") or [],
        business_archetype=_business_archetype(state),
        key_constraint=(state.get("market_evidence") or {}).get("key_constraint"),
        venture_profile=state.get("venture_profile"),
    )
    return {"pitch_deck": output, "trace": [_trace("pitch_deck", "ok")]}
