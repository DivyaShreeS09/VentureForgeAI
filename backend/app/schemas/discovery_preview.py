"""Discovery preview."""

from __future__ import annotations

from pydantic import BaseModel, Field


class IndustryPreviewRequest(BaseModel):
    name: str = Field(default="", max_length=200)
    description: str = Field(min_length=1, max_length=5000)


class CustomerHint(BaseModel):
    """One deployment-sector match from `positioning_taxonomy.extract_deployment_sectors` —
    e.g. {"sector": "Hotels", "matched_text": ["hotel"]}. Deterministic keyword extraction, not a
    model prediction — presented to the founder as "who this might be for," never as a confidence
    score."""

    sector: str
    matched_text: list[str]


class IndustryPreviewResponse(BaseModel):
    available: bool
    # Populated only when `available` is true — the classifier artifact may not be trained in
    # every environment (see IndustryClassifierUnavailable), and this response must say so plainly
    # rather than fabricate a prediction.
    predicted_industry: str | None = None
    confidence: float | None = None
    is_uncertain: bool | None = None
    uncertainty_reasons: list[str] = Field(default_factory=list)
    secondary_industry: str | None = None
    secondary_confidence: float | None = None
    model_version: str | None = None
    customer_hints: list[CustomerHint] = Field(default_factory=list)
    detected_keywords: list[str] = Field(default_factory=list)
    business_archetype: str | None = None
    question_track: str | None = None
    archetype_confidence: float | None = None
    archetype_label: str | None = None
    archetype_is_uncertain: bool | None = None
