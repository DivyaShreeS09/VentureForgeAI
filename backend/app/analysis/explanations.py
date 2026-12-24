"""Generate competing interpretations of venture evidence without inventing facts."""

from __future__ import annotations

from typing import TypedDict

from app.analysis.confidence_engine import propagate_confidence
from app.analysis.contradiction_engine import CATEGORY_INFO
from app.analysis.venture_frame import is_known

ALTERNATIVE_EXPLANATION_ENGINE_VERSION = "v1"


class AlternativeExplanation(TypedDict):
    id: str
    category: str
    title: str
    description: str
    confidence: float
    supporting_evidence_ids: list[str]
    contradicting_evidence_ids: list[str]
    assumptions: list[str]
    why_primary_may_be_incomplete: str
    distinguishing_evidence: str
    recommended_experiment: str
    expected_outcome_if_true: str
    expected_outcome_if_false: str
    primary_explanation_id: str


def _categories_flagged_ambiguous(contradiction_set: dict | None) -> set[str]:
    """Read (never recompute) which Hypothesis Set categories the Contradiction Engine already
    flagged as genuinely open. Relies on the `"{category}:ambiguity"` id format
    `app.analysis.contradiction_engine._ambiguity_contradictions` already establishes."""
    return {
        c["id"].rsplit(":ambiguity", 1)[0]
        for c in (contradiction_set or {}).get("contradictions", [])
        if c.get("kind") == "ambiguity" and c["id"].endswith(":ambiguity")
    }


def _hypothesis_alternatives(
    hypothesis_set: dict, contradiction_set: dict
) -> tuple[list[AlternativeExplanation], set[str]]:
    alternatives: list[AlternativeExplanation] = []
    touched_categories: set[str] = set()
    flagged = _categories_flagged_ambiguous(contradiction_set)
    categories = (hypothesis_set or {}).get("categories", {})
    for category_name in flagged:
        hyps = categories.get(category_name)
        info = CATEGORY_INFO.get(category_name)
        if not hyps or not info:
            continue
        leading = next((h for h in hyps if h["status"] == "leading"), None)
        if leading is None or leading.get("self_critique") is None:
            continue
        for hyp in hyps:
            if hyp["id"] == leading["id"] or hyp["status"] == "rejected":
                continue
            alternatives.append(
                {
                    "id": f"{category_name}:{hyp['id']}:alternative",
                    "category": info["contradiction_category"],
                    "title": hyp["title"],
                    "description": hyp["explanation"],
                    "confidence": hyp["confidence"],
                    "supporting_evidence_ids": list(hyp["supporting_evidence_ids"]),
                    "contradicting_evidence_ids": list(
                        hyp["contradicting_evidence_ids"]
                    ),
                    "assumptions": list(hyp["assumptions"]),
                    "why_primary_may_be_incomplete": leading["self_critique"][
                        "why_this_might_be_wrong"
                    ],
                    "distinguishing_evidence": (
                        f'If "{leading["what_would_strengthen"]}" turns out true, the current leading '
                        f'explanation ("{leading["title"]}") holds; if instead "{hyp["what_would_strengthen"]}" '
                        f'turns out true, this alternative ("{hyp["title"]}") becomes the stronger fit.'
                    ),
                    "recommended_experiment": leading["self_critique"][
                        "experiment_to_resolve_uncertainty"
                    ],
                    "expected_outcome_if_true": hyp["what_would_strengthen"],
                    "expected_outcome_if_false": hyp["what_would_weaken"],
                    "primary_explanation_id": leading["id"],
                }
            )
            touched_categories.add(category_name)
    return alternatives, touched_categories


def _stage_gated_alternatives(
    venture_frame: dict, hypothesis_set: dict
) -> tuple[list[AlternativeExplanation], set[str]]:
    """The one evidence-grounded alternative to a confirmed traction gap available in this pipeline
    today: the venture's own stage. See module docstring for why the other named traction
    alternatives are not implemented."""
    major_risk = (hypothesis_set or {}).get("categories", {}).get("major_risk", [])
    leading = next((h for h in major_risk if h["status"] == "leading"), None)
    if leading is None or "rubric:traction" not in leading["supporting_evidence_ids"]:
        return [], set()
    venture_stage = (venture_frame or {}).get("venture_stage")
    if not venture_stage or not is_known(venture_stage):
        return [], set()
    if venture_stage["value"] not in ("idea", "mvp"):
        return [], set()
    confidence = propagate_confidence(
        leading["confidence"], venture_stage["confidence"]
    )
    return (
        [
            {
                "id": "major_risk:too_early_to_measure:alternative",
                "category": "evidence_contradiction",
                "title": "Too early to measure",
                "description": (
                    "The rubric shows no confirmed traction yet, but the venture is still at the "
                    f'"{venture_stage["value"]}" stage — at this point, an absence of traction may simply '
                    "reflect timing rather than a real weakness in the venture itself."
                ),
                "confidence": confidence,
                "supporting_evidence_ids": list(venture_stage["evidence_ids"]),
                "contradicting_evidence_ids": [],
                "assumptions": [
                    "Assumes the founder's stated venture stage still accurately reflects where the venture is today."
                ],
                "why_primary_may_be_incomplete": (
                    "A confirmed absence of traction reads the same whether a venture has been trying and "
                    "failing to gain traction, or simply hasn't reached the stage where traction is expected "
                    "yet — the rubric answer alone cannot distinguish the two."
                ),
                "distinguishing_evidence": (
                    "Whether traction evidence appears once the venture reaches a later stage (e.g. "
                    "mvp/early_traction) would distinguish 'too early to measure' from a genuine traction gap."
                ),
                "recommended_experiment": "Revisit this rubric dimension once the venture reaches its next stage milestone.",
                "expected_outcome_if_true": "Traction evidence appears naturally once the venture reaches a later stage.",
                "expected_outcome_if_false": "Traction remains unconfirmed even after the venture advances to a later stage.",
                "primary_explanation_id": leading["id"],
            }
        ],
        {"major_risk"},
    )


def _single_explanation_categories(
    hypothesis_set: dict, touched_categories: set[str]
) -> list[dict]:
    """SELF CHALLENGE, made explicit: for every category not already given an alternative above,
    record that the question was asked and nothing evidence-supported was found — never silently
    omitted."""
    result: list[dict] = []
    for category_name, hyps in (hypothesis_set or {}).get("categories", {}).items():
        if category_name in touched_categories or not hyps:
            continue
        leading = next((h for h in hyps if h["status"] == "leading"), hyps[0])
        result.append(
            {
                "category": category_name,
                "leading_explanation": leading["title"],
                "note": (
                    "No evidence-supported alternative was found — the leading explanation is the only "
                    "one the current evidence honestly supports."
                ),
            }
        )
    return result


def build_alternative_explanation_set(
    evidence_ledger: list[dict] | None = None,
    venture_frame: dict | None = None,
    hypothesis_set: dict | None = None,
    contradiction_set: dict | None = None,
) -> dict:
    """Build alternative explanation set."""
    hypothesis_set = hypothesis_set or {"categories": {}}
    venture_frame = venture_frame or {}
    contradiction_set = contradiction_set or {"contradictions": []}

    alternatives: list[AlternativeExplanation] = []
    touched: set[str] = set()

    hyp_alternatives, hyp_touched = _hypothesis_alternatives(
        hypothesis_set, contradiction_set
    )
    alternatives.extend(hyp_alternatives)
    touched |= hyp_touched

    stage_alternatives, stage_touched = _stage_gated_alternatives(
        venture_frame, hypothesis_set
    )
    alternatives.extend(stage_alternatives)
    touched |= stage_touched

    return {
        "alternative_explanation_engine_version": ALTERNATIVE_EXPLANATION_ENGINE_VERSION,
        "alternative_explanations": alternatives,
        "categories_with_single_explanation": _single_explanation_categories(
            hypothesis_set, touched
        ),
    }
