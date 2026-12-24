import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.analysis import discovery as rules
from app.ml.funding_readiness import EvidenceState, normalize_evidence_answer
from app.schemas.discovery import Discovery


class DimensionEvidence(BaseModel):
    """Dimensionevidence."""

    model_config = ConfigDict(use_enum_values=True)

    state: EvidenceState = EvidenceState.NOT_SURE_YET
    severity: int | None = Field(default=None, ge=1, le=2)

    @model_validator(mode="after")
    def _severity_must_match_state(self) -> "DimensionEvidence":
        state = (
            self.state.value if isinstance(self.state, EvidenceState) else self.state
        )
        if state == EvidenceState.CONFIRMED_POSITIVE.value:
            if self.severity not in (1, 2):
                raise ValueError(
                    "severity must be 1 or 2 when state is 'confirmed_positive'"
                )
        elif self.severity is not None:
            raise ValueError(f"severity must not be set when state is '{state}'")
        return self


_DIMENSION_FIELDS = (
    "problem_clarity",
    "customer_pain_evidence",
    "market_size_evidence",
    "product_maturity",
    "traction",
    "revenue_model_clarity",
    "team_completeness",
    "competitive_differentiation",
)


class FundingAnswers(BaseModel):
    """Structured funding-readiness inputs, one `DimensionEvidence` per dimension (see
    app.ml.funding_readiness.DIMENSIONS). Also accepts a legacy 0/1/2/null integer per field, for
    backward compatibility with startups submitted before the four-state evidence model existed —
    see app.ml.funding_readiness.normalize_evidence_answer for the exact legacy mapping.
    """

    problem_clarity: DimensionEvidence = Field(default_factory=DimensionEvidence)
    customer_pain_evidence: DimensionEvidence = Field(default_factory=DimensionEvidence)
    market_size_evidence: DimensionEvidence = Field(default_factory=DimensionEvidence)
    product_maturity: DimensionEvidence = Field(default_factory=DimensionEvidence)
    traction: DimensionEvidence = Field(default_factory=DimensionEvidence)
    revenue_model_clarity: DimensionEvidence = Field(default_factory=DimensionEvidence)
    team_completeness: DimensionEvidence = Field(default_factory=DimensionEvidence)
    competitive_differentiation: DimensionEvidence = Field(
        default_factory=DimensionEvidence
    )

    @field_validator(*_DIMENSION_FIELDS, mode="before")
    @classmethod
    def _accept_legacy_or_object(cls, v: object) -> object:
        """Accept legacy or object."""
        if isinstance(v, (DimensionEvidence, dict)):
            return v
        return normalize_evidence_answer(v)


class CompanyMetrics(BaseModel):
    """Companymetrics."""

    total_funding_usd: float | None = Field(default=None, ge=0)
    funding_rounds: int | None = Field(default=None, ge=0)
    founded_year: int | None = Field(default=None, ge=1900, le=2100)
    country_code: str | None = Field(default=None, max_length=10)


class RevenueAssumptions(BaseModel):
    """Optional user-supplied assumptions for the deterministic revenue scenario calculator
    (app.ml.revenue_scenario) — never a trained model input. Omitted fields mean no numeric
    projection is fabricated; see that module's docstring.
    """

    price_per_customer_usd: float | None = Field(default=None, ge=0)
    initial_customers: int | None = Field(default=None, ge=0)
    monthly_growth_rate_pct: float | None = Field(default=None, ge=-100, le=1000)
    gross_margin_pct: float | None = Field(default=None, ge=0, le=100)


class MarketEvidence(BaseModel):
    """Optional user-submitted context consumed by the market intelligence, competitor analysis,
    customer persona, and business model agents (app.analysis.*). Every field is optional; absent
    fields are reported as evidence gaps by those agents rather than inferred or invented.
    """

    target_market: str | None = Field(default=None, max_length=300)
    customer_type: str | None = Field(default=None, max_length=200)
    geography: str | None = Field(default=None, max_length=200)
    startup_stage: str | None = Field(default=None, max_length=100)
    known_competitors: list[str] = Field(default_factory=list)
    available_capital_amount: float | None = Field(default=None, ge=0)
    available_capital_currency: str | None = Field(default=None, max_length=10)
    location_status: str | None = Field(default=None, max_length=100)
    sourcing_model: str | None = Field(default=None, max_length=100)
    delivery_model: str | None = Field(default=None, max_length=100)
    # Physical_local track only. A home-based and a shop-based
    # version of the same business type have genuinely different cost structures (no rent/deposit
    # vs. real rent/deposit/interiors), so this is the one extra signal the budget engine needs to
    # tell them apart (see app.analysis.business_plan._build_budget_allocation). Optional, additive,
    # exactly like every other field here — absent means "not asked/not answered," never inferred.
    location_setup: str | None = Field(default=None, max_length=100)
    founder_declared_business_type: str | None = Field(default=None, max_length=100)
    key_constraint: str | None = Field(default=None, max_length=100)
    # Physical/location-based businesses only — the one extra input needed to turn the already-
    # collected average order value + customers-per-day into a transparent monthly revenue formula
    # (see app.analysis.business_plan) without fabricating an operating-days assumption.
    operating_days_per_week: int | None = Field(default=None, ge=1, le=7)
    # Emergency Product Intelligence Rebuild — surfaced verbatim in the Section 1 hero ("Founder
    # situation") and never used to penalize: a solo/part-time founder is a normal, valid starting
    # point for a small business, not an "incomplete team." Fixed value sets, both optional.
    team_setup: str | None = Field(default=None, max_length=30)  # "Solo" | "Small team"
    time_commitment: str | None = Field(
        default=None, max_length=30
    )  # "Part-time" | "Full-time"
    # The seven answers. Ventures saved before they existed have only the fields above.
    discovery: Discovery | None = None

    @model_validator(mode="after")
    def _filled_from_the_answers(self) -> "MarketEvidence":
        if self.discovery:
            for field, value in rules.evidence(self.discovery).items():
                setattr(self, field, value)
        return self


class CustomerRFMInput(BaseModel):
    """Customerrfminput."""

    recency_days: float = Field(ge=0)
    frequency: float = Field(ge=0)
    monetary: float = Field(ge=0)


class StartupCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    funding_answers: FundingAnswers = Field(default_factory=FundingAnswers)
    company_metrics: CompanyMetrics = Field(default_factory=CompanyMetrics)
    revenue_assumptions: RevenueAssumptions = Field(default_factory=RevenueAssumptions)
    market_evidence: MarketEvidence = Field(default_factory=MarketEvidence)
    customer_rfm: CustomerRFMInput | None = None


class StartupUpdateRequest(BaseModel):
    """What a person can change after the venture exists. Without `discovery`, the answers
    stay as they are."""

    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    discovery: Discovery | None = None


class UnderstandRequest(BaseModel):
    description: str = Field(min_length=10, max_length=5000)
    discovery: Discovery


class StartupResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    funding_answers: dict
    company_metrics: dict
    revenue_assumptions: dict
    market_evidence: dict
    customer_rfm: dict | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
