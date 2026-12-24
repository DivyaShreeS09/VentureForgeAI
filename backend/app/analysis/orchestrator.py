"""The analysis pipeline: a fixed sequence of steps shared by blocking and streaming runs."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from typing import Any

from app.analysis import evaluation as judge_agent
from app.analysis.causal_reasoning import build_causal_reasoning
from app.analysis.counterfactual_simulation import build_counterfactual_simulation
from app.analysis.decisions import build_decision_synthesis
from app.analysis.nodes import (
    assess_risks_node,
    build_pitch_deck_node,
    business_model_node,
    business_plan_node,
    competitor_analysis_node,
    customer_persona_node,
    evidence_confidence_check_node,
    funding_readiness_node,
    idea_expansion_node,
    industry_classification_node,
    input_validation_node,
    market_analysis_node,
    mentor_synthesis_node,
    plan_growth_strategy_node,
    rank_actions_node,
    revenue_estimate_node,
    segment_customers_node,
    strategic_opportunity_node,
    success_prediction_node,
    surface_innovation_node,
    venture_positioning_node,
    venture_profile_node,
)
from app.analysis.state import OrchestratorState
from app.analysis.validation import run_output_quality_gate

logger = logging.getLogger(__name__)

PersistFn = Callable[[OrchestratorState], None]


def _judge_node(state: OrchestratorState) -> dict:
    try:
        industry_prediction = state.get("industry_prediction")
        funding_assessment = state.get("funding_assessment") or {}
        summary = judge_agent.synthesize(
            industry_prediction,
            funding_assessment,
            state.get("evidence_check") or {},
            success_prediction=state.get("success_prediction"),
            revenue_estimate=state.get("revenue_estimate"),
            market_intelligence=state.get("market_intelligence"),
            competitor_analysis=state.get("competitor_analysis"),
            customer_personas=state.get("customer_personas"),
            business_model=state.get("business_model"),
            model_category=state.get("model_category"),
            venture_positioning=state.get("venture_positioning"),
            taxonomy_candidates=state.get("taxonomy_candidates"),
            provider_structured_recommendation=state.get(
                "gemini_structured_recommendation"
            ),
            provider_rationale=state.get("gemini_rationale"),
            positioning_correction_rationale=state.get(
                "positioning_correction_rationale"
            ),
            market_evidence=state.get("market_evidence"),
            customer_segment=state.get("customer_segment"),
            ranked_actions=state.get("ranked_actions"),
            risks=state.get("risk_assessment"),
            startup_name=state.get("startup_name") or "",
            startup_description=state.get("startup_description") or "",
        )
        # local model-quota audit (local model-deployment-vs-tests pass): a local model call for `llm_narrative`
        # used to run here unconditionally on every analysis, producing output no frontend
        # component renders (confirmed: the only reference to `llm_narrative` in frontend/src is
        # its type declaration, never read by any component) — removed to stop spending judging-day
        # quota on content nobody sees.
        summary["llm_narrative"] = None
        return {
            "judge_summary": summary,
            "trace": [{"node": "judge", "status": "ok", "detail": None}],
        }
    except ValueError as exc:
        return {
            "judge_summary": None,
            "status": "FAILED",
            "error": str(exc),
            "trace": [{"node": "judge", "status": "error", "detail": str(exc)}],
        }


def _decision_synthesis_node(state: OrchestratorState) -> dict:
    """Decision synthesis node."""
    judge_summary = state.get("judge_summary")
    if judge_summary is None:
        return {
            "trace": [
                {
                    "node": "decision_synthesis",
                    "status": "skipped",
                    "detail": "judge_summary unavailable",
                }
            ]
        }

    decision_synthesis = build_decision_synthesis(
        evidence_ledger=judge_summary.get("evidence_ledger"),
        evidence_ledger_summary=judge_summary.get("evidence_ledger_summary"),
        venture_frame=judge_summary.get("venture_frame"),
        hypothesis_set=judge_summary.get("hypothesis_set"),
        contradiction_set=judge_summary.get("contradiction_set"),
        alternative_explanation_set=judge_summary.get("alternative_explanation_set"),
        funding_assessment=state.get("funding_assessment"),
        industry_prediction=state.get("industry_prediction"),
        success_prediction=state.get("success_prediction"),
        strategic_opportunity=state.get("strategic_opportunity"),
        founder_guidance_items=judge_summary.get("founder_guidance_items"),
        ranked_actions=state.get("ranked_actions"),
        risk_assessment=state.get("risk_assessment"),
        market_evidence=state.get("market_evidence"),
    )
    updated_summary = {**judge_summary, "decision_synthesis": decision_synthesis}
    return {
        "judge_summary": updated_summary,
        "trace": [{"node": "decision_synthesis", "status": "ok", "detail": None}],
    }


def _causal_reasoning_node(state: OrchestratorState) -> dict:
    """Causal reasoning node."""
    judge_summary = state.get("judge_summary")
    if judge_summary is None:
        return {
            "trace": [
                {
                    "node": "causal_reasoning",
                    "status": "skipped",
                    "detail": "judge_summary unavailable",
                }
            ]
        }

    causal_reasoning = build_causal_reasoning(
        decision_synthesis=judge_summary.get("decision_synthesis"),
        venture_frame=judge_summary.get("venture_frame"),
        funding_assessment=state.get("funding_assessment"),
        strategic_opportunity=state.get("strategic_opportunity"),
        founder_guidance_items=judge_summary.get("founder_guidance_items"),
    )
    updated_summary = {**judge_summary, "causal_reasoning": causal_reasoning}
    return {
        "judge_summary": updated_summary,
        "trace": [{"node": "causal_reasoning", "status": "ok", "detail": None}],
    }


def _counterfactual_simulation_node(state: OrchestratorState) -> dict:
    """Counterfactual simulation node."""
    judge_summary = state.get("judge_summary")
    if judge_summary is None:
        return {
            "trace": [
                {
                    "node": "counterfactual_simulation",
                    "status": "skipped",
                    "detail": "judge_summary unavailable",
                }
            ]
        }

    counterfactual_simulation = build_counterfactual_simulation(
        evidence_ledger=judge_summary.get("evidence_ledger"),
        venture_frame=judge_summary.get("venture_frame"),
        funding_assessment=state.get("funding_assessment"),
        decision_synthesis=judge_summary.get("decision_synthesis"),
        causal_reasoning=judge_summary.get("causal_reasoning"),
        hypothesis_set=judge_summary.get("hypothesis_set"),
        contradiction_set=judge_summary.get("contradiction_set"),
        alternative_explanation_set=judge_summary.get("alternative_explanation_set"),
        strategic_opportunity=state.get("strategic_opportunity"),
        founder_guidance_items=judge_summary.get("founder_guidance_items"),
        ranked_actions=state.get("ranked_actions"),
        risk_assessment=state.get("risk_assessment"),
    )
    updated_summary = {
        **judge_summary,
        "counterfactual_simulation": counterfactual_simulation,
    }
    return {
        "judge_summary": updated_summary,
        "trace": [
            {"node": "counterfactual_simulation", "status": "ok", "detail": None}
        ],
    }


def _make_persistence_node(
    persist_fn: PersistFn | None,
) -> Callable[[OrchestratorState], dict]:
    def persistence_node(state: OrchestratorState) -> dict:
        # The run is terminal here: either an upstream node already set FAILED, or every prior
        # node succeeded and the run is COMPLETED. Persistence is the single place that decides
        # and saves this terminal status — final_response only formats what was just persisted.
        final_status = "FAILED" if state.get("status") == "FAILED" else "COMPLETED"
        persisted_state = {**state, "status": final_status}
        if persist_fn is not None:
            persist_fn(persisted_state)
        return {
            "status": final_status,
            "trace": [{"node": "persistence", "status": "ok", "detail": None}],
        }

    return persistence_node


def _final_response_node(state: OrchestratorState) -> dict:
    detail = "run failed upstream" if state.get("status") == "FAILED" else None
    trace_entries = [{"node": "final_response", "status": "ok", "detail": detail}]
    if state.get("status") != "FAILED":
        business_archetype = state.get("business_archetype") or {}
        market_evidence = state.get("market_evidence") or {}
        # Scoped to generated/founder-facing output only — never the founder's own raw
        # `startup_description`/`funding_answers`, which are free text the founder wrote and would
        # cause meaningless false positives (e.g. a founder who literally typed "$50" themselves).
        generated_output = {
            key: state.get(key)
            for key in (
                "judge_summary",
                "mentor_interpretation",
                "idea_expansion",
                "strategic_opportunity",
                "business_plan",
                "founder_dashboard",
                "ranked_actions",
                "innovation_opportunities",
                "risk_assessment",
                "growth_strategy",
                "student3_outputs",
                "market_intelligence",
                "competitor_analysis",
                "customer_personas",
                "business_model",
                "revenue_estimate",
            )
        }
        report = run_output_quality_gate(
            generated_output,
            business_track=business_archetype.get("question_track"),
            stage=market_evidence.get("startup_stage"),
        )
        if not report["passed"]:
            trace_entries.append(
                {
                    "node": "output_quality_gate",
                    "status": "flagged",
                    "detail": "; ".join(
                        f"{f['check']}: {f['detail']}" for f in report["flags"]
                    ),
                }
            )
    return {"trace": trace_entries}


def _invalid_input_node(state: OrchestratorState) -> dict:
    return {
        "status": "FAILED",
        "error": "; ".join(state["validation"]["errors"]),
        "trace": [{"node": "invalid_input", "status": "error", "detail": None}],
    }


# The order is the pipeline. A step receives the whole state and returns only what it changed.
# Step names are not output keys; they are what progress events and the stored trace use, so
# they stay stable. `resolve_venture_positioning` runs right after classification because
# revenue and competitor defaults depend on `venture_positioning.primary_domain`.
PIPELINE: tuple[tuple[str, Callable[[OrchestratorState], dict]], ...] = (
    ("industry_classification", industry_classification_node),
    ("resolve_venture_positioning", venture_positioning_node),
    ("build_venture_profile", venture_profile_node),
    ("funding_readiness", funding_readiness_node),
    ("predict_success", success_prediction_node),
    ("estimate_revenue", revenue_estimate_node),
    ("analyze_market", market_analysis_node),
    ("analyze_competitors", competitor_analysis_node),
    ("build_customer_persona", customer_persona_node),
    ("evaluate_business_model", business_model_node),
    ("segment_customers", segment_customers_node),
    ("rank_actions", rank_actions_node),
    ("surface_innovation", surface_innovation_node),
    ("assess_risks", assess_risks_node),
    ("plan_growth_strategy", plan_growth_strategy_node),
    ("build_pitch_deck", build_pitch_deck_node),
    ("evidence_confidence_check", evidence_confidence_check_node),
    ("judge", _judge_node),
    ("mentor_synthesis", mentor_synthesis_node),
    ("expand_ideas", idea_expansion_node),
    ("discover_strategic_opportunities", strategic_opportunity_node),
    ("build_business_plan", business_plan_node),
    ("synthesize_decision", _decision_synthesis_node),
    ("reason_causally", _causal_reasoning_node),
    ("simulate_counterfactuals", _counterfactual_simulation_node),
)


def _merge(state: dict[str, Any], delta: dict[str, Any]) -> None:
    """Apply a step's changes: trace entries accumulate, every other key is replaced."""
    for key, value in delta.items():
        if key == "trace":
            state["trace"] = [*state.get("trace", []), *value]
        else:
            state[key] = value


def _walk(
    initial_state: OrchestratorState, persist_fn: PersistFn | None
) -> Iterator[tuple[str, dict]]:
    """Run the steps in order, yielding (step name, what it changed) as each one finishes.

    Invalid input skips the analysis steps and goes straight to persistence, which records
    the failure. Persistence is the only place that decides and saves the terminal status."""
    state: dict[str, Any] = dict(initial_state)

    def run(name: str, step: Callable[[OrchestratorState], dict]):
        delta = step(state)  # type: ignore[arg-type]
        _merge(state, delta)
        return name, delta

    yield run("input_validation", input_validation_node)
    if state["validation"]["valid"]:
        for name, step in PIPELINE:
            yield run(name, step)
    else:
        yield run("invalid_input", _invalid_input_node)
    yield run("persistence", _make_persistence_node(persist_fn))
    yield run("final_response", _final_response_node)


def _initial_state(
    startup_name: str,
    startup_description: str,
    funding_answers: dict[str, int | None],
    company_metrics: dict[str, Any] | None,
    revenue_assumptions: dict[str, Any] | None,
    market_evidence: dict[str, Any] | None,
    customer_rfm: dict[str, float] | None,
) -> OrchestratorState:
    return {
        "startup_name": startup_name,
        "startup_description": startup_description,
        "funding_answers": funding_answers,
        "company_metrics": company_metrics or {},
        "revenue_assumptions": revenue_assumptions or {},
        "market_evidence": market_evidence or {},
        "customer_rfm": customer_rfm,
        "status": "RUNNING",
        "error": None,
        "trace": [],
    }


def run_pipeline(
    startup_name: str,
    startup_description: str,
    funding_answers: dict[str, int | None],
    persist_fn: PersistFn | None = None,
    company_metrics: dict[str, Any] | None = None,
    revenue_assumptions: dict[str, Any] | None = None,
    market_evidence: dict[str, Any] | None = None,
    customer_rfm: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Run every step to completion and return the final state. The live API uses
    `stream_pipeline` (same steps) so progress can be shown as each one finishes."""
    state: dict[str, Any] = {}
    initial_state = _initial_state(
        startup_name,
        startup_description,
        funding_answers,
        company_metrics,
        revenue_assumptions,
        market_evidence,
        customer_rfm,
    )
    state.update(initial_state)
    for _name, delta in _walk(initial_state, persist_fn):
        _merge(state, delta)
    return state


def stream_pipeline(
    startup_name: str,
    startup_description: str,
    funding_answers: dict[str, int | None],
    company_metrics: dict[str, Any] | None = None,
    revenue_assumptions: dict[str, Any] | None = None,
    market_evidence: dict[str, Any] | None = None,
    customer_rfm: dict[str, float] | None = None,
) -> Iterator[tuple[str, dict]]:
    """Yield (step name, what it changed) as each step completes."""
    yield from _walk(
        _initial_state(
            startup_name,
            startup_description,
            funding_answers,
            company_metrics,
            revenue_assumptions,
            market_evidence,
            customer_rfm,
        ),
        persist_fn=None,
    )
