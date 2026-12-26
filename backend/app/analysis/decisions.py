"""Prioritize decisions from evidence, hypotheses, risks and funding gaps."""

from __future__ import annotations

from typing import TypedDict

from app.analysis.confidence_engine import label_confidence, propagate_confidence
from app.analysis.discovery import stated_budget
from app.analysis.financial_model import rupees_text

DECISION_SYNTHESIS_VERSION = "v1"

_UNRESOLVED_CONTRADICTION_KINDS = ("ambiguity", "true_contradiction")
_ACTIONABLE_GUIDANCE_CATEGORIES = ("discovery_question", "validation_opportunity")

_SEVERITY_RANK: dict[str, int] = {"high": 2, "medium": 1, "low": 0}


class DecisionSynthesis(TypedDict):
    decision_synthesis_version: str
    overall_decision: str
    decision_confidence: float
    decision_confidence_label: str
    decision_rationale: str
    supporting_evidence: list[str]
    conflicting_evidence: list[str]
    remaining_uncertainties: list[dict]
    highest_priority_opportunity: dict | None
    highest_priority_risk: dict | None
    highest_priority_action: dict | None
    highest_learning_goal: dict | None
    highest_validation_goal: dict | None
    why_this_decision: str
    what_would_change_this_decision: list[str]
    alternative_decisions: list[dict]
    mentor_summary: str
    investor_summary: str
    reasoning_trace: list[dict]
    budget_reality_check: dict | None


_EXPANSION_PHRASES = (
    "rapid expansion",
    "expand rapidly",
    "scale aggressively",
    "scale rapidly",
    "aggressive growth",
)
_LOW_CAPITAL_THRESHOLD_INR = 200_000


def _budget_reality_check(
    opportunity: dict | None, action: dict | None, budget_amount: float | None
) -> dict | None:
    if budget_amount is None or budget_amount >= _LOW_CAPITAL_THRESHOLD_INR:
        return None
    flagged_fields: list[str] = []
    for label, item, text_keys in (
        ("highest_priority_opportunity", opportunity, ("opportunity", "reason")),
        ("highest_priority_action", action, ("action", "title", "rationale")),
    ):
        if not item:
            continue
        combined = " ".join(str(item.get(k, "")) for k in text_keys).lower()
        if any(phrase in combined for phrase in _EXPANSION_PHRASES):
            flagged_fields.append(label)
    if not flagged_fields:
        return None
    return {
        "flagged": True,
        "flagged_fields": flagged_fields,
        "note": (
            f"The founder set a budget of at most {rupees_text(budget_amount)}, which is not enough "
            "to fund rapid expansion or aggressive scaling. Treat the flagged "
            "recommendation(s) above as conditional on raising additional funding first, not as an "
            "immediate next step at the founder's current budget."
        ),
    }


def _leading(hyps: list[dict] | None) -> dict | None:
    if not hyps:
        return None
    return next((h for h in hyps if h["status"] == "leading"), hyps[0])


def _category(hypothesis_set: dict, name: str) -> list[dict]:
    return (hypothesis_set or {}).get("categories", {}).get(name, [])


def _unresolved_contradictions(contradiction_set: dict | None) -> list[dict]:
    return [
        c
        for c in (contradiction_set or {}).get("contradictions", [])
        if c.get("kind") in _UNRESOLVED_CONTRADICTION_KINDS
    ]


def _missing_information(contradiction_set: dict | None) -> list[dict]:
    return [
        c
        for c in (contradiction_set or {}).get("contradictions", [])
        if c.get("kind") == "missing_information"
    ]


def _decision_confidence(
    evidence_ledger_summary: dict, unresolved: list[dict]
) -> float:
    overall = (evidence_ledger_summary or {}).get("overall_confidence", 0.0)
    not_contested = [round(1.0 - c["confidence"], 4) for c in unresolved]
    return propagate_confidence(overall, *not_contested)


def _regulatory_risk_hypothesis(major_risk_hyps: list[dict]) -> dict | None:
    """A regulatory-classification Hypothesis never carries an evidence-ledger id (see
    `app.analysis.venture_frame._regulatory_context_field`) — that structural fact, not a new rule,
    is what distinguishes it from a confirmed-negative rubric-gap Hypothesis in the same category."""
    return next(
        (h for h in major_risk_hyps if h["supporting_evidence_ids"] == []), None
    )


def _highest_priority_opportunity(
    hypothesis_set: dict, venture_frame: dict, strategic_opportunity: dict | None
) -> dict | None:
    major_opportunity = _leading(_category(hypothesis_set, "major_opportunity"))
    primary_domain = None
    positioning = (venture_frame or {}).get("positioning") or {}
    if positioning.get("primary") and positioning["primary"].get("value") is not None:
        primary_domain = positioning["primary"]["value"]

    strategic_primary = (strategic_opportunity or {}).get("primary_opportunity")
    corroborated = bool(
        strategic_primary
        and primary_domain
        and str(strategic_primary.get("opportunity", "")).strip().lower()
        == str(primary_domain).strip().lower()
    )

    if major_opportunity is not None:
        return {
            "title": major_opportunity["title"],
            "description": major_opportunity["explanation"],
            "confidence": major_opportunity["confidence"],
            "source": "evidence_ledger",
            "supporting_evidence_ids": list(
                major_opportunity["supporting_evidence_ids"]
            ),
            "corroborated_by": ["strategic_opportunity"] if corroborated else [],
        }
    if strategic_primary is not None:
        return {
            "title": strategic_primary.get("opportunity"),
            "description": strategic_primary.get("reason", ""),
            "confidence": None,
            "source": "strategic_opportunity",
            "supporting_evidence_ids": [],
            "corroborated_by": [],
            "note": (
                "No confirmed-positive rubric evidence yet supports a stronger, evidence-linked "
                "opportunity — this is broader strategic reasoning, not a confirmed strength."
            ),
        }
    return None


def _highest_priority_risk(
    hypothesis_set: dict,
    unresolved_contradictions: list[dict],
    risk_assessment: list[dict] | None,
) -> dict | None:
    major_risk_hyps = _category(hypothesis_set, "major_risk")
    regulatory = _regulatory_risk_hypothesis(major_risk_hyps)
    if regulatory is not None:
        return {
            "title": regulatory["title"],
            "description": regulatory["explanation"],
            "confidence": regulatory["confidence"],
            "source": "evidence_ledger",
            "supporting_evidence_ids": list(regulatory["supporting_evidence_ids"]),
            "reason_ranked_first": "Regulatory/legal exposure outranks an ordinary rubric gap regardless of confidence — the same precedent app.analysis.mentor_synthesis/strategic_opportunity already apply.",
        }
    leading_risk = _leading(major_risk_hyps)
    if leading_risk is not None:
        return {
            "title": leading_risk["title"],
            "description": leading_risk["explanation"],
            "confidence": leading_risk["confidence"],
            "source": "evidence_ledger",
            "supporting_evidence_ids": list(leading_risk["supporting_evidence_ids"]),
            "reason_ranked_first": "The strongest confirmed-negative rubric evidence available.",
        }
    if unresolved_contradictions:
        worst = max(
            unresolved_contradictions, key=lambda c: _SEVERITY_RANK[c["severity"]]
        )
        return {
            "title": worst["title"],
            "description": worst["description"],
            "confidence": worst["confidence"],
            "source": "contradiction_set",
            "supporting_evidence_ids": list(worst["supporting_evidence_ids"]),
            "reason_ranked_first": "The highest-severity still-open contradiction, in the absence of any confirmed rubric or regulatory risk.",
        }
    if risk_assessment:
        worst = max(
            risk_assessment, key=lambda r: _SEVERITY_RANK.get(r.get("severity"), 0)
        )
        return {
            "title": worst["title"],
            "description": worst.get("mitigation", ""),
            "confidence": None,
            "source": "student3_risk_assessment",
            "supporting_evidence_ids": [],
            "reason_ranked_first": "No evidence-ledger-linked or regulatory risk exists yet; the highest-severity planning risk from the fixed risk taxonomy.",
        }
    return None


def _highest_priority_action(
    ranked_actions: list[dict] | None, founder_guidance_items: list[dict] | None
) -> dict | None:
    if ranked_actions:
        top = ranked_actions[0]
        return {
            "title": top["title"],
            "description": top.get("evidence_basis", [None])[0] or "",
            "source": "student3_ranked_actions",
            "priority_score": top.get("priority_score"),
        }
    guidance = sorted(
        (
            item
            for item in (founder_guidance_items or [])
            if item["category"] in _ACTIONABLE_GUIDANCE_CATEGORIES
        ),
        key=lambda i: i["priority"],
    )
    if guidance:
        top = guidance[0]
        return {
            "title": top["next_step"],
            "description": top.get("observation", ""),
            "source": "founder_guidance_items",
            "priority_score": None,
        }
    return None


def _highest_guidance_goal(
    founder_guidance_items: list[dict] | None, category: str
) -> dict | None:
    matches = sorted(
        (
            item
            for item in (founder_guidance_items or [])
            if item["category"] == category
        ),
        key=lambda i: i["priority"],
    )
    if not matches:
        return None
    top = matches[0]
    return {
        "title": top["title"],
        "next_step": top["next_step"],
        "why_it_matters": top["why_it_matters"],
    }


def _overall_decision(readiness_hyp: dict | None, positioning_hyp: dict | None) -> str:
    if readiness_hyp is None and positioning_hyp is None:
        return "There isn't enough confirmed evidence yet to reach a decision — this isn't a negative verdict, just an honest reflection of what's been submitted so far."
    parts = []
    if positioning_hyp is not None:
        parts.append(f"a venture positioned as {positioning_hyp['title']}")
    if readiness_hyp is not None:
        parts.append(
            f"currently at the '{readiness_hyp['title'].replace('Readiness level: ', '')}' readiness level"
        )
    return "This is " + " ".join(parts) + "."


def _decision_rationale(
    readiness_hyp: dict | None, evidence_ledger_summary: dict, unresolved: list[dict]
) -> str:
    overall_confidence = (evidence_ledger_summary or {}).get("overall_confidence", 0.0)
    base = f"This reasoning rests on evidence combining to {label_confidence(overall_confidence)} overall confidence ({overall_confidence:.2f})."
    if readiness_hyp is not None:
        base += f" {readiness_hyp['explanation']}"
    if unresolved:
        base += f" {len(unresolved)} part(s) of the picture are still genuinely open and have been weighed into the confidence above, not ignored."
    else:
        base += (
            " No unresolved ambiguity or contradiction currently weighs against this."
        )
    return base


def _why_this_decision(readiness_hyp: dict | None) -> str:
    if readiness_hyp is None or readiness_hyp.get("self_critique") is None:
        return "No single leading hypothesis with enough evidence exists yet to explain a preference one way or another."
    return readiness_hyp["self_critique"]["why_this_might_be_wrong"]


def _what_would_change_this_decision(
    unresolved: list[dict], alternative_explanations: list[dict]
) -> list[str]:
    items = [c["recommended_investigation"] for c in unresolved]
    items += [a["recommended_experiment"] for a in alternative_explanations]
    # Preserve order, drop exact duplicates (e.g. the same investigation surfaced by both
    # detectors) without re-deriving anything new.
    seen: set[str] = set()
    deduped = []
    for item in items:
        if item not in seen:
            seen.add(item)
            deduped.append(item)
    return deduped


def _mentor_summary(
    overall_decision: str,
    opportunity: dict | None,
    risk: dict | None,
    action: dict | None,
) -> str:
    sentence = overall_decision
    if opportunity is not None:
        sentence += f" Your strongest lead right now is {opportunity['title']}."
    if risk is not None:
        sentence += f" The thing most worth watching is {risk['title'].lower()}."
    if action is not None:
        sentence += f" Your next concrete step: {action['title'].lower()}."
    return sentence


def _investor_summary(
    readiness_hyp: dict | None,
    opportunity: dict | None,
    risk: dict | None,
    decision_confidence: float,
) -> str:
    level = (
        readiness_hyp["title"].replace("Readiness level: ", "")
        if readiness_hyp
        else "not yet assessable"
    )
    sentence = f"Readiness: {level}, evidence confidence {label_confidence(decision_confidence)} ({decision_confidence:.2f})."
    if opportunity is not None:
        sentence += f" Primary opportunity: {opportunity['title']}."
    if risk is not None:
        sentence += f" Primary risk: {risk['title']}."
    return sentence


def _reasoning_trace(
    readiness_hyp: dict | None,
    unresolved: list[dict],
    missing: list[dict],
    corroborated_opportunity: bool,
) -> list[dict]:
    return [
        {
            "question": "What do multiple modules independently agree on?",
            "answer": (
                "The Strategic Opportunity module's primary opportunity names the same domain the "
                "Hypothesis Set's leading positioning hypothesis already identified."
                if corroborated_opportunity
                else "No genuine cross-module agreement (beyond restating the same evidence) was found this run."
            ),
        },
        {
            "question": "Which modules disagree?",
            "answer": (
                f"{len(unresolved)} unresolved ambiguity/contradiction record(s) — see conflicting_evidence."
                if unresolved
                else "No unresolved disagreement was found."
            ),
        },
        {
            "question": "Which hypothesis survives every challenge?",
            "answer": (
                f"'{readiness_hyp['title']}' — the leading readiness hypothesis, still ranked leading after every contradiction and alternative check."
                if readiness_hyp is not None
                else "No leading hypothesis exists yet to survive a challenge."
            ),
        },
        {
            "question": "What uncertainty remains?",
            "answer": f"{len(missing)} open question(s) with no evidence yet; {len(unresolved)} genuinely contested point(s).",
        },
    ]


def build_decision_synthesis(
    evidence_ledger: list[dict] | None = None,
    evidence_ledger_summary: dict | None = None,
    venture_frame: dict | None = None,
    hypothesis_set: dict | None = None,
    contradiction_set: dict | None = None,
    alternative_explanation_set: dict | None = None,
    funding_assessment: dict | None = None,
    industry_prediction: dict | None = None,
    success_prediction: dict | None = None,
    strategic_opportunity: dict | None = None,
    founder_guidance_items: list[dict] | None = None,
    ranked_actions: list[dict] | None = None,
    risk_assessment: list[dict] | None = None,
    market_evidence: dict | None = None,
) -> DecisionSynthesis:
    """Assemble the one canonical Decision Synthesis object for an analysis run. Deterministic and
    idempotent: identical inputs always produce an equal output. See module docstring for the full
    audit of what is reused, what is newly reasoned across, and the disclosed weighting rules.
    """
    hypothesis_set = hypothesis_set or {"categories": {}}
    venture_frame = venture_frame or {}
    contradiction_set = contradiction_set or {"contradictions": []}
    alternative_explanation_set = alternative_explanation_set or {
        "alternative_explanations": []
    }
    evidence_ledger_summary = evidence_ledger_summary or {}

    readiness_hyp = _leading(_category(hypothesis_set, "readiness"))
    positioning_hyp = _leading(_category(hypothesis_set, "industry_interpretation"))

    unresolved = _unresolved_contradictions(contradiction_set)
    missing = _missing_information(contradiction_set)

    decision_confidence = _decision_confidence(evidence_ledger_summary, unresolved)

    opportunity = _highest_priority_opportunity(
        hypothesis_set, venture_frame, strategic_opportunity
    )
    risk = _highest_priority_risk(hypothesis_set, unresolved, risk_assessment)
    action = _highest_priority_action(ranked_actions, founder_guidance_items)
    learning_goal = _highest_guidance_goal(founder_guidance_items, "discovery_question")
    validation_goal = _highest_guidance_goal(
        founder_guidance_items, "validation_opportunity"
    )

    supporting_evidence: list[str] = []
    for category_hyps in (hypothesis_set.get("categories") or {}).values():
        leading = _leading(category_hyps)
        if leading is not None:
            for evidence_id in leading["supporting_evidence_ids"]:
                if evidence_id not in supporting_evidence:
                    supporting_evidence.append(evidence_id)

    conflicting_evidence: list[str] = []
    for record in unresolved:
        for evidence_id in record["conflicting_evidence_ids"]:
            if evidence_id not in conflicting_evidence:
                conflicting_evidence.append(evidence_id)
    for alt in alternative_explanation_set.get("alternative_explanations", []):
        for evidence_id in alt.get("contradicting_evidence_ids", []):
            if evidence_id not in conflicting_evidence:
                conflicting_evidence.append(evidence_id)

    remaining_uncertainties = [
        {"category": c["category"], "kind": c["kind"], "description": c["description"]}
        for c in unresolved + missing
    ]

    overall_decision = _overall_decision(readiness_hyp, positioning_hyp)
    decision_rationale = _decision_rationale(
        readiness_hyp, evidence_ledger_summary, unresolved
    )
    why_this = _why_this_decision(readiness_hyp)
    what_would_change = _what_would_change_this_decision(
        unresolved, alternative_explanation_set.get("alternative_explanations", [])
    )
    mentor_summary = _mentor_summary(overall_decision, opportunity, risk, action)
    investor_summary = _investor_summary(
        readiness_hyp, opportunity, risk, decision_confidence
    )
    corroborated_opportunity = bool(opportunity and opportunity.get("corroborated_by"))
    reasoning_trace = _reasoning_trace(
        readiness_hyp, unresolved, missing, corroborated_opportunity
    )
    budget_reality_check = _budget_reality_check(
        opportunity, action, stated_budget(market_evidence)["high"]
    )

    return {
        "decision_synthesis_version": DECISION_SYNTHESIS_VERSION,
        "overall_decision": overall_decision,
        "decision_confidence": decision_confidence,
        "decision_confidence_label": label_confidence(decision_confidence),
        "decision_rationale": decision_rationale,
        "supporting_evidence": supporting_evidence,
        "conflicting_evidence": conflicting_evidence,
        "remaining_uncertainties": remaining_uncertainties,
        "highest_priority_opportunity": opportunity,
        "highest_priority_risk": risk,
        "highest_priority_action": action,
        "highest_learning_goal": learning_goal,
        "highest_validation_goal": validation_goal,
        "why_this_decision": why_this,
        "what_would_change_this_decision": what_would_change,
        "alternative_decisions": list(
            alternative_explanation_set.get("alternative_explanations", [])
        ),
        "mentor_summary": mentor_summary,
        "investor_summary": investor_summary,
        "reasoning_trace": reasoning_trace,
        "budget_reality_check": budget_reality_check,
    }
