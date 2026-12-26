from app.ai.ollama_provider import OllamaProvider

"""The central venture-understanding call.

CI never requires a live model or key — every provider call here is mocked at the httpx
layer, matching the existing convention (see tests/test_mentor_reviewer.py). Covers: the provider
protocol wiring (primary/Ollama/Fallback/Cached), the one-repair-attempt-on-validation-failure
behavior, the generic-placeholder rejection, the "never raises, None on any failure" contract, and
that a real, validated profile actually changes `build_business_plan`'s visible output.
"""

import httpx
import pytest
from app.ai.schemas import GeneratedVentureProfile, VentureProfileContext
from app.analysis.business_plan import build_business_plan
from app.analysis.venture_profile import (
    build_venture_profile_context,
    build_venture_profile_safely,
    invented,
)
from app.ml.business_archetype import detect_business_archetype
from pydantic import ValidationError


def _fake_response(json_body: dict) -> httpx.Response:
    request = httpx.Request("POST", "https://example.invalid")
    return httpx.Response(
        200,
        json={"response": __import__("json").dumps(json_body)},
        request=request,
    )


_VALID_PAYLOAD = {
    "executive_abstract": (
        "CampusFresh is a fresh juice stall for college students near a Chennai campus, built "
        "around fast, affordable single-serve drinks — whether students will pay daily instead of "
        "buying from existing stalls nearby is still unproven."
    ),
    "who_its_for": "College students walking past the stall between classes.",
    "problem_solved": "Fast, affordable, fresh juice near campus without a long wait.",
    "strongest_opportunity": "High foot traffic right outside a campus gate at low rent.",
    "biggest_uncertainty": "Whether students will pay daily instead of skipping this expense.",
    "personalized_first_action": "Set up a one-day trial stall outside the main campus gate and track how many students actually buy.",
    "procurement_items": [
        "A 750W mixer/grinder",
        "Digital weighing scale",
        "Insulated cooler box",
    ],
}


class _FailingProvider:
    def generate_venture_profile(self, context):
        from app.ai.base import LLMUnavailable

        raise LLMUnavailable("no provider reachable")


def test_no_provider_configured_returns_none(monkeypatch):
    monkeypatch.setattr("app.analysis.venture_profile.get_llm_provider", lambda: None)
    context = VentureProfileContext(
        startup_name="X", startup_description="A juice stall."
    )
    assert build_venture_profile_safely(context) is None


def test_provider_failure_returns_none_never_raises(monkeypatch):
    monkeypatch.setattr(
        "app.analysis.venture_profile.get_llm_provider", lambda: _FailingProvider()
    )
    monkeypatch.setattr(
        "app.ai.optional_call.is_resolved_ollama_known_unhealthy",
        lambda p: False,
    )
    context = VentureProfileContext(
        startup_name="X", startup_description="A juice stall."
    )
    assert build_venture_profile_safely(context) is None


def test_valid_provider_response_produces_a_profile_tagged_as_llm_sourced(monkeypatch):
    response = _fake_response(_VALID_PAYLOAD)
    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", lambda *a, **k: response)
    provider = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen3:8b")
    monkeypatch.setattr(
        "app.analysis.venture_profile.get_llm_provider", lambda: provider
    )
    monkeypatch.setattr(
        "app.ai.optional_call.is_resolved_ollama_known_unhealthy",
        lambda p: False,
    )

    context = build_venture_profile_context(
        startup_name="CampusFresh",
        startup_description="A fresh juice stall for college students near a Chennai campus.",
        business_archetype={
            "label": "Restaurant / Food & Beverage",
            "question_track": "physical_local",
        },
        market_evidence={
            "available_capital_amount": 50000,
            "customer_type": "college students",
            "geography": "My city",
        },
    )
    profile = build_venture_profile_safely(context)
    assert profile is not None
    assert profile["source"] == "llm"
    assert profile["executive_abstract"] == _VALID_PAYLOAD["executive_abstract"]
    assert profile["procurement_items"] == _VALID_PAYLOAD["procurement_items"]


def test_generic_placeholder_abstract_is_rejected_by_schema_validation():
    generic_payload = dict(
        _VALID_PAYLOAD,
        executive_abstract="Necessary supplies and basic equipment are required for this business.",
    )
    with pytest.raises(ValidationError):
        GeneratedVentureProfile.model_validate(generic_payload)


def test_generic_placeholder_procurement_items_are_silently_dropped_not_rendered():
    payload = dict(
        _VALID_PAYLOAD,
        procurement_items=["Core equipment", "Marketing tools", "A 750W mixer/grinder"],
    )
    profile = GeneratedVentureProfile.model_validate(payload)
    # The two generic items are dropped; the one genuinely concrete item survives.
    assert profile.procurement_items == ["A 750W mixer/grinder"]


def test_first_response_failing_validation_triggers_exactly_one_repair_attempt(
    monkeypatch,
):
    bad_response = _fake_response(
        {"executive_abstract": "core equipment and necessary supplies"}
    )
    good_response = _fake_response(_VALID_PAYLOAD)
    responses = iter([bad_response, good_response])
    monkeypatch.setattr(
        "app.ai.ollama_provider.httpx.post", lambda *a, **k: next(responses)
    )
    provider = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen3:8b")

    context = VentureProfileContext(
        startup_name="CampusFresh", startup_description="A juice stall."
    )
    profile = provider.generate_venture_profile(context)
    assert profile.executive_abstract == _VALID_PAYLOAD["executive_abstract"]


def test_repeated_validation_failure_raises_llm_unavailable_after_one_repair_attempt(
    monkeypatch,
):
    from app.ai.base import LLMUnavailable

    bad_response = _fake_response({"executive_abstract": "core equipment"})
    monkeypatch.setattr(
        "app.ai.ollama_provider.httpx.post", lambda *a, **k: bad_response
    )
    provider = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen3:8b")
    context = VentureProfileContext(
        startup_name="CampusFresh", startup_description="A juice stall."
    )
    with pytest.raises(LLMUnavailable):
        provider.generate_venture_profile(context)


def test_valid_venture_profile_changes_business_plan_visible_output():
    description = "A fresh juice stall for college students near a Chennai campus."
    archetype = detect_business_archetype(description, "college students")
    market_evidence = {
        "available_capital_amount": 50000,
        "available_capital_currency": "INR",
        "customer_type": "college students",
        "startup_stage": "idea",
        "geography": "My city",
    }
    common = dict(
        business_archetype=archetype,
        market_evidence=market_evidence,
        revenue_assumptions={},
        startup_description=description,
        startup_name="CampusFresh",
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )

    deterministic_only = build_business_plan(**common, venture_profile=None)
    llm_profile = dict(_VALID_PAYLOAD, source="llm")
    with_llm = build_business_plan(**common, venture_profile=llm_profile)

    assert with_llm["short_verdict"]["headline"] == _VALID_PAYLOAD["executive_abstract"]
    assert (
        with_llm["short_verdict"]["headline"]
        != deterministic_only["short_verdict"]["headline"]
    )
    assert (
        with_llm["do_this_first"][0]["action"]
        == _VALID_PAYLOAD["personalized_first_action"]
    )
    for item in _VALID_PAYLOAD["procurement_items"]:
        assert item in with_llm["what_you_need"]["to_buy"]
    assert with_llm["venture_reasoning_source"] == "llm"
    assert deterministic_only["venture_reasoning_source"] == "deterministic"


@pytest.fixture(autouse=True)
def _local_provider_available(monkeypatch):
    """Review unit tests isolate generation from the separately tested health probe."""
    monkeypatch.setattr(
        "app.ai.ollama_provider.OllamaProvider.is_healthy", lambda self: True
    )


def test_figures_places_and_trends_the_founder_never_gave_are_left_out():
    given = "A café in Coimbatore with a budget of ₹9,00,000 for 40 seats"
    assert invented("Offer ₹100 discounts to visitors", given)
    assert invented("Try 10 clinics in Mumbai", given)
    assert invented("India's growing eco-conscious market helps", given)
    assert invented("About 30% of people would come", given)
    assert not invented("Ask 10 people outside the café in Coimbatore", given)
    assert not invented("The ₹9,00,000 budget covers a small fit-out", given)
    assert not invented("If remote workers stay long, coffee could sell again", given)
