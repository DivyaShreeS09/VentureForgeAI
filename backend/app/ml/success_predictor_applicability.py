"""Success predictor applicability."""

from __future__ import annotations

from typing import Literal

APPLICABILITY_VERSION = "v1"

ApplicabilityLevel = Literal["high", "moderate", "limited"]


def assess_prediction_applicability(
    success_prediction: dict | None,
    business_archetype: dict | None,
    founder_stage_normalized: str | None,
) -> dict:
    """Returns `{applicability_level, confidence, reasons, missing_or_imputed_features, domain_mismatch, recommended_interpretation, applicability_version}`."""
    if success_prediction is None:
        return {
            "applicability_level": "limited",
            "confidence": 0.9,
            "reasons": ["No success-prediction output is available for this analysis."],
            "missing_or_imputed_features": [],
            "domain_mismatch": False,
            "recommended_interpretation": "This signal isn't available for this analysis.",
            "applicability_version": APPLICABILITY_VERSION,
        }

    reasons: list[str] = []
    concern_score = 0

    missing = list(success_prediction.get("missing_features", []))
    is_model_uncertain = bool(success_prediction.get("is_uncertain"))
    if is_model_uncertain:
        model_reasons = (
            "; ".join(success_prediction.get("uncertainty_reasons", []))
            or "low margin from chance"
        )
        reasons.append(
            f"The model's own confidence check already flagged this prediction as uncertain ({model_reasons})."
        )
        concern_score += 2
    if len(missing) >= 2:
        reasons.append(
            f"{len(missing)} of the model's input features ({', '.join(missing)}) weren't supplied "
            "and were imputed from training-set averages rather than this venture's real data."
        )
        concern_score += 1

    physical_operations = bool((business_archetype or {}).get("physical_operations"))
    archetype_label = (business_archetype or {}).get("label")
    domain_mismatch = physical_operations
    if domain_mismatch:
        reasons.append(
            f"This model is trained on Crunchbase-tracked, historically venture-funded companies. "
            f"{archetype_label or 'This venture'} is a physical, location-based business — a "
            "structurally different population from most of the model's training data."
        )
        concern_score += 2

    has_funding_history = (
        "total_funding_usd" not in missing or "funding_rounds" not in missing
    )
    if not has_funding_history:
        reasons.append(
            "No funding history was supplied — funding raised is the model's single strongest "
            "signal, and it's entirely imputed (not real) for this analysis."
        )
        concern_score += 1

    if founder_stage_normalized in ("idea", "validating"):
        reasons.append(
            "This venture is at the idea/validating stage — earlier than the point most companies "
            "in the training data were first tracked."
        )
        concern_score += 1

    level: ApplicabilityLevel
    if concern_score >= 4:
        level = "limited"
        interpretation = (
            "Treat this as a general historical-pattern reference only — it's not a meaningful "
            "signal for this specific venture at its current stage."
        )
    elif concern_score >= 2:
        level = "moderate"
        interpretation = (
            "This pattern comparison carries some signal, but real gaps remain — read it alongside "
            "the funding-readiness and founder-guidance sections rather than on its own."
        )
    else:
        level = "high"
        interpretation = (
            "This venture's profile is reasonably similar to the model's training population, so "
            "this comparison carries more weight than usual — it's still not a guarantee."
        )

    if not reasons:
        reasons.append(
            "Inputs are reasonably complete and this venture's profile resembles the training population."
        )

    return {
        "applicability_level": level,
        "confidence": 0.9,
        "reasons": reasons,
        "missing_or_imputed_features": missing,
        "domain_mismatch": domain_mismatch,
        "recommended_interpretation": interpretation,
        "applicability_version": APPLICABILITY_VERSION,
    }
