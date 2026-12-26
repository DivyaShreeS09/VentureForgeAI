"""Pydantic contracts for the optional LLM narrative layer."""

from __future__ import annotations

import re
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.ml.positioning_taxonomy import POSITIONING_TAXONOMY

MAX_SUMMARY_LENGTH = 600
MAX_LIST_ITEMS = 6
MAX_ITEM_LENGTH = 220

_ALLOWED_POSITIONING_DOMAINS = frozenset(POSITIONING_TAXONOMY.keys())
MAX_RATIONALE_LENGTH = 600


class NarrativeContext(BaseModel):
    """Read-only facts passed to an LLM provider. No user free-text field here is ever treated as
    an instruction — see backend/app/ai/guardrails.py for how it is delimited in the prompt."""

    startup_name: str
    startup_description: str
    predicted_industry: str
    industry_confidence: float
    industry_is_uncertain: bool
    funding_score: float
    funding_level: str
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    business_archetype_label: str | None = None
    business_track: str | None = None
    country: str = "India"
    currency: str = "INR"
    state_region: str | None = None
    city: str | None = None
    location_context: str | None = None
    budget: str | None = None
    stage: str | None = None
    customer_context: str | None = None
    top_risk: str | None = None


def _bounded_list(items: list[str]) -> list[str]:
    return [
        item.strip()[:MAX_ITEM_LENGTH]
        for item in items[:MAX_LIST_ITEMS]
        if item and item.strip()
    ]


class NarrativeEnhancement(BaseModel):
    """The only thing an LLM provider is allowed to produce: supplementary narrative text. It has
    no field for industry, confidence, or funding score — there is nothing for a provider to
    override even if it tried, because those fields do not exist in this schema."""

    executive_summary: str = Field(max_length=MAX_SUMMARY_LENGTH)
    strategic_observations: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)

    @field_validator(
        "strategic_observations", "strengths", "weaknesses", "recommendations"
    )
    @classmethod
    def _bound_lists(cls, value: list[str]) -> list[str]:
        return _bounded_list(value)

    @field_validator("executive_summary")
    @classmethod
    def _strip_summary(cls, value: str) -> str:
        return value.strip()


class PositioningReviewContext(BaseModel):
    """Positioningreviewcontext."""

    startup_description: str
    model_category_label: str
    model_category_confidence: float
    model_category_is_uncertain: bool
    taxonomy_candidate_domains: list[str] = Field(default_factory=list)
    country: str = "India"
    location_context: str | None = None


class GeneratedPositioningRecommendation(BaseModel):
    """Generatedpositioningrecommendation."""

    recommended_primary_domain: str
    recommended_secondary_domains: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(default="", max_length=MAX_RATIONALE_LENGTH)

    @field_validator("recommended_primary_domain")
    @classmethod
    def _primary_must_be_in_controlled_taxonomy(cls, value: str) -> str:
        if value not in _ALLOWED_POSITIONING_DOMAINS:
            raise ValueError(
                f"recommended_primary_domain {value!r} is not part of the controlled positioning taxonomy"
            )
        return value

    @field_validator("recommended_secondary_domains")
    @classmethod
    def _secondary_must_be_in_controlled_taxonomy(cls, value: list[str]) -> list[str]:
        invalid = [d for d in value if d not in _ALLOWED_POSITIONING_DOMAINS]
        if invalid:
            raise ValueError(
                f"recommended_secondary_domains contains domains outside the controlled taxonomy: {invalid}"
            )
        return value[:3]

    @field_validator("rationale")
    @classmethod
    def _strip_rationale(cls, value: str) -> str:
        return value.strip()


class CompetitorPossibilitiesContext(BaseModel):
    """Competitorpossibilitiescontext."""

    startup_description: str
    model_category_label: str
    venture_positioning_primary_domain: str | None = None
    business_archetype_label: str | None = None
    business_track: str | None = None
    country: str = "India"
    currency: str = "INR"
    state_region: str | None = None
    city: str | None = None
    location_context: str | None = None
    budget: str | None = None
    stage: str | None = None


MAX_COMPETITOR_POSSIBILITIES = 5
MAX_CATEGORY_LENGTH = 120
MAX_REASON_LENGTH = 240
MAX_POSSIBILITY_LENGTH = (
    MAX_CATEGORY_LENGTH  # kept for any external caller still importing this
)


def _looks_like_named_company(phrase: str) -> bool:
    """Looks like named company."""
    for word in phrase.split():
        letters_only = "".join(c for c in word if c.isalpha())
        if not letters_only:
            continue
        if letters_only.isupper():
            continue  # a short all-caps acronym (e.g. "POS", "SaaS") is not itself a brand name
        if letters_only[0].isupper():
            return True
    return False


_URL_OR_DOMAIN_PATTERN = re.compile(
    r"https?://|www\.|\b[a-z0-9-]+\.(com|io|ai|net|org|co|app|xyz|biz|dev)\b",
    re.IGNORECASE,
)
_EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.IGNORECASE)
_CORPORATE_SUFFIX_PATTERN = re.compile(
    r"\b(inc|incorporated|llc|l\.l\.c\.|ltd|plc|pvt\.?\s*ltd|corp|corporation|co\.|gmbh|s\.a\.)\b",
    re.IGNORECASE,
)


def _fails_structural_safety_checks(text: str) -> bool:
    """Reject a candidate category/reason string that contains a URL, a domain-like token, an
    email address, a corporate legal suffix, or (as defense-in-depth) something that reads like a
    proper-noun brand name. Any one of these is independent grounds for rejection — this is a
    disjunction of cheap, explainable structural checks, not a single fragile classifier."""
    return bool(
        _URL_OR_DOMAIN_PATTERN.search(text)
        or _EMAIL_PATTERN.search(text)
        or _CORPORATE_SUFFIX_PATTERN.search(text)
        or _looks_like_named_company(text)
    )


class CompetitorSolutionType(str, Enum):
    """Closed enum of solution shapes a category-level competitor possibility may take — the model
    must pick one of these rather than free-text, so this field can never itself smuggle in a
    company name."""

    SOFTWARE_PLATFORM = "software_platform"
    MARKETPLACE = "marketplace"
    MANUAL_PROCESS_TOOL = "manual_process_tool"
    SERVICE_PROVIDER = "service_provider"
    OTHER_CATEGORY = "other_category"


class GeneratedCompetitorPossibility(BaseModel):
    """One typed, category-level competitor possibility. There is deliberately no field here for a
    company/brand/product name anywhere in this schema — the model has nothing to put a specific
    business's name into even if it tried; `category` and `reason` are still checked against
    `_fails_structural_safety_checks` (see `GeneratedCompetitorPossibilities`) since free text could
    still smuggle a name or an unsupported specific-business claim into either field.
    """

    category: str = Field(max_length=MAX_CATEGORY_LENGTH)
    solution_type: CompetitorSolutionType
    reason: str = Field(max_length=MAX_REASON_LENGTH)
    source: Literal["ai_suggested_category"] = "ai_suggested_category"

    @field_validator("category", "reason")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


def _validate_one_possibility(raw: object) -> GeneratedCompetitorPossibility | None:
    """Attempt to construct and safety-check a single possibility item. Returns None (never
    raises) for anything invalid — malformed shape, empty text, or a failed structural safety
    check — so the caller can discard just this one item and keep the rest of the list."""
    if not isinstance(raw, dict):
        return None
    try:
        item = GeneratedCompetitorPossibility.model_validate(raw)
    except Exception:
        return None
    if not item.category or not item.reason:
        return None
    if _fails_structural_safety_checks(
        item.category
    ) or _fails_structural_safety_checks(item.reason):
        return None
    return item


class MentorContext(BaseModel):
    """Mentorcontext."""

    startup_name: str
    startup_description: str
    venture_positioning_text: str
    strengths: list[str] = Field(default_factory=list)
    real_weaknesses: list[str] = Field(default_factory=list)
    funding_level: str
    customer_and_market_facts: str
    business_model_facts: str
    competitor_landscape_facts: str
    revenue_scenarios_facts: str
    mvp_single_core_problem_facts: str
    mvp_minimum_workflow_facts: str
    mvp_success_metric_facts: str
    mvp_pilot_environment_facts: str
    idea_understanding_facts: dict
    business_archetype_label: str | None = None
    business_track: str | None = None
    country: str = "India"
    currency: str = "INR"
    state_region: str | None = None
    city: str | None = None
    location_context: str | None = None
    budget: str | None = None
    stage: str | None = None
    success_predictor_signal: str | None = None
    strategic_question: str | None = None
    # The founder's own stated main goal (Question 6), as a
    # plain-English label (see app.analysis.business_plan.founder_priority_label) — never sent
    # before, so a live AI response had no way to know what the founder actually asked for help
    # with and could recommend something that contradicts the deterministic plan's own priority.
    founder_priority_label: str | None = None


class MentorAdviceCategory(str, Enum):
    """Mentoradvicecategory."""

    EVIDENCE = "evidence"
    INFERENCE = "inference"
    AI_RECOMMENDATION = "ai_recommendation"
    MARKET_ASSUMPTION = "market_assumption"
    EXPERIMENT_SUGGESTION = "experiment_suggestion"


class MentorAdviceDomain(str, Enum):
    """The 13 advice domains the model may reason about — deliberately every one is *advice*
    (a suggestion, a rationale, a strategy) and none is a *decision* (positioning, funding
    readiness, ranking) — those stay exclusively deterministic/Judge-owned."""

    FEATURE_IDEA = "feature_idea"
    DIFFERENTIATION = "differentiation"
    GO_TO_MARKET = "go_to_market"
    PILOT_STRATEGY = "pilot_strategy"
    PRICING_RATIONALE = "pricing_rationale"
    MARKETING = "marketing"
    CUSTOMER_ACQUISITION = "customer_acquisition"
    FUNDRAISING_GUIDANCE = "fundraising_guidance"
    ROADMAP = "roadmap"
    EXECUTION_ADVICE = "execution_advice"
    RISK_MITIGATION = "risk_mitigation"
    ALTERNATIVE_BUSINESS_MODEL = "alternative_business_model"
    GROWTH_EXPERIMENT = "growth_experiment"


MAX_MENTOR_ADVICE_ITEMS = 10
MAX_MENTOR_ADVICE_TEXT_LENGTH = 320

# Defense-in-depth against local model asserting external research it cannot actually have performed
# (the mandate's "may not invent... citations... research results"). Not a guarantee on its own —
# paired with the number/proper-noun guards in app.analysis.mentor_reviewer, matching the same
# "disjunction of cheap, explainable structural checks" philosophy already used for competitor
# possibilities (see _fails_structural_safety_checks above).
_CITATION_CLAIM_PATTERN = re.compile(
    r"\b(according to|studies? show|research (shows|indicates|suggests)|cited|source:|data from|"
    r"survey (shows|found)|report(s)? (show|indicate))\b",
    re.IGNORECASE,
)


class GeneratedMentorAdviceItem(BaseModel):
    """One tagged, bounded piece of advice. `domain` says what kind of advice it is; `category`
    says what epistemic status it has — the two are orthogonal and both mandatory, so a rendering
    surface can never show advice without disclosing its own certainty level."""

    domain: MentorAdviceDomain
    category: MentorAdviceCategory
    text: str = Field(max_length=MAX_MENTOR_ADVICE_TEXT_LENGTH)

    @field_validator("text")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()

    @field_validator("category")
    @classmethod
    def _provider_may_never_self_certify_as_evidence(
        cls, value: "MentorAdviceCategory"
    ) -> "MentorAdviceCategory":
        if value == MentorAdviceCategory.EVIDENCE:
            raise ValueError(
                "Generated-authored mentor advice may never tag itself 'evidence' — evidence is "
                "reserved for facts already established in the deterministic baseline or the "
                "founder's own description, never a claim Generated makes about itself."
            )
        return value


class GeneratedMentorAdvice(BaseModel):
    """The *only* shape a model mentor-advice response may take: a bounded list of tagged advice
    items. There is no field here for venture_positioning, funding readiness, idea_understanding,
    or any other deterministic/Judge-owned value — the model enriches the mentor report, it never
    overwrites it (see app.analysis.mentor_reviewer.enrich_mentor_safely for the additional
    per-item safety checks — no unsupported numeric claims, no unattested proper nouns, no
    citation-style research claims — applied before any item is used)."""

    advice: list[GeneratedMentorAdviceItem] = Field(default_factory=list)

    @field_validator("advice", mode="before")
    @classmethod
    def _bound_items(cls, value: object) -> list:
        if not isinstance(value, list):
            return []
        return value[:MAX_MENTOR_ADVICE_ITEMS]


MAX_IDEA_EXPANSION_ITEMS = 4
MAX_IDEA_TITLE_LENGTH = 120
MAX_IDEA_REASON_LENGTH = 280


class GeneratedIdeaConfidenceTier(str, Enum):
    """The model's Idea Expansion items may only ever claim one of these two tiers — there is no enum
    value for "confirmed_from_evidence" here, so the model has nothing to put such a claim into even
    if it tried. That tier is reserved for items app.analysis.idea_expansion derives directly from
    this venture's own already-computed deterministic data (see app.analysis.idea_expansion_reviewer
    for how the two sources are merged)."""

    REASONABLE_HYPOTHESIS = "reasonable_hypothesis"
    SPECULATIVE_FUTURE_OPPORTUNITY = "speculative_future_opportunity"


class IdeaExpansionContext(BaseModel):
    """Ideaexpansioncontext."""

    startup_name: str
    startup_description: str
    primary_domain: str | None = None
    secondary_domains: list[str] = Field(default_factory=list)
    deployment_sectors: list[str] = Field(default_factory=list)
    funding_level: str
    present_capability_labels: list[str] = Field(default_factory=list)
    recommended_capability_labels: list[str] = Field(default_factory=list)
    mvp_single_core_problem: str = ""
    business_archetype_label: str | None = None
    business_track: str | None = None
    country: str = "India"
    currency: str = "INR"
    state_region: str | None = None
    city: str | None = None
    location_context: str | None = None
    budget: str | None = None
    stage: str | None = None
    founder_priority_label: str | None = None


class GeneratedIdeaExpansionItem(BaseModel):
    title: str = Field(max_length=MAX_IDEA_TITLE_LENGTH)
    reason: str = Field(max_length=MAX_IDEA_REASON_LENGTH)
    confidence_tier: GeneratedIdeaConfidenceTier

    @field_validator("title", "reason")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


def _bounded_idea_items(value: object) -> list:
    if not isinstance(value, list):
        return []
    return value[:MAX_IDEA_EXPANSION_ITEMS]


class GeneratedIdeaExpansion(BaseModel):
    """Generatedideaexpansion."""

    customer_segments: list[GeneratedIdeaExpansionItem] = Field(default_factory=list)
    adjacent_industries: list[GeneratedIdeaExpansionItem] = Field(default_factory=list)
    feature_ideas: list[GeneratedIdeaExpansionItem] = Field(default_factory=list)
    pricing_models: list[GeneratedIdeaExpansionItem] = Field(default_factory=list)
    pivot_opportunities: list[GeneratedIdeaExpansionItem] = Field(default_factory=list)
    partnerships: list[GeneratedIdeaExpansionItem] = Field(default_factory=list)
    go_to_market: list[GeneratedIdeaExpansionItem] = Field(default_factory=list)

    @field_validator(
        "customer_segments",
        "adjacent_industries",
        "feature_ideas",
        "pricing_models",
        "pivot_opportunities",
        "partnerships",
        "go_to_market",
        mode="before",
    )
    @classmethod
    def _bound_items(cls, value: object) -> list:
        return _bounded_idea_items(value)


class GeneratedCompetitorPossibilities(BaseModel):
    """The only shape a competitor-possibilities reviewer response may take: a bounded list of
    typed, category-level possibilities (see `GeneratedCompetitorPossibility`). Each raw item is
    validated and safety-checked independently — an invalid item (wrong shape, a named company, a
    URL/email/corporate suffix) is silently discarded rather than causing the whole response to
    fail; a partial, safe list is more useful than discarding everything over one bad entry.
    """

    possibilities: list[GeneratedCompetitorPossibility] = Field(default_factory=list)

    @field_validator("possibilities", mode="before")
    @classmethod
    def _sanitize_possibilities(
        cls, value: object
    ) -> list[GeneratedCompetitorPossibility]:
        if not isinstance(value, list):
            return []
        cleaned: list[GeneratedCompetitorPossibility] = []
        for raw in value[:MAX_COMPETITOR_POSSIBILITIES]:
            item = _validate_one_possibility(raw)
            if item is not None:
                cleaned.append(item)
        return cleaned


MAX_STRATEGIC_ITEMS = 4
MAX_STRATEGIC_TEXT_LENGTH = 320


class GeneratedStrategicConfidenceTier(str, Enum):
    """Generatedstrategicconfidencetier."""

    REASONABLE_HYPOTHESIS = "reasonable_hypothesis"
    SPECULATIVE_FUTURE_OPPORTUNITY = "speculative_future_opportunity"


class StrategicOpportunityContext(BaseModel):
    """Strategicopportunitycontext."""

    startup_name: str
    startup_description: str
    primary_domain: str | None = None
    secondary_domains: list[str] = Field(default_factory=list)
    deployment_sectors: list[str] = Field(default_factory=list)
    funding_level: str
    market_summary: str = ""
    business_model_summary: str = ""
    competitor_summary: str = ""
    present_capability_labels: list[str] = Field(default_factory=list)
    business_archetype_label: str | None = None
    business_track: str | None = None
    country: str = "India"
    currency: str = "INR"
    state_region: str | None = None
    city: str | None = None
    location_context: str | None = None
    budget: str | None = None
    stage: str | None = None
    founder_priority_label: str | None = None


class GeneratedStrategicOpportunityItem(BaseModel):
    opportunity: str = Field(max_length=MAX_STRATEGIC_TEXT_LENGTH)
    reason: str = Field(max_length=MAX_STRATEGIC_TEXT_LENGTH)
    evidence: str = Field(max_length=MAX_STRATEGIC_TEXT_LENGTH)
    confidence_tier: GeneratedStrategicConfidenceTier
    recommended_next_step: str = Field(max_length=MAX_STRATEGIC_TEXT_LENGTH)

    @field_validator("opportunity", "reason", "evidence", "recommended_next_step")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class GeneratedRiskCategory(str, Enum):
    MARKET = "market"
    TIMING = "timing"
    REGULATORY = "regulatory"
    TECHNOLOGY = "technology"
    COMPETITION = "competition"
    ADOPTION = "adoption"


class GeneratedRiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class GeneratedStrategicRisk(BaseModel):
    risk: str = Field(max_length=MAX_STRATEGIC_TEXT_LENGTH)
    category: GeneratedRiskCategory
    why: str = Field(max_length=MAX_STRATEGIC_TEXT_LENGTH)
    likelihood: GeneratedRiskLevel
    impact: GeneratedRiskLevel
    mitigation: str = Field(max_length=MAX_STRATEGIC_TEXT_LENGTH)
    confidence_tier: GeneratedStrategicConfidenceTier

    @field_validator("risk", "why", "mitigation")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


def _bounded_strategic_items(value: object) -> list:
    if not isinstance(value, list):
        return []
    return value[:MAX_STRATEGIC_ITEMS]


class GeneratedStrategicOpportunity(BaseModel):
    """Generatedstrategicopportunity."""

    adjacent_opportunities: list[GeneratedStrategicOpportunityItem] = Field(
        default_factory=list
    )
    future_expansion: list[GeneratedStrategicOpportunityItem] = Field(
        default_factory=list
    )
    strategic_risks: list[GeneratedStrategicRisk] = Field(default_factory=list)

    @field_validator(
        "adjacent_opportunities", "future_expansion", "strategic_risks", mode="before"
    )
    @classmethod
    def _bound_items(cls, value: object) -> list:
        return _bounded_strategic_items(value)


MAX_FOUNDER_REASONING_FIELD_LENGTH = MAX_MENTOR_ADVICE_TEXT_LENGTH


class VentureProfileContext(BaseModel):
    """Ventureprofilecontext."""

    startup_name: str
    startup_description: str
    business_archetype_label: str | None = None
    business_track: str | None = None
    country: str = "India"
    currency: str = "INR"
    location_context: str | None = None
    budget: str | None = None
    stage: str | None = None
    customer_context: str | None = None
    founder_priority_label: str | None = None


MAX_VENTURE_PROFILE_ABSTRACT_LENGTH = 320
MAX_VENTURE_PROFILE_TEXT_LENGTH = 320
MAX_VENTURE_PROFILE_ITEMS = 6
MAX_VENTURE_PROFILE_ITEM_LENGTH = 140

_GENERIC_PLACEHOLDER_PHRASES = (
    "core equipment",
    "marketing tools",
    "necessary supplies",
    "specific tools required",
    "relevant equipment",
    "necessary software",
    "basic equipment",
    "required tools",
    "appropriate equipment",
    "the service",
    "tools as needed",
)


def _looks_like_generic_placeholder(text: str) -> bool:
    lowered = text.strip().lower()
    return any(phrase in lowered for phrase in _GENERIC_PLACEHOLDER_PHRASES)


class GeneratedVentureProfile(BaseModel):
    """Generatedventureprofile."""

    executive_abstract: str = Field(max_length=MAX_VENTURE_PROFILE_ABSTRACT_LENGTH)
    who_its_for: str = Field(default="", max_length=200)
    problem_solved: str = Field(default="", max_length=240)
    strongest_opportunity: str = Field(
        default="", max_length=MAX_VENTURE_PROFILE_TEXT_LENGTH
    )
    biggest_uncertainty: str = Field(
        default="", max_length=MAX_VENTURE_PROFILE_TEXT_LENGTH
    )
    personalized_first_action: str = Field(
        default="", max_length=MAX_VENTURE_PROFILE_TEXT_LENGTH
    )
    reasons: list[str] = Field(default_factory=list)
    procurement_items: list[str] = Field(default_factory=list)

    @field_validator("reasons", mode="before")
    @classmethod
    def _clean_reasons(cls, value: object) -> list[str]:
        items = value if isinstance(value, list) else []
        return [x.strip()[:300] for x in items if isinstance(x, str) and x.strip()][:3]

    @field_validator(
        "executive_abstract",
        "who_its_for",
        "problem_solved",
        "strongest_opportunity",
        "biggest_uncertainty",
        "personalized_first_action",
        mode="before",
    )
    @classmethod
    def _coerce_and_strip(cls, value: object) -> str:
        if not isinstance(value, str):
            return ""
        return value.strip()

    @field_validator("executive_abstract")
    @classmethod
    def _abstract_must_not_be_generic(cls, value: str) -> str:
        if not value or _looks_like_generic_placeholder(value):
            raise ValueError(
                "executive_abstract is empty or reads as a generic placeholder"
            )
        return value

    @field_validator("procurement_items", mode="before")
    @classmethod
    def _clean_procurement_items(cls, value: object) -> list[str]:
        if not isinstance(value, list):
            return []
        cleaned = []
        for item in value:
            if not isinstance(item, str):
                continue
            text = item.strip()[:MAX_VENTURE_PROFILE_ITEM_LENGTH]
            if text and not _looks_like_generic_placeholder(text):
                cleaned.append(text)
        return cleaned[:MAX_VENTURE_PROFILE_ITEMS]


class OllamaFounderReasoning(BaseModel):
    """Ollamafounderreasoning."""

    opportunity: str = Field(default="", max_length=MAX_FOUNDER_REASONING_FIELD_LENGTH)
    main_concern: str = Field(default="", max_length=MAX_FOUNDER_REASONING_FIELD_LENGTH)
    first_experiment: str = Field(
        default="", max_length=MAX_FOUNDER_REASONING_FIELD_LENGTH
    )
    money_move: str = Field(default="", max_length=MAX_FOUNDER_REASONING_FIELD_LENGTH)
    highest_upside_move: str = Field(
        default="", max_length=MAX_FOUNDER_REASONING_FIELD_LENGTH
    )
    what_would_change_my_mind: str = Field(
        default="", max_length=MAX_FOUNDER_REASONING_FIELD_LENGTH
    )

    @field_validator(
        "opportunity",
        "main_concern",
        "first_experiment",
        "money_move",
        "highest_upside_move",
        "what_would_change_my_mind",
        mode="before",
    )
    @classmethod
    def _coerce_and_strip(cls, value: object) -> str:
        """A small model sometimes returns a non-string (null, a number, a nested object) for a
        field it couldn't fill in confidently — coerced to "" (dropped by the mapper) rather than
        failing the whole response the way a strict-type enum field would."""
        if not isinstance(value, str):
            return ""
        return value.strip()[:MAX_FOUNDER_REASONING_FIELD_LENGTH]


class GeneratedUnifiedStrategicIntelligence(BaseModel):
    """Generatedunifiedstrategicintelligence."""

    mentor_advice: GeneratedMentorAdvice = Field(default_factory=GeneratedMentorAdvice)
    idea_expansion: GeneratedIdeaExpansion = Field(
        default_factory=GeneratedIdeaExpansion
    )
    strategic_opportunity: GeneratedStrategicOpportunity = Field(
        default_factory=GeneratedStrategicOpportunity
    )

    @field_validator("mentor_advice", mode="before")
    @classmethod
    def _default_mentor_advice_on_malformed_section(cls, value: object) -> object:
        if isinstance(value, (dict, GeneratedMentorAdvice)):
            return value
        return {"advice": []}

    @field_validator("idea_expansion", mode="before")
    @classmethod
    def _default_idea_expansion_on_malformed_section(cls, value: object) -> object:
        return value if isinstance(value, (dict, GeneratedIdeaExpansion)) else {}

    @field_validator("strategic_opportunity", mode="before")
    @classmethod
    def _default_strategic_opportunity_on_malformed_section(
        cls, value: object
    ) -> object:
        return value if isinstance(value, (dict, GeneratedStrategicOpportunity)) else {}


class IdeaText(BaseModel):
    description: str


class VentureReading(BaseModel):
    """The model's answers. It describes the idea; it never supplies a figure."""

    label: str = Field(min_length=3, max_length=80)
    # Written before the answers so that they follow from it; not shown to anyone.
    sells: str = ""
    works_at: str = ""
    must_buy: str = ""
    kind: str = "other"
    premises: bool
    customers_visit: bool
    place_matters: bool
    physical_goods: Literal["makes", "resells", "none"] = "none"
    software: bool
    pays: Literal["monthly", "per_sale", "per_project", "unclear"] = "unclear"
    reach: str = Field(default="", max_length=240)
    suppliers: str = Field(default="", max_length=240)

    @field_validator("pays", mode="before")
    @classmethod
    def _one_way_of_paying(cls, value: object) -> object:
        ways = ("monthly", "per_sale", "per_project")
        return value if value in ways else "unclear"

    @property
    def buys_goods(self) -> bool:
        """Worked out rather than asked: a place to fit out and goods to make or stock always
        mean buying, and an app made at a desk does not."""
        if self.premises or self.physical_goods != "none":
            return True
        return (
            not self.software and "nothing" not in (self.must_buy or "nothing").lower()
        )
