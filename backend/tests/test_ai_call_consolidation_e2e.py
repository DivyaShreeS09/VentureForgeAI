"""End-to-end proof (real pipeline, mocked provider) that AI Call-Site Consolidation actually
reduces call count in the real graph, not just at the unit level: a full `run_pipeline` run with a
provider configured must make exactly ONE call to `generate_unified_strategic_intelligence` and
ZERO calls to the three original individual methods (generate_mentor_advice/generate_idea_expansion/
generate_strategic_opportunity) it replaces — while the pipeline still produces real, populated
mentor_advice_items / idea_expansion / strategic_opportunity content from that one call.
"""

from __future__ import annotations

from app.ai.schemas import (
    GeneratedIdeaExpansion,
    GeneratedIdeaExpansionItem,
    GeneratedMentorAdvice,
    GeneratedMentorAdviceItem,
    GeneratedStrategicOpportunity,
    GeneratedStrategicOpportunityItem,
    GeneratedUnifiedStrategicIntelligence,
)
from app.analysis.orchestrator import run_pipeline


class _CallCountingUnifiedProvider:
    """A minimal stand-in LLMProvider implementing only the methods relevant to this consolidation
    — any call to a method NOT implemented here raises AttributeError, which every safe wrapper
    (mentor_reviewer/idea_expansion_reviewer/strategic_opportunity_reviewer/ai_orchestration) is
    already required to catch and degrade from, so an unexpected call surfaces as a missing result
    rather than a crash — and this test asserts on `self.calls` directly, which is the real check."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def generate_unified_strategic_intelligence(
        self, mentor_ctx, idea_ctx, strategic_ctx
    ):
        self.calls.append("generate_unified_strategic_intelligence")
        return GeneratedUnifiedStrategicIntelligence(
            mentor_advice=GeneratedMentorAdvice(
                advice=[
                    GeneratedMentorAdviceItem(
                        domain="pricing_rationale",
                        category="inference",
                        text="Anchor pricing to what a typical customer already pays for the closest alternative.",
                    ),
                ]
            ),
            idea_expansion=GeneratedIdeaExpansion(
                feature_ideas=[
                    GeneratedIdeaExpansionItem(
                        title="Add a simple pre-order option",
                        reason="Reduces peak-hour queue time.",
                        confidence_tier="reasonable_hypothesis",
                    ),
                ]
            ),
            strategic_opportunity=GeneratedStrategicOpportunity(
                future_expansion=[
                    GeneratedStrategicOpportunityItem(
                        opportunity="A bottled, longer-shelf-life product line",
                        reason="Extends sales beyond same-day walk-ins.",
                        evidence="No preservation method currently used.",
                        confidence_tier="reasonable_hypothesis",
                        recommended_next_step="Test shelf life with a small batch.",
                    ),
                ]
            ),
        )

    def generate_mentor_advice(self, context):
        self.calls.append("generate_mentor_advice")
        raise AssertionError(
            "generate_mentor_advice must not be called when the unified call succeeds"
        )

    def generate_idea_expansion(self, context):
        self.calls.append("generate_idea_expansion")
        raise AssertionError(
            "generate_idea_expansion must not be called when the unified call succeeds"
        )

    def generate_strategic_opportunity(self, context):
        self.calls.append("generate_strategic_opportunity")
        raise AssertionError(
            "generate_strategic_opportunity must not be called when the unified call succeeds"
        )


def test_full_pipeline_makes_one_unified_call_instead_of_three_separate_ones(
    monkeypatch,
):
    provider = _CallCountingUnifiedProvider()
    monkeypatch.setattr(
        "app.analysis.ai_orchestration.get_llm_provider", lambda: provider
    )

    result = run_pipeline(
        "Chennai Fresh Juice",
        "I want to start a fresh juice shop near a college in Chennai.",
        {"problem_clarity": 1, "traction": 0},
    )

    assert result["status"] == "COMPLETED"
    assert provider.calls == ["generate_unified_strategic_intelligence"]
    assert result["mentor_interpretation"]["mentor_advice_items"][0]["text"].startswith(
        "Anchor pricing"
    )
    assert any(
        item["title"] == "Add a simple pre-order option"
        for item in result["idea_expansion"]["feature_ideas"]
    )
    assert any(
        item["opportunity"] == "A bottled, longer-shelf-life product line"
        for item in result["strategic_opportunity"]["future_expansion"]
    )


def test_unified_failure_preserves_deterministic_analysis_without_request_fanout(
    monkeypatch,
):
    from app.ai.base import LLMUnavailable

    calls = {"unified": 0, "individual": 0}

    class UnavailableProvider:
        def generate_unified_strategic_intelligence(self, *args):
            calls["unified"] += 1
            raise LLMUnavailable("local inference unavailable")

        def individual(self, *args):
            calls["individual"] += 1
            raise AssertionError("A failed combined review must not fan out")

        generate_mentor_advice = individual
        generate_idea_expansion = individual
        generate_strategic_opportunity = individual

    provider = UnavailableProvider()
    for module in (
        "ai_orchestration",
        "mentor_reviewer",
        "idea_expansion_reviewer",
        "strategic_opportunity_reviewer",
    ):
        monkeypatch.setattr(f"app.analysis.{module}.get_llm_provider", lambda: provider)
    result = run_pipeline(
        "Chennai Fresh Juice",
        "A fresh juice shop near a Chennai college.",
        {"problem_clarity": 1},
    )
    assert result["status"] == "COMPLETED"
    assert result["mentor_interpretation"]["mentor_advice_items"] == []
    assert result["idea_expansion"]["source"] == "deterministic"
    assert result["strategic_opportunity"]["source"] == "deterministic"
    assert calls == {"unified": 1, "individual": 0}
