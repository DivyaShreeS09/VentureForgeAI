"""Typed orchestrator state shared by every step in backend/app/analysis/orchestrator.py."""

from __future__ import annotations

from typing import Any, TypedDict


class TraceStep(TypedDict):
    node: str
    status: str  # "ok" | "error" | "skipped"
    detail: str | None


class OrchestratorState(TypedDict, total=False):
    # Inputs
    startup_name: str
    startup_description: str
    funding_answers: dict[str, int | None]
    company_metrics: dict[str, Any]
    revenue_assumptions: dict[str, Any]
    market_evidence: dict[str, Any]
    customer_rfm: dict[str, float] | None

    # Node outputs
    validation: dict[str, Any]
    industry_prediction: dict[str, Any] | None
    funding_assessment: dict[str, Any] | None
    model_category: dict[str, Any] | None
    taxonomy_candidates: list[dict[str, Any]]
    gemini_structured_recommendation: dict[str, Any] | None
    gemini_rationale: str | None
    venture_positioning: dict[str, Any] | None
    positioning_correction_rationale: str | None
    business_archetype: dict[str, Any] | None
    venture_profile: dict[str, Any] | None
    success_prediction: dict[str, Any] | None
    revenue_estimate: dict[str, Any] | None
    market_intelligence: dict[str, Any] | None
    competitor_analysis: dict[str, Any] | None
    customer_personas: dict[str, Any] | None
    business_model: dict[str, Any] | None
    evidence_check: dict[str, Any]
    judge_summary: dict[str, Any] | None
    # Full Mentor Orchestration phase — see app.analysis.mentor_synthesis/mentor_reviewer. Always
    # populated (deterministic fallback) whenever judge_summary succeeded; None only if the judge
    # node itself failed upstream.
    mentor_interpretation: dict[str, Any] | None
    idea_expansion: dict[str, Any] | None
    strategic_opportunity: dict[str, Any] | None
    # AI Call-Site Consolidation — see app.analysis.ai_orchestration.fetch_unified_intelligence_safely.
    # Populated once by mentor_synthesis_node (a single combined provider call) and read by
    # idea_expansion_node/strategic_opportunity_node instead of each making their own independent
    # provider call. None whenever the unified call wasn't attempted or failed — in that case those
    # two nodes fall back to their original, individual provider calls, unchanged from before this
    # consolidation.
    _prefetched_idea_expansion_ai: Any | None
    _prefetched_strategic_opportunity_ai: Any | None
    # Founder Value & Output Quality Product Architecture Correction — see
    # app.analysis.business_plan.build_business_plan. Always populated (deterministic) whenever
    # mentor_interpretation succeeded; None only if the mentor synthesis node itself was skipped.
    business_plan: dict[str, Any] | None
    founder_dashboard: dict[str, Any] | None

    customer_segment: dict[str, Any] | None
    ranked_actions: list[dict[str, Any]]
    innovation_opportunities: list[dict[str, Any]]
    risk_assessment: list[dict[str, Any]]
    growth_strategy: list[dict[str, Any]]
    pitch_deck: list[dict[str, Any]]

    # Run bookkeeping. The runner appends each step's trace entries rather than replacing them.
    trace: list[TraceStep]
    status: str  # "RUNNING" | "COMPLETED" | "FAILED"
    error: str | None
