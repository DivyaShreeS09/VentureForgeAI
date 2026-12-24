"""Venture positioning for venture assessment."""

from __future__ import annotations

from app.ai.schemas import GeneratedPositioningRecommendation
from app.ml.positioning_taxonomy import AMBIGUITY_MARGIN, taxonomy_is_ambiguous

PROVIDER_AGREEMENT_CONFIDENCE_FLOOR = 0.6


def _find_candidate(candidates: list[dict], domain: str) -> dict | None:
    return next((c for c in candidates if c["domain"] == domain), None)


def build_model_category(industry_prediction: dict | None) -> dict | None:
    """Relabel the untouched industry-classifier output as `model_category` — see Output 1 in the
    architecture plan. No value here is changed; only the field names are normalized so the
    frontend/API can present it distinctly from `venture_positioning`.
    """
    if industry_prediction is None:
        return None
    return {
        "label": industry_prediction.get("predicted_industry"),
        "confidence": industry_prediction.get("confidence"),
        "top_3": [
            {
                "industry": industry_prediction.get("predicted_industry"),
                "confidence": industry_prediction.get("confidence"),
            }
        ]
        + [
            {"industry": alt.get("industry"), "confidence": alt.get("confidence")}
            for alt in (industry_prediction.get("alternatives") or [])[:2]
        ],
        "local_explanation": industry_prediction.get("explanation"),
        "is_uncertain": industry_prediction.get("is_uncertain", False),
    }


def resolve_venture_positioning(
    taxonomy_result: dict,
    model_category: dict | None,
    provider_recommendation: GeneratedPositioningRecommendation | None = None,
    user_override: str | None = None,
) -> dict:
    """Decide the final `venture_positioning` and record why. Returns:"""
    candidates = taxonomy_result.get("candidates", [])
    sectors = [s["sector"] for s in taxonomy_result.get("deployment_sectors", [])]

    if user_override is not None:
        secondary = [c["domain"] for c in candidates if c["domain"] != user_override][
            :2
        ]
        return {
            "venture_positioning": {
                "primary_domain": user_override,
                "secondary_domains": secondary,
                "deployment_sectors": sectors,
                "confidence": 1.0,
                "is_low_confidence": False,
                "resolution_source": "user_override",
            },
            "correction_rationale": "Founder-provided correction overrides the deterministic/advisory resolution.",
        }

    if not candidates:
        # No taxonomy candidate qualified. A high-confidence model recommendation, which
        # reads the whole description and is already validated against the taxonomy, is
        # preferred to a weak classifier label. Otherwise the classifier label stands,
        # flagged as low confidence.
        if (
            provider_recommendation is not None
            and provider_recommendation.confidence
            >= PROVIDER_AGREEMENT_CONFIDENCE_FLOOR
        ):
            return {
                "venture_positioning": {
                    "primary_domain": provider_recommendation.recommended_primary_domain,
                    "secondary_domains": provider_recommendation.recommended_secondary_domains[
                        :2
                    ],
                    "deployment_sectors": sectors,
                    "confidence": provider_recommendation.confidence,
                    "is_low_confidence": True,
                    "resolution_source": "gemini_recovery_no_taxonomy_match",
                },
                "correction_rationale": (
                    "No taxonomy candidate met the eligibility bar, and the raw classifier "
                    f"prediction ('{(model_category or {}).get('label', 'unknown')}' at "
                    f"{(model_category or {}).get('confidence') or 0.0:.2f} confidence) was too "
                    "weak to trust on its own. Generated's structured recommendation, reasoning over "
                    f"the full description, named a taxonomy domain with confidence "
                    f"{provider_recommendation.confidence:.2f} (>= {PROVIDER_AGREEMENT_CONFIDENCE_FLOOR}) "
                    "and was used instead of the classifier's guess — still flagged low-confidence "
                    "since no local taxonomy evidence corroborates it either way."
                ),
            }

        # No usable local model recovery either — fall back to the raw model category rather than guess
        # a founder-facing identity, flagged low-confidence.
        fallback_label = (model_category or {}).get("label") or "General Consumer App"
        return {
            "venture_positioning": {
                "primary_domain": fallback_label,
                "secondary_domains": [],
                "deployment_sectors": sectors,
                "confidence": (model_category or {}).get("confidence", 0.0),
                "is_low_confidence": True,
                "resolution_source": "model_category_fallback",
            },
            "correction_rationale": (
                "No taxonomy candidate met the eligibility bar (at least 2 distinct matched "
                "concepts, or 1 high-specificity match); falling back to the raw model category "
                "rather than guessing a founder-facing identity, flagged low-confidence."
            ),
        }

    top = candidates[0]
    is_ambiguous = taxonomy_is_ambiguous(candidates)

    # Rule 3: a clearly dominant candidate is used unchanged. local model is never consulted here —
    # dominance alone settles it, and app.analysis.nodes.venture_positioning_node doesn't even
    # invoke local model over the network in this case.
    if not is_ambiguous:
        return {
            "venture_positioning": {
                "primary_domain": top["domain"],
                "secondary_domains": [c["domain"] for c in candidates[1:3]],
                "deployment_sectors": sectors,
                "confidence": top["weighted_score"],
                "is_low_confidence": False,
                "resolution_source": "taxonomy_dominant",
            },
            "correction_rationale": None,
        }

    # Rule 4: taxonomy is ambiguous. local model's recommendation may only change the outcome if it
    # names an already-eligible candidate (rule 5), that candidate is itself within the ambiguity
    # margin of rank 1, and local model's own confidence clears the floor — all three checked against
    # typed, already-validated data; `rationale` is never inspected (rule 6).
    primary_domain = top["domain"]
    resolution_source = "taxonomy_ambiguous_fallback"
    correction_rationale: str | None = None

    if provider_recommendation is not None:
        provider_domain = provider_recommendation.recommended_primary_domain
        provider_candidate = _find_candidate(candidates, provider_domain)
        within_margin = provider_candidate is not None and (
            top["weighted_score"] - provider_candidate["weighted_score"]
            <= AMBIGUITY_MARGIN
        )
        high_confidence = (
            provider_recommendation.confidence >= PROVIDER_AGREEMENT_CONFIDENCE_FLOOR
        )

        if provider_candidate is not None and within_margin and high_confidence:
            if provider_domain != top["domain"]:
                primary_domain = provider_domain
                resolution_source = "gemini_agreement_within_ambiguity_margin"
                correction_rationale = (
                    f"Taxonomy signal was ambiguous (top candidate '{top['domain']}' scored "
                    f"{top['weighted_score']:.3f} vs. a near-tied '{provider_domain}' at "
                    f"{provider_candidate['weighted_score']:.3f}, within the {AMBIGUITY_MARGIN} "
                    f"ambiguity margin). local model's structured recommendation named an already-"
                    f"eligible candidate with confidence {provider_recommendation.confidence:.2f} "
                    f"(>= {PROVIDER_AGREEMENT_CONFIDENCE_FLOOR}) — the Judge Agent's deterministic "
                    "rule set selected it. Generated did not decide this directly; it only satisfied "
                    "a pre-defined, deterministic eligibility rule the Judge Agent applies to any "
                    "input meeting these same conditions."
                )
            else:
                resolution_source = "taxonomy_gemini_confirmed"
                correction_rationale = (
                    "Generated's structured recommendation agreed with the top-scoring taxonomy "
                    "candidate, strengthening an otherwise ambiguous decision."
                )
        # Any failed condition (ineligible domain, outside the ambiguity margin, or low
        # confidence) means local model's recommendation is disregarded entirely — fall through to the
        # plain ambiguous-taxonomy fallback below, exactly as if local model had not been invoked.

    if correction_rationale is None:
        correction_rationale = (
            "Taxonomy signal was ambiguous or below the confidence threshold; the top-scoring "
            "candidate was kept but flagged low-confidence rather than treated as certain."
        )

    chosen_candidate = _find_candidate(candidates, primary_domain) or top
    return {
        "venture_positioning": {
            "primary_domain": primary_domain,
            "secondary_domains": [
                c["domain"] for c in candidates if c["domain"] != primary_domain
            ][:2],
            "deployment_sectors": sectors,
            "confidence": chosen_candidate["weighted_score"],
            "is_low_confidence": True,
            "resolution_source": resolution_source,
        },
        "correction_rationale": correction_rationale,
    }
