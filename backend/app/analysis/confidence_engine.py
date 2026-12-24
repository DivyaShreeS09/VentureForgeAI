"""Evidence confidence calculations, separate from model probabilities and categorical provenance."""

from __future__ import annotations

from typing import Literal, TypedDict

# Categorical provenance labels, kept separate from numerical confidence.
CONFIRMED = "confirmed_from_evidence"
HYPOTHESIS = "reasonable_hypothesis"
SPECULATIVE = "speculative_future_opportunity"

CONFIDENCE_ENGINE_VERSION = "v1"


# Fixed base confidence per source type: judgement calls, not learned, because no
# outcome data exists. A direct answer ranks highest; "not sure yet" still counts for
# something; anything inferred costs confidence (see MODEL_INFERENCE_DISCOUNT).
# retrieved_comparable and model_extraction are reserved and not produced yet.
SOURCE_TYPE_BASE_CONFIDENCE: dict[str, float] = {
    "user_confirmed": 0.9,
    "user_not_sure": 0.3,
    "model_inference": 0.4,
}

# A model's own reported confidence is discounted by this factor before entering the ledger,
# because inference is structurally less trustworthy than direct confirmation regardless of how
# confident the model claims to be — see SOURCE_TYPE_BASE_CONFIDENCE's "model_inference" note.
MODEL_INFERENCE_DISCOUNT = 0.5


class ConfidenceItem(TypedDict):
    """The minimal shape `combine_confidence` needs from an evidence-bearing item — a structural
    subset of `app.analysis.evidence_ledger.EvidenceItem`, so any module (not only the Evidence
    Ledger) can combine confidences without depending on the Ledger's full item shape."""

    source_type: str
    base_confidence: float


def combine_confidence(items: list[ConfidenceItem]) -> float:
    """Combine a set of evidence items into one confidence value in [0, 1]."""
    if not items:
        return 0.0
    by_source_type: dict[str, float] = {}
    for item in items:
        source_type = item["source_type"]
        by_source_type[source_type] = max(
            by_source_type.get(source_type, 0.0), item["base_confidence"]
        )
    product_of_complements = 1.0
    for confidence in by_source_type.values():
        product_of_complements *= 1.0 - confidence
    return round(1.0 - product_of_complements, 4)


# The bonus applied when >=2 independent upstream confidences agree (see `propagate_confidence`).
# Disclosed and small by design: propagation must never let a downstream conclusion exceed what its
# weakest required input would alone justify by more than a modest margin — the bonus rewards
# genuine multi-input agreement without letting it manufacture certainty no single input has.
_PROPAGATION_AGREEMENT_BONUS = 0.05


def propagate_confidence(*upstream: float) -> float:
    """Propagate confidence."""
    if not upstream:
        return 0.0
    if len(upstream) == 1:
        return round(upstream[0], 4)
    base = min(upstream)
    spread = max(upstream) - min(upstream)
    # Only reward agreement when upstream values are actually close together (spread <= 0.2) —
    # widely disagreeing upstream inputs are not "reinforcing," and must not receive a bonus.
    bonus = _PROPAGATION_AGREEMENT_BONUS if spread <= 0.2 else 0.0
    return round(min(1.0, base + bonus), 4)


ConfidenceLabel = Literal["low", "medium", "high"]

_HIGH_THRESHOLD = 0.6
_MEDIUM_THRESHOLD = 0.3


def label_confidence(value: float) -> ConfidenceLabel:
    """Map a [0, 1] confidence value to the shared low/medium/high label. This is the one place in
    the codebase that decides these cutoffs — see `_HIGH_THRESHOLD`/`_MEDIUM_THRESHOLD` above."""
    if value >= _HIGH_THRESHOLD:
        return "high"
    if value >= _MEDIUM_THRESHOLD:
        return "medium"
    return "low"
