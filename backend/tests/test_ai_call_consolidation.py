"""AI Call-Site Consolidation — proves the actual behavior the master rebuild demanded:

- A single successful `generate_unified_strategic_intelligence` call replaces what used to be
  three separate `generate_mentor_advice` / `generate_idea_expansion` / `generate_strategic_
  opportunity` calls (see app.analysis.nodes.mentor_synthesis_node).
- If the unified call fails for ANY reason, every one of the three original call sites still
  works exactly as before this consolidation (each independently calls its own provider method)
  — a bad day for the unified call is never worse than the pre-consolidation architecture.
- The existing, already-audited safety filters (mentor_reviewer._safe_advice_items, idea_expansion
  merge, strategic_opportunity merge) still run unchanged against a prefetched sub-object.
"""

from __future__ import annotations

import pytest
from app.ai import factory
from app.ai.base import LLMUnavailable
from app.ai.schemas import (
    GeneratedIdeaExpansion,
    GeneratedMentorAdvice,
    GeneratedMentorAdviceItem,
    GeneratedStrategicOpportunity,
    GeneratedUnifiedStrategicIntelligence,
)
from app.analysis.ai_orchestration import fetch_unified_intelligence_safely
from app.analysis.idea_expansion_reviewer import (
    build_idea_expansion_context,
    generate_idea_expansion_safely,
)
from app.analysis.mentor_reviewer import build_mentor_context, review_mentor_safely
from app.analysis.strategic_opportunity_reviewer import (
    build_strategic_opportunity_context,
    generate_strategic_opportunity_safely,
)


@pytest.fixture(autouse=True)
def _clear_provider_cache():
    factory.get_llm_provider.cache_clear()
    yield
    if hasattr(factory.get_llm_provider, "cache_clear"):
        factory.get_llm_provider.cache_clear()


def _baseline() -> dict:
    return {
        "venture_positioning": "Restaurant / Food & Beverage",
        "strengths": ["Low startup cost"],
        "real_weaknesses": ["No confirmed demand yet"],
        "mentor_verdict": {"readiness_level": "idea"},
        "customer_and_market": "College students",
        "business_model": "Direct sales",
        "competitor_landscape": "A few tea stalls nearby",
        "revenue_scenarios": "Unknown until pilot",
        "mvp_recommendation": {
            "single_core_problem": "Affordable fresh juice near campus",
            "minimum_workflow": "Set up a stall",
            "success_metric": "Repeat customers",
            "pilot_environment": "College gate",
        },
        "idea_understanding": {"summary": "Fresh juice shop near a college"},
        "feature_gap_analysis": {},
        "founder_guidance_items": [],
    }


def _mentor_context():
    return build_mentor_context(
        "Chennai Fresh Juice", "A fresh juice shop near a college.", _baseline()
    )


def _idea_context():
    return build_idea_expansion_context(
        "Chennai Fresh Juice",
        "A fresh juice shop near a college.",
        {},
        {},
        {},
        "idea",
    )


def _strategic_context():
    return build_strategic_opportunity_context(
        "Chennai Fresh Juice",
        "A fresh juice shop near a college.",
        {},
        None,
        None,
        None,
        {},
        "idea",
    )


def test_fetch_unified_intelligence_returns_none_without_a_configured_provider():
    assert (
        fetch_unified_intelligence_safely(
            _mentor_context(), _idea_context(), _strategic_context()
        )
        is None
    )


def test_fetch_unified_intelligence_returns_none_when_provider_raises_llm_unavailable(
    monkeypatch,
):
    class _FailingProvider:
        def generate_unified_strategic_intelligence(self, *a, **k):
            raise LLMUnavailable("simulated outage")

    monkeypatch.setattr(
        "app.analysis.ai_orchestration.get_llm_provider", lambda: _FailingProvider()
    )
    assert (
        fetch_unified_intelligence_safely(
            _mentor_context(), _idea_context(), _strategic_context()
        )
        is None
    )


def test_fetch_unified_intelligence_returns_validated_object_on_success(monkeypatch):
    expected = GeneratedUnifiedStrategicIntelligence(
        mentor_advice=GeneratedMentorAdvice(
            advice=[
                GeneratedMentorAdviceItem(
                    domain="pricing_rationale",
                    category="inference",
                    text="Price near ₹40 to match student budgets.",
                )
            ]
        ),
    )

    class _WorkingProvider:
        def generate_unified_strategic_intelligence(
            self, mentor_ctx, idea_ctx, strategic_ctx
        ):
            assert mentor_ctx.startup_name == "Chennai Fresh Juice"
            return expected

    monkeypatch.setattr(
        "app.analysis.ai_orchestration.get_llm_provider", lambda: _WorkingProvider()
    )
    result = fetch_unified_intelligence_safely(
        _mentor_context(), _idea_context(), _strategic_context()
    )
    assert result is expected
    assert (
        result.mentor_advice.advice[0].text
        == "Price near ₹40 to match student budgets."
    )


def test_a_malformed_single_section_does_not_discard_the_other_two_sections():
    """A response with a broken idea_expansion section still yields usable mentor_advice/
    strategic_opportunity — matching this codebase's 'one bad item drops only that item' philosophy
    one level up, at the section level."""
    parsed = GeneratedUnifiedStrategicIntelligence.model_validate(
        {
            "mentor_advice": {
                "advice": [
                    {
                        "domain": "pricing_rationale",
                        "category": "inference",
                        "text": "Keep pricing simple.",
                    }
                ]
            },
            "idea_expansion": "not a dict at all",
            "strategic_opportunity": {"adjacent_opportunities": []},
        }
    )
    assert len(parsed.mentor_advice.advice) == 1
    assert parsed.idea_expansion.feature_ideas == []
    assert parsed.strategic_opportunity.adjacent_opportunities == []


def test_review_mentor_safely_uses_prefetched_advice_without_calling_the_provider(
    monkeypatch,
):
    """When a prefetched GeneratedMentorAdvice is supplied, review_mentor_safely must not touch
    get_llm_provider() at all — proving the consolidated path really does skip the second call."""

    def _explode():
        raise AssertionError(
            "get_llm_provider() must not be called when a prefetched result is supplied"
        )

    monkeypatch.setattr("app.analysis.mentor_reviewer.get_llm_provider", _explode)
    baseline = _baseline()
    prefetched = GeneratedMentorAdvice(
        advice=[
            GeneratedMentorAdviceItem(
                domain="pricing_rationale",
                category="inference",
                text="Keep pricing simple for students.",
            )
        ]
    )
    result = review_mentor_safely(
        _mentor_context(),
        baseline,
        "Chennai Fresh Juice",
        "A fresh juice shop.",
        prefetched=prefetched,
    )
    assert (
        result["mentor_advice_items"][0]["text"] == "Keep pricing simple for students."
    )


def test_generate_idea_expansion_safely_uses_prefetched_result_without_calling_the_provider(
    monkeypatch,
):
    def _explode():
        raise AssertionError(
            "get_llm_provider() must not be called when a prefetched result is supplied"
        )

    monkeypatch.setattr(
        "app.analysis.idea_expansion_reviewer.get_llm_provider", _explode
    )
    baseline = {"feature_ideas": []}
    prefetched = GeneratedIdeaExpansion(
        feature_ideas=[
            {
                "title": "Add pre-order slots",
                "reason": "Reduces queue time at peak hours.",
                "confidence_tier": "reasonable_hypothesis",
            }
        ]
    )
    result = generate_idea_expansion_safely(
        _idea_context(), baseline, prefetched=prefetched
    )
    assert any(
        item["title"] == "Add pre-order slots" for item in result["feature_ideas"]
    )


def test_generate_strategic_opportunity_safely_uses_prefetched_result_without_calling_the_provider(
    monkeypatch,
):
    def _explode():
        raise AssertionError(
            "get_llm_provider() must not be called when a prefetched result is supplied"
        )

    monkeypatch.setattr(
        "app.analysis.strategic_opportunity_reviewer.get_llm_provider", _explode
    )
    baseline = {
        "adjacent_opportunities": [],
        "future_expansion": [],
        "strategic_risks": [],
    }
    prefetched = GeneratedStrategicOpportunity(
        future_expansion=[
            {
                "opportunity": "Bottled cold-pressed juice line",
                "reason": "Extends shelf life beyond same-day sales.",
                "evidence": "No current preservation method used.",
                "confidence_tier": "reasonable_hypothesis",
                "recommended_next_step": "Test shelf life with a small batch.",
            }
        ]
    )
    result = generate_strategic_opportunity_safely(
        _strategic_context(), baseline, prefetched=prefetched
    )
    assert any(
        item["opportunity"] == "Bottled cold-pressed juice line"
        for item in result["future_expansion"]
    )
