"""Venture frame for venture assessment."""

from __future__ import annotations

import copy
from typing import TypedDict

from app.analysis.evidence_ledger import SOURCE_TYPE_BASE_CONFIDENCE
from app.analysis.regulatory_context import classify_regulatory_context

VENTURE_FRAME_VERSION = "v1"

_CONFIRMED = SOURCE_TYPE_BASE_CONFIDENCE["user_confirmed"]

REGULATORY_RULE_CONFIDENCE = 0.6


class FrameField(TypedDict):
    value: object
    confidence: float
    evidence_ids: list[str]
    supporting_text: str | None
    origin: str


class HypothesisField(TypedDict):
    primary: FrameField
    secondary: FrameField | None
    is_ambiguous: bool
    reason: str | None


def is_known(field: FrameField) -> bool:
    """True if a `FrameField` carries a real value rather than an honest Unknown."""
    return field["value"] is not None


def _unknown(origin: str) -> FrameField:
    return {
        "value": None,
        "confidence": 0.0,
        "evidence_ids": [],
        "supporting_text": None,
        "origin": origin,
    }


def _field(
    value: object,
    confidence: float,
    evidence_ids: list[str],
    supporting_text: str | None,
    origin: str,
) -> FrameField:
    if value in (None, "", "unknown", []):
        return _unknown(origin)
    return {
        "value": value,
        "confidence": round(float(confidence), 4),
        "evidence_ids": list(evidence_ids),
        "supporting_text": supporting_text,
        "origin": origin,
    }


def _industry_hypothesis(industry_prediction: dict | None) -> HypothesisField:
    if not industry_prediction:
        return {
            "primary": _unknown("industry_classifier"),
            "secondary": None,
            "is_ambiguous": False,
            "reason": "No industry prediction was produced for this run.",
        }

    reported_confidence = industry_prediction.get("confidence", 0.0)
    primary = _field(
        industry_prediction.get("predicted_industry"),
        reported_confidence,
        ["model:industry_prediction"],
        f"Industry classifier prediction (model-reported confidence {reported_confidence:.2f}).",
        "industry_classifier",
    )
    alternatives = industry_prediction.get("alternatives") or []
    secondary = None
    if alternatives:
        top_alt = alternatives[0]
        secondary = _field(
            top_alt.get("industry"),
            top_alt.get("confidence", 0.0),
            ["model:industry_prediction"],
            "Next-ranked industry-classifier alternative.",
            "industry_classifier",
        )
    is_ambiguous = bool(industry_prediction.get("is_uncertain"))
    reason = (
        "The industry classifier flagged this prediction as uncertain — held open as a hypothesis "
        "alongside the next-ranked alternative, not collapsed to a single certain answer."
        if is_ambiguous
        else None
    )
    return {
        "primary": primary,
        "secondary": secondary,
        "is_ambiguous": is_ambiguous,
        "reason": reason,
    }


def _positioning_hypothesis(venture_positioning: dict | None) -> HypothesisField:
    if not venture_positioning:
        return {
            "primary": _unknown("venture_positioning"),
            "secondary": None,
            "is_ambiguous": False,
            "reason": "Venture positioning was not resolved for this run.",
        }

    resolution_source = venture_positioning.get("resolution_source", "unknown")
    primary = _field(
        venture_positioning.get("primary_domain"),
        venture_positioning.get("confidence", 0.0),
        ["model:venture_positioning"],
        f"Resolved via '{resolution_source}' against the controlled taxonomy.",
        "venture_positioning",
    )
    secondary_domains = venture_positioning.get("secondary_domains") or []
    secondary = None
    if secondary_domains:
        secondary = _field(
            secondary_domains[0],
            venture_positioning.get("confidence", 0.0),
            ["model:venture_positioning"],
            "Next-ranked taxonomy candidate.",
            "venture_positioning",
        )
    is_ambiguous = bool(venture_positioning.get("is_low_confidence"))
    reason = (
        "Venture positioning was flagged low-confidence — held open as a hypothesis alongside the "
        "next-ranked taxonomy candidate, not collapsed to a single certain answer."
        if is_ambiguous
        else None
    )
    return {
        "primary": primary,
        "secondary": secondary,
        "is_ambiguous": is_ambiguous,
        "reason": reason,
    }


_MARKET_EVIDENCE_LABELS: dict[str, str] = {
    "customer_type": "buyer/user",
    "target_market": "target market",
    "startup_stage": "venture stage",
    "geography": "geography",
}


def _market_evidence_field(market_evidence: dict | None, field: str) -> FrameField:
    value = (market_evidence or {}).get(field)
    label = _MARKET_EVIDENCE_LABELS[field]
    origin = f"market_evidence.{field}"
    if not value:
        return _unknown(origin)
    return _field(
        value,
        _CONFIRMED,
        [f"market_evidence:{field}"],
        f"Founder-stated {label}.",
        origin,
    )


def _rubric_dimension_field(
    funding_assessment: dict | None, dimension: str
) -> FrameField:
    """Both `confirmed_positive` and `confirmed_negative` are direct founder confirmations (the
    same `user_confirmed` classification `app.analysis.evidence_ledger` already uses for this rubric
    state) — only `not_sure_yet`/`not_applicable`/a missing entry are represented as Unknown here.
    """
    origin = f"funding_readiness.{dimension}"
    breakdown = {
        b["dimension"]: b for b in (funding_assessment or {}).get("breakdown", [])
    }
    entry = breakdown.get(dimension)
    if not entry or entry.get("state") not in (
        "confirmed_positive",
        "confirmed_negative",
    ):
        return _unknown(origin)
    return _field(
        entry["scale_description"],
        _CONFIRMED,
        [f"rubric:{dimension}"],
        f"{entry['label']} rubric answer.",
        origin,
    )


def _core_venture_summary_field(business_model: dict | None) -> FrameField:
    origin = "business_model_agent.value_proposition"
    value = (business_model or {}).get("value_proposition")
    if not value or value == "unknown":
        return _unknown(origin)
    return _field(
        value,
        _CONFIRMED,
        [],
        "Extractive first sentence of the founder's own description — quoted, not invented.",
        origin,
    )


def _competition_field(competitor_analysis: dict | None) -> FrameField:
    origin = "competitor_agent.verified_competitors"
    verified = (competitor_analysis or {}).get("verified_competitors") or []
    if not verified:
        return _unknown(origin)
    return _field(
        verified,
        _CONFIRMED,
        ["market_evidence:known_competitors"],
        "Competitors the founder named directly — never a verified company database.",
        origin,
    )


def _deployment_context_field(venture_positioning: dict | None) -> FrameField:
    origin = "venture_positioning.deployment_sectors"
    sectors = (venture_positioning or {}).get("deployment_sectors") or []
    if not sectors:
        return _unknown(origin)
    return _field(
        sectors,
        (venture_positioning or {}).get("confidence", 0.0),
        ["model:venture_positioning"],
        "Deployment sectors resolved by venture positioning.",
        origin,
    )


def _regulatory_context_field(
    startup_description: str, venture_positioning: dict | None
) -> FrameField:
    """Reuses `app.analysis.regulatory_context.classify_regulatory_context` directly — the same
    function `mentor_synthesis.py`/`strategic_opportunity.py` already call — rather than
    reimplementing its keyword/negation logic a second time. See module docstring's audit note."""
    origin = "regulatory_context"
    primary_domain = (venture_positioning or {}).get("primary_domain")
    deployment_sectors = (venture_positioning or {}).get("deployment_sectors")
    result = classify_regulatory_context(
        startup_description or "", primary_domain, deployment_sectors
    )
    if result is None:
        return _unknown(origin)
    return _field(
        result["headline"], REGULATORY_RULE_CONFIDENCE, [], result["note"], origin
    )


def _open_questions(funding_assessment: dict | None) -> list[str]:
    breakdown = {
        b["dimension"]: b for b in (funding_assessment or {}).get("breakdown", [])
    }
    return [
        breakdown[dim]["label"]
        for dim in (funding_assessment or {}).get("missing_evidence", [])
        if dim in breakdown
    ]


def build_venture_frame(
    startup_name: str = "",
    startup_description: str = "",
    funding_assessment: dict | None = None,
    industry_prediction: dict | None = None,
    venture_positioning: dict | None = None,
    market_evidence: dict | None = None,
    business_model: dict | None = None,
    competitor_analysis: dict | None = None,
) -> dict:
    """Assemble the Venture Frame for one analysis run. Purely additive and read-only: nothing
    produced upstream is changed by calling this, and this function has no side effects.
    Deterministic and idempotent — identical inputs always produce an equal output.
    """
    regulatory_field = _regulatory_context_field(
        startup_description, venture_positioning
    )

    frame = {
        "venture_frame_version": VENTURE_FRAME_VERSION,
        "startup_name": startup_name or None,
        "core_venture_summary": _core_venture_summary_field(business_model),
        "industry": _industry_hypothesis(industry_prediction),
        "positioning": _positioning_hypothesis(venture_positioning),
        "customer": _market_evidence_field(market_evidence, "customer_type"),
        "target_market": _market_evidence_field(market_evidence, "target_market"),
        "venture_stage": _market_evidence_field(market_evidence, "startup_stage"),
        "geography": _market_evidence_field(market_evidence, "geography"),
        "deployment_context": _deployment_context_field(venture_positioning),
        "revenue_model": _rubric_dimension_field(
            funding_assessment, "revenue_model_clarity"
        ),
        "competition": _competition_field(competitor_analysis),
        "differentiation": _rubric_dimension_field(
            funding_assessment, "competitive_differentiation"
        ),
        "regulatory_context": regulatory_field,
        "open_questions": _open_questions(funding_assessment),
        "known_constraints": [regulatory_field] if is_known(regulatory_field) else [],
    }
    # Deep-copied so the returned frame never aliases a mutable object from its inputs (or from any
    # nested list/dict built above) — mutating the frame afterward can never corrupt upstream state,
    # and vice versa. See module docstring's immutability note.
    return copy.deepcopy(frame)
