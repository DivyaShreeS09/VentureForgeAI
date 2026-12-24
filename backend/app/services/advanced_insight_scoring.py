"""Advanced Insight Scoring — the calibration layer between raw ML/rubric outputs and what a founder sees under the (collapsed, opt-in) "Advanced Insights" section of the Reveal page."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ScoreFactor:
    name: str
    value: str  # a short, plain-language band label — "Strong" / "Good" / "Medium" / "Limited"


@dataclass
class AdvancedInsight:
    score: int  # 0-100, calibrated — never a raw model probability
    label: str  # short, plain-language headline for the score band
    explanation: (
        str  # one beginner-English sentence explaining what the score measures (fixed
    )
    # per card — describes the metric itself, not this venture)
    confidence: (
        str  # "high" | "medium" | "low" — how much to trust this particular number
    )
    factors: list[ScoreFactor] = field(default_factory=list)
    interpretation: str = ""
    # `improve` is one concrete, venture-specific action — never "improve your marketing"-style
    # vagueness — the founder could act on it today.
    improve: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "label": self.label,
            "explanation": self.explanation,
            "confidence": self.confidence,
            "factors": [{"name": f.name, "value": f.value} for f in self.factors],
            "interpretation": self.interpretation,
            "improve": self.improve,
        }


def _clamp(value: float, lo: int = 0, hi: int = 100) -> int:
    return int(round(min(hi, max(lo, value))))


def _band(
    value: float, thresholds: tuple[float, float, float] = (0.35, 0.6, 0.8)
) -> str:
    """Maps any 0-1 fraction to one of 4 plain-language bands — the same 4-word vocabulary used
    across every Advanced Insight factor breakdown, so a founder learns one small vocabulary
    instead of a different scale per card."""
    low, mid, high = thresholds
    if value >= high:
        return "Strong"
    if value >= mid:
        return "Good"
    if value >= low:
        return "Medium"
    return "Limited"


class ModelSignalExtractor:
    """Pulls the exact raw fields each already-computed output exposes, into one small shape per
    signal. Never calls a model, never recomputes anything — purely a read-and-reshape layer."""

    @staticmethod
    def industry_signal(industry_prediction: dict[str, Any] | None) -> dict[str, Any]:
        if not industry_prediction:
            return {"available": False}
        return {
            "available": True,
            "confidence": float(industry_prediction.get("confidence") or 0.0),
            "is_uncertain": bool(industry_prediction.get("is_uncertain")),
            "alternatives_count": len(industry_prediction.get("alternatives") or []),
        }

    @staticmethod
    def historical_signal(success_prediction: dict[str, Any] | None) -> dict[str, Any]:
        if not success_prediction:
            return {"available": False}
        return {
            "available": True,
            "success_probability": float(
                success_prediction.get("success_probability") or 0.5
            ),
            "is_uncertain": bool(success_prediction.get("is_uncertain")),
            "missing_features_count": len(
                success_prediction.get("missing_features") or []
            ),
        }

    @staticmethod
    def funding_rubric_signal(
        funding_assessment: dict[str, Any] | None,
    ) -> dict[str, Any]:
        # Deliberately NOT called an "ML signal" anywhere — app.ml.funding_readiness is a
        # deterministic, hand-weighted rubric, not a trained model (see module docstring).
        if not funding_assessment:
            return {"available": False}
        return {
            "available": True,
            "overall_score": float(funding_assessment.get("overall_score") or 0.0),
            "missing_evidence_count": len(
                funding_assessment.get("missing_evidence") or []
            ),
        }


class ConfidenceAdjuster:
    """Reduces how much a raw signal is allowed to influence the final score when the source
    itself reports low confidence, high uncertainty, or missing inputs — never overrides a signal
    upward, only ever discounts it."""

    @staticmethod
    def weight_for_industry(signal: dict[str, Any]) -> float:
        if not signal.get("available"):
            return 0.0
        weight = signal["confidence"]
        if signal["is_uncertain"]:
            weight *= 0.6
        # More live alternatives the classifier considered close means less certainty the top
        # pick is actually right, even at the same raw confidence number.
        if signal["alternatives_count"] >= 3:
            weight *= 0.85
        return max(0.0, min(1.0, weight))

    @staticmethod
    def weight_for_historical(signal: dict[str, Any]) -> float:
        if not signal.get("available"):
            return 0.0
        weight = 1.0
        if signal["is_uncertain"]:
            weight *= 0.5
        weight *= max(0.2, 1 - 0.15 * signal["missing_features_count"])
        return max(0.0, min(1.0, weight))

    @staticmethod
    def weight_for_funding_rubric(signal: dict[str, Any]) -> float:
        if not signal.get("available"):
            return 0.0
        # The rubric's own "missing_evidence" list IS its confidence signal — more gaps in the
        # evidence it was scored on means its number should count for less here.
        return max(0.2, 1 - 0.1 * signal["missing_evidence_count"])


_STAGE_READINESS_POINTS: dict[str, int] = {
    "Idea": 10,
    "Validating": 18,
    "Building": 24,
    "Early Customers": 32,
    "Growing": 40,
}

_FEASIBILITY_POINTS: dict[str, int] = {
    "enough_info": 30,
    "lean_pilot_recommended": 20,
    "needs_more_cost_info": 10,
}


def _funding_readiness_interpretation(
    stage_label: str, feasibility: str | None, risk_count: int
) -> str:
    if feasibility == "enough_info":
        budget_clause = (
            "your stated budget comfortably covers a realistic first version"
        )
    elif feasibility == "lean_pilot_recommended":
        budget_clause = "your stated budget fits a lean pilot but not a full launch yet"
    elif feasibility == "needs_more_cost_info":
        budget_clause = (
            "you haven't shared a starting budget yet, which limits this score"
        )
    else:
        budget_clause = "your budget situation isn't fully clear yet"
    risk_clause = (
        f"{risk_count} open risk area{'s' if risk_count != 1 else ''} still need attention"
        if risk_count
        else "no major open risks are currently flagged"
    )
    return f"You're at the {stage_label.lower()} stage, {budget_clause}, and {risk_clause}."


def _funding_readiness_improve(feasibility: str | None, risk_count: int) -> str:
    if feasibility == "needs_more_cost_info":
        return "Add a starting budget figure in your plan — this alone would sharpen this score."
    if risk_count > 2:
        return "Close your top open risk (see the Risks section below) to move this score up."
    if feasibility == "lean_pilot_recommended":
        return "Prove real demand with a small pilot before assuming you need a bigger budget."
    return "Keep adding evidence as you progress — this score updates automatically as your plan firms up."


def _historical_pattern_interpretation(
    has_business_type: bool,
    has_target_customer: bool,
    has_budget: bool,
    probability: float,
) -> str:
    known = []
    if has_business_type:
        known.append("your business type")
    if has_target_customer:
        known.append("your target customer")
    if has_budget:
        known.append("your budget")
    known_clause = (
        f"Known so far: {', '.join(known)}."
        if known
        else "Very little of your business plan is filled in yet."
    )
    if probability >= 0.6:
        pattern_clause = (
            "on top of that, the underlying pattern match is fairly strong."
        )
    elif probability >= 0.4:
        pattern_clause = "on top of that, the underlying pattern match is mixed."
    else:
        pattern_clause = (
            "on top of that, the underlying pattern match is currently weak."
        )
    return f"{known_clause} {pattern_clause}"


def _historical_pattern_improve(
    has_business_type: bool, has_target_customer: bool, has_budget: bool
) -> str:
    if not has_target_customer:
        return "Add who your target customer is — this is the single biggest gap right now."
    if not has_budget:
        return "Add your starting budget — this feeds directly into this signal."
    if not has_business_type:
        return "Add more detail about what kind of business this is so the match can sharpen."
    return "Keep this plan updated as you gather real evidence — the match improves as your details fill in."


def _industry_signal_interpretation(
    track_resolved: bool, raw_confidence: float, is_uncertain: bool
) -> str:
    if track_resolved and raw_confidence >= 0.6 and not is_uncertain:
        return "Your business details clearly point to one specific type of business, which makes this signal more trustworthy."
    if track_resolved:
        return "Your business type is resolved, but the underlying match itself is less confident about the exact industry fit."
    return "Your business type hasn't clearly resolved to one category yet, so this signal is currently weaker."


def _industry_signal_improve(track_resolved: bool, is_uncertain: bool) -> str:
    if not track_resolved:
        return "Add a clearer, more specific description of what your business actually does and sells."
    if is_uncertain:
        return "Add what makes your business specifically different from the closest few alternatives — that's what's making the match unclear."
    return "No action needed here — this signal is already reasonably clear for your current details."


class AdvancedInsightScorer:
    """Turns confidence-adjusted model/rubric signals plus this venture's own business_plan
    factors into the three calibrated Advanced Insight cards. Every branch reads a real field off
    this specific venture's already-computed data — nothing here is a fixed template."""

    @staticmethod
    def funding_readiness(
        business_plan: dict[str, Any] | None, funding_assessment: dict[str, Any] | None
    ) -> AdvancedInsight:
        plan = business_plan or {}
        stage_label = plan.get("current_stage_label") or "Idea"
        stage_points = _STAGE_READINESS_POINTS.get(stage_label, 15)

        money_plan = plan.get("money_plan") or {}
        budget_allocation = money_plan.get("budget_allocation") or {}
        feasibility = money_plan.get("launch_feasibility")
        if budget_allocation.get("available"):
            budget_points = _FEASIBILITY_POINTS.get(feasibility, 15)
        else:
            budget_points = 5  # no stated budget at all — genuinely less to go on

        risks = plan.get("risks") or []
        evidence_points = max(0, 20 - 4 * min(5, len(risks)))

        rubric_signal = ModelSignalExtractor.funding_rubric_signal(funding_assessment)
        rubric_weight = ConfidenceAdjuster.weight_for_funding_rubric(rubric_signal)
        rubric_points = (
            (rubric_signal.get("overall_score", 0.0) / 100 * 10 * rubric_weight)
            if rubric_signal.get("available")
            else 0.0
        )

        raw_total = stage_points + budget_points + evidence_points + rubric_points
        score = _clamp(raw_total)

        if score >= 70:
            label = "Well-positioned to move forward"
        elif score >= 45:
            label = "Developing — real progress, real gaps"
        else:
            label = "Early stage — more groundwork needed"

        confidence = (
            "high"
            if (budget_allocation.get("available") and len(risks) <= 3)
            else "medium"
            if budget_allocation.get("available") or risks
            else "low"
        )

        return AdvancedInsight(
            score=score,
            label=label,
            explanation=(
                "This score looks at how ready the business is to get money or start with the "
                "available resources. It considers your budget, business stage, costs, and other "
                "business signals."
            ),
            confidence=confidence,
            factors=[
                ScoreFactor(
                    "Starting budget",
                    "Strong"
                    if budget_points >= 25
                    else "Good"
                    if budget_points >= 15
                    else "Limited",
                ),
                ScoreFactor("Business stage", stage_label),
                ScoreFactor(
                    "Cost fit",
                    "Good"
                    if feasibility == "enough_info"
                    else "Developing"
                    if feasibility
                    else "Not yet known",
                ),
                ScoreFactor(
                    "Evidence available",
                    "Strong"
                    if evidence_points >= 14
                    else "Medium"
                    if evidence_points >= 8
                    else "Limited",
                ),
            ],
            interpretation=_funding_readiness_interpretation(
                stage_label, feasibility, len(risks)
            ),
            improve=_funding_readiness_improve(feasibility, len(risks)),
        )

    @staticmethod
    def historical_pattern(
        success_prediction: dict[str, Any] | None, business_plan: dict[str, Any] | None
    ) -> AdvancedInsight:
        plan = business_plan or {}
        signal = ModelSignalExtractor.historical_signal(success_prediction)
        weight = ConfidenceAdjuster.weight_for_historical(signal)
        probability = (
            signal.get("success_probability", 0.5) if signal.get("available") else 0.5
        )

        # Business-information completeness — how much this venture's own plan actually gives the
        # pattern-matching signal to work with, independent of the model's own confidence.
        target_customer = (plan.get("blueprint") or {}).get("target_customer")
        has_target_customer = (
            bool(target_customer) and "not yet" not in target_customer.lower()
        )
        has_budget = bool(
            (plan.get("money_plan") or {}).get("available_capital", {}).get("amount")
        )
        completeness_fraction = (
            sum(
                [has_target_customer, has_budget, bool(plan.get("business_type_label"))]
            )
            / 3
        )

        # ML component (0-70) discounted by confidence weight, plus a business-completeness
        # component (0-30) — the model signal dominates only when it's actually trustworthy.
        ml_points = probability * 70 * weight
        completeness_points = completeness_fraction * 30
        score = _clamp(ml_points + completeness_points)

        # The label always tracks the same final score shown to the founder (never a separate
        # band computed from a different blend) — a headline that contradicts its own number is
        # worse than no headline at all.
        if score >= 65:
            label = "Strong match to useful patterns"
        elif score >= 45:
            label = "Reasonable match to useful patterns"
        elif score >= 25:
            label = "Some match — limited pattern data"
        else:
            label = "Weak match — not enough comparable data yet"

        confidence = "high" if weight >= 0.7 else "medium" if weight >= 0.35 else "low"

        return AdvancedInsight(
            score=score,
            label=label,
            explanation=(
                "Compares your inputs with outcomes of venture-funded companies in a public "
                "Crunchbase export, mostly US. It has not been validated for Indian or "
                "bootstrapped businesses and is not a probability of success for yours; "
                "treat it as a loose supporting signal."
            ),
            confidence=confidence,
            factors=[
                ScoreFactor(
                    "Business information",
                    "Strong"
                    if completeness_fraction >= 0.8
                    else "Medium"
                    if completeness_fraction >= 0.4
                    else "Limited",
                ),
                ScoreFactor("Relevant pattern match", _band(probability)),
                ScoreFactor(
                    "Data confidence",
                    "Medium"
                    if signal.get("is_uncertain")
                    else "Good"
                    if signal.get("available")
                    else "Limited",
                ),
            ],
            interpretation=_historical_pattern_interpretation(
                bool(plan.get("business_type_label")),
                has_target_customer,
                has_budget,
                probability,
            ),
            improve=_historical_pattern_improve(
                bool(plan.get("business_type_label")), has_target_customer, has_budget
            ),
        )

    @staticmethod
    def industry_signal(
        industry_prediction: dict[str, Any] | None, business_plan: dict[str, Any] | None
    ) -> AdvancedInsight:
        plan = business_plan or {}
        signal = ModelSignalExtractor.industry_signal(industry_prediction)
        weight = ConfidenceAdjuster.weight_for_industry(signal)
        raw_confidence = (
            signal.get("confidence", 0.0) if signal.get("available") else 0.0
        )

        # Consistency check: does the venture's own resolved business type (from the separate,
        # keyword-based business_archetype detector) agree the classification landed somewhere
        # real, rather than falling back to an unresolved/general track?
        track_resolved = plan.get("track") not in (None, "general")
        consistency_points = 20 if track_resolved else 5

        score = _clamp(raw_confidence * 80 * (0.5 + 0.5 * weight) + consistency_points)

        # Label always tracks the same final score shown to the founder — see historical_pattern's
        # identical fix above for why label and score must never come from separate blends.
        if score >= 70:
            label = "Clear industry match"
        elif score >= 50:
            label = "Reasonable industry match"
        elif score >= 30:
            label = "Partial industry match"
        else:
            label = "Unclear industry match"

        confidence = "high" if weight >= 0.7 else "medium" if weight >= 0.4 else "low"

        return AdvancedInsight(
            score=score,
            label=label,
            explanation=(
                "This shows how clearly your business matches the detected industry based on "
                "your business details."
            ),
            confidence=confidence,
            factors=[
                ScoreFactor("Industry match", _band(raw_confidence)),
                ScoreFactor("Input clarity", "Good" if track_resolved else "Limited"),
                ScoreFactor(
                    "Model confidence",
                    "Medium"
                    if signal.get("is_uncertain")
                    else "Good"
                    if signal.get("available")
                    else "Limited",
                ),
            ],
            interpretation=_industry_signal_interpretation(
                track_resolved, raw_confidence, bool(signal.get("is_uncertain"))
            ),
            improve=_industry_signal_improve(
                track_resolved, bool(signal.get("is_uncertain"))
            ),
        )


def build_advanced_insights(
    industry_prediction: dict[str, Any] | None,
    success_prediction: dict[str, Any] | None,
    funding_assessment: dict[str, Any] | None,
    business_plan: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Single entry point the API layer calls — returns `None` only when there is genuinely
    nothing yet to score (no business_plan and no model outputs at all, i.e. the run hasn't
    progressed far enough), never a placeholder score."""
    if not any(
        [industry_prediction, success_prediction, funding_assessment, business_plan]
    ):
        return None
    return {
        "funding_readiness": AdvancedInsightScorer.funding_readiness(
            business_plan, funding_assessment
        ).to_dict(),
        "historical_pattern": AdvancedInsightScorer.historical_pattern(
            success_prediction, business_plan
        ).to_dict(),
        "industry_signal": AdvancedInsightScorer.industry_signal(
            industry_prediction, business_plan
        ).to_dict(),
    }
