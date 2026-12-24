"""Mentor schemas for venture assessment."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MENTOR_SCHEMA_VERSION = "v1"


class IdeaUnderstanding(BaseModel):
    summary: str
    target_user: str
    problem: str
    proposed_solution: str
    business_context: str


class FeatureGapAnalysis(BaseModel):
    present_capabilities: list[dict] = Field(default_factory=list)
    recommended_capabilities: list[dict] = Field(default_factory=list)
    premature_capabilities: list[dict] = Field(default_factory=list)
    not_relevant_capabilities: list[dict] = Field(default_factory=list)


class MvpRecommendation(BaseModel):
    target_user: str
    single_core_problem: str
    minimum_workflow: str
    included_capabilities: list[str] = Field(default_factory=list)
    excluded_for_now: list[str] = Field(default_factory=list)
    success_metric: str
    pilot_environment: str
    reasons: list[str] = Field(default_factory=list)


class ValidationAction(BaseModel):
    priority: int
    question_to_answer: str
    method: str
    target_participants: str
    success_criterion: str
    source_gap: str
    build_dependency: str


class RoadmapPeriod(BaseModel):
    period: Literal["days_1_30", "days_31_60", "days_61_90"]
    focus: str
    activities: list[str] = Field(default_factory=list)
    rationale: str


class MentorVerdict(BaseModel):
    readiness_level: str
    concise_verdict: str
    strongest_signal: str
    biggest_risk: str
    immediate_priority: str


class EvidenceAndUncertainty(BaseModel):
    model_category_caveat: str
    historical_pattern_signal_caveat: str
    low_confidence_flags: list[str] = Field(default_factory=list)
    user_supplied_vs_suggested_summary: str
    unresolved_questions: list[str] = Field(default_factory=list)


class MentorInterpretation(BaseModel):
    mentor_schema_version: str = MENTOR_SCHEMA_VERSION
    # Always "deterministic" — every field below (other than mentor_advice_items) is fully
    # produced by app.analysis.mentor_synthesis with no network dependency. local model's contribution,
    # if any, lives entirely in mentor_advice_items and never changes this value or any other field
    # (see app.analysis.mentor_reviewer).
    source: Literal["deterministic", "ollama"]
    mentor_advice_items: list[dict] = Field(default_factory=list)

    idea_understanding: IdeaUnderstanding
    # A short mentor-facing narrative referencing the Judge Agent's already-decided
    # venture_positioning (see app.analysis.venture_positioning) — never a second, competing
    # decision; this field only ever restates what the Judge already resolved.
    venture_positioning: str
    strengths: list[str] = Field(default_factory=list)
    real_weaknesses: list[str] = Field(default_factory=list)
    suggested_possibilities: list[dict] = Field(default_factory=list)
    # The single structured, coached list backing the founder-facing opportunities/validation/
    # action-list rendering — one deterministic priority order shared by every consumer (see
    # app.analysis.founder_guidance). Merges funding-readiness-dimension items (from judge_summary)
    # with capability-library-derived items (future_enhancement/improvement_opportunity).
    founder_guidance_items: list[dict] = Field(default_factory=list)
    feature_gap_analysis: FeatureGapAnalysis
    customer_and_market: str
    business_model: str
    competitor_landscape: str
    revenue_scenarios: str
    pricing_intelligence: dict
    go_to_market_intelligence: dict
    feature_intelligence: dict
    competitor_intelligence: dict
    founder_report: dict
    mvp_recommendation: MvpRecommendation
    validation_plan: list[ValidationAction] = Field(default_factory=list)
    roadmap_30_60_90: list[RoadmapPeriod] = Field(default_factory=list)
    top_next_actions: list[str] = Field(default_factory=list)
    mentor_verdict: MentorVerdict
    evidence_and_uncertainty: EvidenceAndUncertainty
    success_predictor_applicability: dict = Field(default_factory=dict)
    # Every section attributed to its source (deterministic component, trained ML model,
    # user-submitted evidence, or local model) — mirrors the pattern already established in
    # app.analysis.evaluation.synthesize's own `source_attribution`.
    source_attribution: dict[str, str] = Field(default_factory=dict)
