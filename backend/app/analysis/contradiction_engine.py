"""Contradiction engine for venture assessment."""

from __future__ import annotations

from typing import Literal, TypedDict

from app.analysis.confidence_engine import combine_confidence

CONTRADICTION_ENGINE_VERSION = "v1"

ContradictionKind = Literal[
    "true_contradiction", "ambiguity", "missing_information", "evolution"
]
Severity = Literal["low", "medium", "high"]


class Contradiction(TypedDict):
    id: str
    category: str
    kind: ContradictionKind
    title: str
    description: str
    severity: Severity
    confidence: float
    supporting_evidence_ids: list[str]
    conflicting_evidence_ids: list[str]
    affected_modules: list[str]
    recommended_investigation: str
    possible_explanations: list[str]


class CategoryInfo(TypedDict):
    contradiction_category: str
    affected_modules: list[str]
    severity: Severity


# Fixed severity per category, a judgement call. Customer and problem ambiguity is high
# because every recommendation depends on who and what; industry, model and readiness
# are medium; an opportunity only affects what to highlight, so it is low.
CATEGORY_INFO: dict[str, CategoryInfo] = {
    "industry_interpretation": {
        "contradiction_category": "industry_contradiction",
        "affected_modules": ["app.ml.predictor", "app.analysis.venture_positioning"],
        "severity": "medium",
    },
    "target_customer": {
        "contradiction_category": "customer_contradiction",
        "affected_modules": ["market_evidence.customer_type"],
        "severity": "high",
    },
    "business_model": {
        "contradiction_category": "business_model_contradiction",
        "affected_modules": ["app.ml.funding_readiness"],
        "severity": "medium",
    },
    "core_problem": {
        "contradiction_category": "problem_contradiction",
        "affected_modules": ["app.analysis.business_model"],
        "severity": "high",
    },
    "differentiation": {
        # Differentiation is the venture's competitive-positioning claim within its business model —
        # no dedicated "differentiation_contradiction" category exists in the brief's example list,
        # and inventing a 13th label for one rubric dimension would add a distinction the founder
        # gains nothing from; it is the same underlying concern as business_model_contradiction.
        "contradiction_category": "business_model_contradiction",
        "affected_modules": ["app.ml.funding_readiness"],
        "severity": "medium",
    },
    "readiness": {
        "contradiction_category": "readiness_contradiction",
        "affected_modules": ["app.ml.funding_readiness"],
        "severity": "medium",
    },
    "major_opportunity": {
        # An opportunity claim rests directly on rubric/regulatory evidence; if it is ever
        # contradicted, the disagreement is about the evidence itself, not a distinct "opportunity"
        # concept — see app.analysis.hypothesis_set._major_opportunity.
        "contradiction_category": "evidence_contradiction",
        "affected_modules": ["app.ml.funding_readiness"],
        "severity": "low",
    },
    "major_risk": {
        "contradiction_category": "evidence_contradiction",
        "affected_modules": [
            "app.ml.funding_readiness",
            "app.analysis.regulatory_context",
        ],
        "severity": "medium",
    },
}

# Not modelled as contradictions: revenue and traction hold one state per run, so two
# values cannot compete; market and technology have no venture-frame field; regulatory
# is already one of the major_risk hypotheses. Comparing overall ledger confidence with
# one hypothesis is left out too: the two have different scopes and would differ for
# most ventures.


def _combine_pair(a: float, b: float) -> float:
    """Combine two already-computed confidence values as independent signals, using the exact same
    noisy-OR pattern `app.analysis.hypothesis_set._merge_matching_labels` already established for
    combining two hypothesis confidences — reused here via the shared `combine_confidence`, not a
    new formula."""
    return combine_confidence(
        [
            {
                "id": "a",
                "claim": "",
                "dimension": None,
                "source_type": "signal_a",
                "base_confidence": a,
                "evidence_state": None,
                "contradicts": [],
            },
            {
                "id": "b",
                "claim": "",
                "dimension": None,
                "source_type": "signal_b",
                "base_confidence": b,
                "evidence_state": None,
                "contradicts": [],
            },
        ]
    )


def _ambiguity_contradictions(hypothesis_set: dict) -> list[Contradiction]:
    """Ambiguity contradictions."""
    contradictions: list[Contradiction] = []
    categories = (hypothesis_set or {}).get("categories", {})
    for category_name, hyps in categories.items():
        info = CATEGORY_INFO.get(category_name)
        if not info or not hyps:
            continue
        conflicted = [h for h in hyps if h.get("contradicting_evidence_ids")]
        if not conflicted:
            continue
        leading = next((h for h in hyps if h["status"] == "leading"), hyps[0])
        alternative = next((h for h in conflicted if h["id"] != leading["id"]), None)
        if alternative is None:
            continue
        confidence = _combine_pair(leading["confidence"], alternative["confidence"])
        contradictions.append(
            {
                "id": f"{category_name}:ambiguity",
                "category": info["contradiction_category"],
                "kind": "ambiguity",
                "title": f"Two readings of {category_name.replace('_', ' ')} are still open",
                "description": (
                    f'"{leading["title"]}" is the leading interpretation, but "{alternative["title"]}" '
                    "hasn't been ruled out yet. This isn't two pieces of evidence pulling in different "
                    "directions — the underlying signal itself flagged this as uncertain, and clarifying "
                    "it will improve the recommendations."
                ),
                "severity": info["severity"],
                "confidence": confidence,
                "supporting_evidence_ids": list(leading["supporting_evidence_ids"]),
                "conflicting_evidence_ids": list(
                    alternative["supporting_evidence_ids"]
                ),
                "affected_modules": list(info["affected_modules"]),
                "recommended_investigation": (
                    f"Confirm directly with the founder which better describes the venture: "
                    f'"{leading["title"]}" or "{alternative["title"]}".'
                ),
                "possible_explanations": [
                    "The underlying classifier/resolver was not confident enough to commit to a single answer.",
                    "The founder's description may genuinely support either reading equally well today.",
                    "One additional confirming detail from the founder would likely resolve this.",
                ],
            }
        )
    return contradictions


def _missing_information_items(venture_frame: dict) -> list[Contradiction]:
    """One record per open question already computed by `app.analysis.venture_frame` — read, not
    recomputed. Confidence is 1.0 here because there is no uncertainty about the fact itself (the
    absence of evidence is directly observed, not inferred); severity is fixed low because a gap is
    routine at this stage, not a warning sign — see `app.analysis.founder_guidance` for the existing,
    unduplicated logic that already turns the same gaps into founder-facing discovery questions."""
    open_questions = (venture_frame or {}).get("open_questions") or []
    items: list[Contradiction] = []
    for label in open_questions:
        slug = label.strip().lower().replace(" ", "_").replace("/", "_")
        items.append(
            {
                "id": f"missing_information:{slug}",
                "category": "missing_information",
                "kind": "missing_information",
                "title": f"{label} is still an open question",
                "description": (
                    f"There isn't yet any founder-confirmed evidence for {label.lower()}. This isn't a "
                    "contradiction — it's simply a gap the current evidence doesn't cover yet."
                ),
                "severity": "low",
                "confidence": 1.0,
                "supporting_evidence_ids": [],
                "conflicting_evidence_ids": [],
                "affected_modules": ["app.ml.funding_readiness"],
                "recommended_investigation": f"Ask the founder directly about {label.lower()}.",
                "possible_explanations": [
                    "The founder hasn't been asked this question yet.",
                    "The founder may not have this information themselves yet — that's normal at this stage.",
                ],
            }
        )
    return items


def _counts(contradictions: list[Contradiction]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in contradictions:
        counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    return counts


def build_contradiction_set(
    evidence_ledger: list[dict] | None = None,
    venture_frame: dict | None = None,
    hypothesis_set: dict | None = None,
) -> dict:
    """Build contradiction set."""
    venture_frame = venture_frame or {}
    hypothesis_set = hypothesis_set or {"categories": {}}

    contradictions: list[Contradiction] = []
    contradictions.extend(_ambiguity_contradictions(hypothesis_set))
    contradictions.extend(_missing_information_items(venture_frame))

    return {
        "contradiction_engine_version": CONTRADICTION_ENGINE_VERSION,
        "contradictions": contradictions,
        "counts_by_kind": _counts(contradictions),
    }
