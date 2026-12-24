"""Tests for the optional, provider-neutral LLM narrative layer (backend/app/ai/).

These never make a real network call — Generated is mocked throughout. The one thing every test
here proves collectively: the deterministic pipeline works identically whether or not an LLM is
configured, and every LLM failure mode degrades to None rather than raising.
"""

import httpx
import pytest
from app.ai import factory
from app.ai.schemas import MentorContext, NarrativeContext, NarrativeEnhancement


@pytest.fixture(autouse=True)
def _clear_provider_cache():
    factory.get_llm_provider.cache_clear()
    yield
    factory.get_llm_provider.cache_clear()


def _context() -> NarrativeContext:
    return NarrativeContext(
        startup_name="Nova Health",
        startup_description="A telehealth platform for chronic care follow-up.",
        predicted_industry="healthcare",
        industry_confidence=0.9,
        industry_is_uncertain=False,
        funding_score=45,
        funding_level="developing",
        strengths=["Problem Clarity: Specific, well-defined problem"],
        weaknesses=[],
        missing_evidence=["Traction"],
    )


def _fake_response(json_body: dict) -> httpx.Response:
    request = httpx.Request("POST", "https://example.invalid")
    return httpx.Response(200, json=json_body, request=request)


def test_narrative_enhancement_bounds_oversized_lists():
    payload = {
        "executive_summary": "x" * 10,
        "strategic_observations": [f"item {i}" for i in range(20)],
        "strengths": [],
        "weaknesses": [],
        "recommendations": [],
    }
    result = NarrativeEnhancement.model_validate(payload)
    assert len(result.strategic_observations) <= 6


def test_judge_node_never_calls_an_llm_provider_for_the_unrendered_narrative_field(
    monkeypatch,
):
    """Generated-quota audit (Generated-deployment-vs-tests pass): `judge_summary.llm_narrative` was
    confirmed unrendered by any frontend component (the only match for it in frontend/src is its
    type declaration, never read by a `.tsx` component) — so `_judge_node` now sets it to `None`
    unconditionally, without ever resolving or calling a provider at all. A real-looking Generated key
    plus hybrid mode is configured here specifically to prove this: if `_judge_node` still resolved
    a provider the way it used to, this test's global network guard (tests/conftest.py) would fail
    it the moment any code tried an actual HTTP call."""
    from app.analysis import orchestrator
    from app.core.config import settings

    monkeypatch.setattr(settings, "ai_reasoning_mode", "hybrid")
    monkeypatch.setattr(settings, "disable_external_ai", False)

    # `_judge_node` isn't exported, but it's a plain module-level function — call it directly with
    # the minimal state judge_agent.synthesize needs to succeed.
    result = orchestrator._judge_node(
        {
            "startup_name": "Nova",
            "startup_description": "desc",
            "industry_prediction": {
                "predicted_industry": "healthcare",
                "confidence": 0.9,
                "is_uncertain": False,
            },
            "funding_assessment": {"overall_score": 45, "level": "developing"},
            "evidence_check": {},
        }
    )

    assert result["judge_summary"]["llm_narrative"] is None


def test_narrative_prompt_carries_venture_grounding_facts():
    """The executive narrative was the last Generated call site missing India/business
    -type/budget/stage grounding entirely. Prove the prompt actually states these facts."""
    from app.ai.guardrails import build_prompt

    context = NarrativeContext(
        startup_name="Chennai Fresh Juice",
        startup_description="A single-location fresh juice shop near a college in Chennai.",
        predicted_industry="food_beverage",
        industry_confidence=0.8,
        industry_is_uncertain=False,
        funding_score=30,
        funding_level="early",
        business_archetype_label="Food & Beverage (physical, local)",
        business_track="physical_local",
        location_context="Chennai, Tamil Nadu",
        budget_amount=50000,
        stage="idea",
    )
    prompt = build_prompt(context)

    assert "India" in prompt
    assert "INR" in prompt
    assert "Chennai" in prompt
    assert "50,000" in prompt or "50000" in prompt
    assert "saas" in prompt.lower()  # present as a forbidden term in the do_not block


def test_narrative_prompts_are_not_interchangeable_across_five_unrelated_ventures():
    """Build the real prompt (not a mocked Generated response — Generated's actual
    output can't be forced deterministic without a live call) for 5 ventures explicitly named in
    the specification and prove each carries genuinely distinguishing facts. If these prompts
    converged, Generated would have no way to produce anything but an interchangeable narrative no
    matter how good its own reasoning is — this is the actual lever that prevents that."""
    from app.ai.guardrails import build_prompt

    ventures = {
        "juice": NarrativeContext(
            startup_name="Chennai Fresh Juice",
            startup_description="A fresh juice shop near a college in Chennai.",
            predicted_industry="food_beverage",
            industry_confidence=0.8,
            industry_is_uncertain=False,
            funding_score=10,
            funding_level="early",
            business_archetype_label="Food & Beverage (physical, local)",
            business_track="physical_local",
            location_context="Chennai, Tamil Nadu",
            budget_amount=50000,
            stage="idea",
            customer_context="College students",
            top_risk="No confirmed repeat demand yet",
        ),
        "studymate": NarrativeContext(
            startup_name="StudyMate AI",
            startup_description="An AI study assistant for engineering students.",
            predicted_industry="education",
            industry_confidence=0.8,
            industry_is_uncertain=False,
            funding_score=10,
            funding_level="early",
            business_archetype_label="Education (digital)",
            business_track="digital",
            location_context="Bengaluru, Karnataka",
            budget_amount=300000,
            stage="idea",
            customer_context="Engineering students",
            top_risk="No working prototype tested with real users",
        ),
        "tutoring": NarrativeContext(
            startup_name="Home Tutor Connect",
            startup_description="A home and online tutoring service.",
            predicted_industry="education",
            industry_confidence=0.7,
            industry_is_uncertain=False,
            funding_score=25,
            funding_level="early",
            business_archetype_label="Professional Service",
            business_track="service",
            location_context="Hyderabad, Telangana",
            budget_amount=30000,
            stage="early_customers",
            customer_context="Students needing help with school subjects",
            top_risk="No repeatable acquisition channel yet",
        ),
        "clothing": NarrativeContext(
            startup_name="Affordable Fashion Co",
            startup_description="An online clothing brand selling affordable fashion.",
            predicted_industry="retail_ecommerce",
            industry_confidence=0.7,
            industry_is_uncertain=False,
            funding_score=8,
            funding_level="early",
            business_archetype_label="Retail / E-commerce",
            business_track="ecommerce",
            location_context="Mumbai, Maharashtra",
            budget_amount=100000,
            stage="idea",
            customer_context="Young urban shoppers",
            top_risk="Unproven demand for the specific product line",
        ),
        "juice_growing": NarrativeContext(
            startup_name="Chennai Fresh Juice",
            startup_description="An operating juice shop with repeat customers.",
            predicted_industry="food_beverage",
            industry_confidence=0.8,
            industry_is_uncertain=False,
            funding_score=80,
            funding_level="ready",
            business_archetype_label="Food & Beverage (physical, local)",
            business_track="physical_local",
            location_context="Chennai, Tamil Nadu",
            budget_amount=150000,
            stage="growing",
            customer_context="College students, repeat customers",
            top_risk="Team completeness gap",
        ),
    }
    prompts = {key: build_prompt(ctx) for key, ctx in ventures.items()}

    for key, ctx in ventures.items():
        prompt = prompts[key]
        assert ctx.startup_name in prompt
        assert ctx.customer_context in prompt
        assert ctx.top_risk in prompt
        assert ctx.stage in prompt

    # Same business (juice, idea vs. growing) must still produce a materially different prompt —
    # different stage/budget/risk/funding facts, not the same context replayed.
    assert prompts["juice"] != prompts["juice_growing"]
    assert "idea" in prompts["juice"] and "growing" in prompts["juice_growing"]


# --- search-grounded market context (mocked HTTP only — see market_grounding.py) --------


def test_mentor_prompt_carries_the_success_predictor_reliability_signal():
    """Competition-sprint gap fix: the Success Predictor already computes a founder-safe
    reliability sentence (pattern_signal_sentence) but it never reached the Generated/Ollama mentor
    prompt, so the model reasoned about funding readiness with no idea how reliable the historical
    comparison actually was. Prove the sentence now appears verbatim in the built prompt."""
    from app.ai.guardrails import build_mentor_prompt

    context = MentorContext(
        startup_name="Chennai Fresh Juice",
        startup_description="A single-location fresh juice shop near a college in Chennai.",
        venture_positioning_text="Food & Beverage, physical local retail.",
        funding_level="early",
        customer_and_market_facts="College students nearby.",
        business_model_facts="Single-location retail.",
        competitor_landscape_facts="A few local juice stalls.",
        revenue_scenarios_facts="Conservative/base/optimistic scenarios computed.",
        mvp_single_core_problem_facts="Affordable fresh juice near campus.",
        mvp_minimum_workflow_facts="Walk-up counter service.",
        mvp_success_metric_facts="Repeat weekday customers.",
        mvp_pilot_environment_facts="A single kiosk near the college gate.",
        idea_understanding_facts={},
        success_predictor_signal=(
            "Not enough information was supplied to compare this idea reliably against historical "
            "company patterns yet."
        ),
    )
    prompt = build_mentor_prompt(context)
    assert (
        "Not enough information was supplied to compare this idea reliably against historical "
        "company patterns yet."
    ) in prompt


def test_mentor_prompt_carries_the_strategic_question_so_ai_advice_answers_the_same_question_as_the_rest_of_the_page():
    """Every founder-facing section (risks, do_this_first, roadmap,
    growth) already implicitly answers one derived strategic question (see
    app.analysis.business_plan._build_strategic_question). Generated/Ollama must see the same sentence
    so its advice reasons toward the same question instead of inventing its own framing."""
    from app.ai.guardrails import build_mentor_prompt

    context = MentorContext(
        startup_name="Chennai Fresh Juice",
        startup_description="A single-location fresh juice shop near a college in Chennai.",
        venture_positioning_text="Food & Beverage, physical local retail.",
        funding_level="early",
        customer_and_market_facts="College students nearby.",
        business_model_facts="Single-location retail.",
        competitor_landscape_facts="A few local juice stalls.",
        revenue_scenarios_facts="Conservative/base/optimistic scenarios computed.",
        mvp_single_core_problem_facts="Affordable fresh juice near campus.",
        mvp_minimum_workflow_facts="Walk-up counter service.",
        mvp_success_metric_facts="Repeat weekday customers.",
        mvp_pilot_environment_facts="A single kiosk near the college gate.",
        idea_understanding_facts={},
        strategic_question="Will enough people actually pay for this at this location, at a price that covers your real daily costs?",
    )
    prompt = build_mentor_prompt(context)
    assert "Will enough people actually pay for this at this location" in prompt
