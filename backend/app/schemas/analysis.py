import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.ml.positioning_taxonomy import POSITIONING_TAXONOMY
from app.services.advanced_insight_scoring import build_advanced_insights


class AnalysisResponse(BaseModel):
    id: uuid.UUID
    startup_id: uuid.UUID
    status: str
    # Act IV (The Forging) live-progress fields — see app.models.analysis.Analysis. Both null
    # until the first real node of a run has completed.
    current_node: str | None = None
    current_stage: str | None = None
    industry_model_version: str | None
    industry_prediction: dict[str, Any] | None
    funding_rubric_version: str | None
    funding_assessment: dict[str, Any] | None
    success_model_version: str | None
    success_prediction: dict[str, Any] | None
    revenue_engine_version: str | None
    revenue_estimate: dict[str, Any] | None
    market_intelligence: dict[str, Any] | None
    competitor_analysis: dict[str, Any] | None
    customer_personas: dict[str, Any] | None
    business_model: dict[str, Any] | None
    judge_summary: dict[str, Any] | None
    workflow_trace: list[dict[str, Any]] | None
    error_message: str | None
    # Full Mentor Orchestration phase — see app.analysis.mentor_synthesis. Null only for a run whose
    # judge node itself failed, or a pre-existing analysis persisted before this phase.
    mentor_interpretation: dict[str, Any] | None = None
    idea_expansion: dict[str, Any] | None = None
    strategic_opportunity: dict[str, Any] | None = None
    business_plan: dict[str, Any] | None = None
    founder_dashboard: dict[str, Any] | None = None
    student3_outputs: dict[str, Any] | None = None
    positioning_correction_history: list[dict[str, Any]] = Field(default_factory=list)
    # Production-hardening phase: auditable history of founder-initiated revenue-assumption edits
    # — see app.services.analysis_service.apply_revenue_assumptions_update. Same null-normalizing
    # treatment as positioning_correction_history above, for the same reason (older stored rows).
    revenue_assumptions_history: list[dict[str, Any]] = Field(default_factory=list)

    # See app.services.advanced_insight_scoring. Computed at
    # response-serialization time from fields already on this row (never a new DB column, never a
    # pipeline/orchestrator change): a calibrated Funding Readiness / Historical Pattern Signal /
    # Industry Signal, each combining the relevant model/rubric output with venture-specific
    # business factors, for the collapsed "Advanced Insights" section only. `None` only when the
    # run hasn't progressed far enough to have any of the four source fields yet.
    advanced_insights: dict[str, Any] | None = None

    @field_validator(
        "positioning_correction_history", "revenue_assumptions_history", mode="before"
    )
    @classmethod
    def _default_history_when_null(cls, value: list | None) -> list:
        # Older stored rows (and the column's own nullable=True) may hold a real
        # NULL, not an empty list — normalize to [] rather than fail validation.
        return value if value is not None else []

    @model_validator(mode="after")
    def _compute_advanced_insights(self) -> "AnalysisResponse":
        self.advanced_insights = build_advanced_insights(
            self.industry_prediction,
            self.success_prediction,
            self.funding_assessment,
            self.business_plan,
        )
        return self

    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class IndustryCorrectionRequest(BaseModel):
    """Founder-submitted correction to `venture_positioning` only — see
    app.analysis.venture_positioning.resolve_venture_positioning's `user_override` rule (always
    wins). `model_category` (the raw trained-classifier output) is never user-editable and is
    never touched by this request.
    """

    primary_domain: str
    secondary_domains: list[str] = Field(default_factory=list)

    @field_validator("primary_domain")
    @classmethod
    def _primary_must_be_in_active_taxonomy(cls, value: str) -> str:
        if value not in POSITIONING_TAXONOMY:
            raise ValueError(
                f"primary_domain {value!r} is not part of the active controlled positioning taxonomy"
            )
        return value

    @field_validator("secondary_domains")
    @classmethod
    def _secondary_must_be_in_active_taxonomy(cls, value: list[str]) -> list[str]:
        invalid = [d for d in value if d not in POSITIONING_TAXONOMY]
        if invalid:
            raise ValueError(
                f"secondary_domains contains domains outside the active controlled taxonomy: {invalid}"
            )
        return value


class RevenueAssumptionsPatchRequest(BaseModel):
    """Revenueassumptionspatchrequest."""

    price_per_customer_usd: float | None = Field(
        default=None, ge=0, allow_inf_nan=False
    )
    initial_customers: int | None = Field(default=None, ge=0)
    monthly_growth_rate_pct: float | None = Field(
        default=None, ge=-100, le=1000, allow_inf_nan=False
    )
    gross_margin_pct: float | None = Field(
        default=None, ge=0, le=100, allow_inf_nan=False
    )


class ModelStatusResponse(BaseModel):
    industry_classifier_loaded: bool
    industry_classifier_version: str | None
    industry_classifier_trained_at: str | None
    funding_rubric_version: str
    success_predictor_loaded: bool
    success_predictor_version: str | None
    success_predictor_trained_at: str | None
    revenue_engine_version: str
    industry_classifier_test_metrics: dict | None = None
    industry_classifier_cv_results: dict | None = None
    industry_classifier_model_card: dict | str | None = None
    success_predictor_test_metrics: dict | None = None
    success_predictor_cv_results: dict | None = None
    success_predictor_model_card: dict | str | None = None
    success_predictor_disclaimer: str | None = None
