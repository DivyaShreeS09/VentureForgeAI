"""Tests for the Advanced Insight calibration layer (app.services.advanced_insight_scoring).

Focus: the score must never be a raw model probability, must never be hardcoded/random, must
change meaningfully with the venture's own inputs, and confidence must genuinely track how much
the underlying signal can be trusted.
"""

from app.services.advanced_insight_scoring import (
    AdvancedInsightScorer,
    ConfidenceAdjuster,
    ModelSignalExtractor,
    build_advanced_insights,
)


def _plan(**overrides):
    base = {
        "current_stage_label": "Idea",
        "track": "physical_local",
        "business_type_label": "Restaurant / Food & Beverage",
        "money_plan": {
            "available_capital": {"amount": 50000},
            "budget_allocation": {"available": True},
            "launch_feasibility": "lean_pilot_recommended",
        },
        "blueprint": {"target_customer": "College students near campus"},
        "risks": [],
    }
    base.update(overrides)
    return base


def test_funding_readiness_is_never_zero_for_a_reasonable_idea_stage_venture_with_a_stated_budget():
    insight = AdvancedInsightScorer.funding_readiness(
        _plan(), funding_assessment={"overall_score": 0, "missing_evidence": []}
    )
    assert insight.score > 0
    assert 0 <= insight.score <= 100


def test_funding_readiness_distinguishes_a_lean_business_from_a_capital_heavy_one_at_the_same_budget():
    """Section 1's exact example: a small bakery is easier to start than a capital-heavy
    manufacturing venture at the same stated budget — the score must reflect that via budget fit,
    not treat every ₹50,000 venture identically."""
    lean = AdvancedInsightScorer.funding_readiness(
        _plan(
            money_plan={
                "available_capital": {"amount": 50000},
                "budget_allocation": {"available": True},
                "launch_feasibility": "enough_info",
            }
        ),
        funding_assessment=None,
    )
    capital_heavy = AdvancedInsightScorer.funding_readiness(
        _plan(
            money_plan={
                "available_capital": {"amount": 50000},
                "budget_allocation": {"available": True},
                "launch_feasibility": "needs_more_cost_info",
            }
        ),
        funding_assessment=None,
    )
    assert lean.score > capital_heavy.score


def test_funding_readiness_rewards_more_advanced_stage():
    idea = AdvancedInsightScorer.funding_readiness(
        _plan(current_stage_label="Idea"), funding_assessment=None
    )
    growing = AdvancedInsightScorer.funding_readiness(
        _plan(current_stage_label="Growing"), funding_assessment=None
    )
    assert growing.score > idea.score


def test_historical_pattern_score_is_not_the_raw_probability():
    """The calibrated score must differ from a bare success_probability*100 — it's a blend, not a
    pass-through of the raw model number."""
    success_prediction = {
        "success_probability": 0.5,
        "is_uncertain": False,
        "missing_features": [],
    }
    insight = AdvancedInsightScorer.historical_pattern(success_prediction, _plan())
    assert insight.score != 50


def test_historical_pattern_confidence_drops_when_the_model_itself_is_uncertain():
    certain = AdvancedInsightScorer.historical_pattern(
        {"success_probability": 0.7, "is_uncertain": False, "missing_features": []},
        _plan(),
    )
    uncertain = AdvancedInsightScorer.historical_pattern(
        {
            "success_probability": 0.7,
            "is_uncertain": True,
            "missing_features": ["a", "b", "c"],
        },
        _plan(),
    )
    assert uncertain.score < certain.score
    assert uncertain.confidence in ("low", "medium")


def test_historical_pattern_label_never_contradicts_its_own_score():
    """A regression guard for a real bug found during implementation: the label used to be
    computed from a different blend than the score, so a mid-range score could be headlined
    'Weak match' — the label must always track the same number shown to the founder."""
    for probability in (0.1, 0.3, 0.5, 0.7, 0.9):
        for is_uncertain in (True, False):
            insight = AdvancedInsightScorer.historical_pattern(
                {
                    "success_probability": probability,
                    "is_uncertain": is_uncertain,
                    "missing_features": [],
                },
                _plan(),
            )
            if insight.score >= 65:
                assert "Strong" in insight.label
            elif insight.score < 25:
                assert "Weak" in insight.label


def test_industry_signal_reduces_confidence_when_classifier_itself_is_uncertain():
    confident = AdvancedInsightScorer.industry_signal(
        {"confidence": 0.85, "is_uncertain": False, "alternatives": []}, _plan()
    )
    uncertain = AdvancedInsightScorer.industry_signal(
        {"confidence": 0.85, "is_uncertain": True, "alternatives": ["a", "b", "c"]},
        _plan(),
    )
    assert uncertain.score < confident.score


def test_industry_signal_never_claims_perfect_certainty_language():
    insight = AdvancedInsightScorer.industry_signal(
        {"confidence": 0.99, "is_uncertain": False, "alternatives": []}, _plan()
    )
    for forbidden in ("guarantee", "100%", "certain", "always correct"):
        assert forbidden not in insight.explanation.lower()
        assert forbidden not in insight.label.lower()


def test_no_score_ever_uses_forbidden_technical_jargon_in_founder_facing_text():
    plan = _plan()
    for insight in (
        AdvancedInsightScorer.funding_readiness(
            plan, {"overall_score": 40, "missing_evidence": []}
        ),
        AdvancedInsightScorer.historical_pattern(
            {"success_probability": 0.5, "is_uncertain": False, "missing_features": []},
            plan,
        ),
        AdvancedInsightScorer.industry_signal(
            {"confidence": 0.6, "is_uncertain": False, "alternatives": []}, plan
        ),
    ):
        text = (
            insight.explanation
            + insight.label
            + " ".join(f.value for f in insight.factors)
        ).lower()
        for forbidden in (
            "tf-idf",
            "histgradientboosting",
            "coefficient",
            "feature vector",
            "calibration",
        ):
            assert forbidden not in text


def test_build_advanced_insights_returns_none_when_nothing_has_been_computed_yet():
    assert build_advanced_insights(None, None, None, None) is None


def test_build_advanced_insights_changes_meaningfully_between_two_different_ventures():
    a = build_advanced_insights(
        {"confidence": 0.4, "is_uncertain": True, "alternatives": ["x", "y", "z"]},
        {
            "success_probability": 0.3,
            "is_uncertain": True,
            "missing_features": ["a", "b"],
        },
        {"overall_score": 10, "missing_evidence": ["traction", "team"]},
        _plan(
            current_stage_label="Idea",
            money_plan={
                "available_capital": {"amount": None},
                "budget_allocation": {"available": False},
                "launch_feasibility": "needs_more_cost_info",
            },
            risks=[{"risk": "x"}, {"risk": "y"}, {"risk": "z"}],
        ),
    )
    b = build_advanced_insights(
        {"confidence": 0.9, "is_uncertain": False, "alternatives": []},
        {"success_probability": 0.8, "is_uncertain": False, "missing_features": []},
        {"overall_score": 80, "missing_evidence": []},
        _plan(
            current_stage_label="Growing",
            money_plan={
                "available_capital": {"amount": 500000},
                "budget_allocation": {"available": True},
                "launch_feasibility": "enough_info",
            },
            risks=[],
        ),
    )
    assert a["funding_readiness"]["score"] < b["funding_readiness"]["score"]
    assert a["historical_pattern"]["score"] < b["historical_pattern"]["score"]
    assert a["industry_signal"]["score"] < b["industry_signal"]["score"]


def test_model_signal_extractor_reads_raw_fields_without_recomputing():
    signal = ModelSignalExtractor.industry_signal(
        {"confidence": 0.55, "is_uncertain": True, "alternatives": ["a"]}
    )
    assert signal == {
        "available": True,
        "confidence": 0.55,
        "is_uncertain": True,
        "alternatives_count": 1,
    }


def test_interpretation_and_improve_are_venture_specific_not_a_repeated_generic_sentence():
    """Advanced Insights must not feel generic — the interpretation/improve text must
    change with this venture's own factors, not repeat the same sentence for every venture."""
    no_budget_plan = _plan(
        money_plan={
            "available_capital": {"amount": None},
            "budget_allocation": {"available": False},
            "launch_feasibility": "needs_more_cost_info",
        }
    )
    good_budget_plan = _plan(
        money_plan={
            "available_capital": {"amount": 500000},
            "budget_allocation": {"available": True},
            "launch_feasibility": "enough_info",
        }
    )
    a = AdvancedInsightScorer.funding_readiness(no_budget_plan, funding_assessment=None)
    b = AdvancedInsightScorer.funding_readiness(
        good_budget_plan, funding_assessment=None
    )
    assert a.interpretation != b.interpretation
    assert a.improve != b.improve
    assert len(a.interpretation) > 15
    assert len(a.improve) > 10


def test_confidence_adjuster_never_increases_weight_above_one():
    weight = ConfidenceAdjuster.weight_for_industry(
        {
            "available": True,
            "confidence": 1.0,
            "is_uncertain": False,
            "alternatives_count": 0,
        }
    )
    assert weight <= 1.0
