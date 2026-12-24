"""Generated Idea Expansion reviewer safety tests. CI never requires a live Generated key —
every provider call here is mocked at the httpx layer, exactly like test_mentor_reviewer.py.
"""

import json

import httpx
import pytest
from app.ai import factory
from app.ai.base import LLMUnavailable
from app.ai.ollama_provider import OllamaProvider
from app.ai.schemas import GeneratedIdeaExpansion
from app.analysis.idea_expansion import build_deterministic_idea_expansion
from app.analysis.idea_expansion_reviewer import (
    build_idea_expansion_context,
    generate_idea_expansion_safely,
    merge_provider_idea_expansion_into_baseline,
)

_VENTURE_POSITIONING = {
    "primary_domain": "Restaurant Operations Technology",
    "secondary_domains": ["Food-Cost Management"],
    "deployment_sectors": ["Restaurants"],
}
_FEATURE_GAP = {
    "present_capabilities": [
        {"id": "manual_inventory_logging", "label": "Manual Inventory Logging"}
    ],
    "recommended_capabilities": [
        {
            "id": "pos_integration",
            "label": "POS Integration",
            "reason": "A strong next capability to build.",
        }
    ],
    "premature_capabilities": [],
    "not_relevant_capabilities": [],
}
_MVP_RECOMMENDATION = {
    "minimum_workflow": "Manual Inventory Logging, applied to one pilot only.",
    "pilot_environment": "One real restaurant, not a broad launch.",
    "single_core_problem": "The narrowest version of the food-waste problem.",
}
_DESCRIPTION = (
    "Software that helps small restaurants track inventory and reduce food waste."
)


def _baseline() -> dict:
    return build_deterministic_idea_expansion(
        _VENTURE_POSITIONING, _FEATURE_GAP, _MVP_RECOMMENDATION
    )


def _valid_provider_payload(**overrides) -> dict:
    payload = {
        "customer_segments": [
            {
                "title": "Meal-kit kitchens",
                "reason": "Similar batch-inventory needs.",
                "confidence_tier": "reasonable_hypothesis",
            }
        ],
        "adjacent_industries": [],
        "feature_ideas": [
            {
                "title": "Offline mode",
                "reason": "Kitchens often have unreliable wifi.",
                "confidence_tier": "reasonable_hypothesis",
            }
        ],
        "pricing_models": [],
        "pivot_opportunities": [],
        "partnerships": [
            {
                "title": "Microsoft for Startups",
                "reason": "Could be a relevant partner for cloud credits.",
                "confidence_tier": "speculative_future_opportunity",
            }
        ],
        "go_to_market": [],
    }
    payload.update(overrides)
    return payload


def _provider_envelope(text: str) -> dict:
    return {"response": text}


def _fake_response(json_body: dict) -> httpx.Response:
    request = httpx.Request("POST", "https://example.invalid")
    return httpx.Response(200, json=json_body, request=request)


def _context():
    return build_idea_expansion_context(
        "WasteLess",
        _DESCRIPTION,
        _VENTURE_POSITIONING,
        _FEATURE_GAP,
        _MVP_RECOMMENDATION,
        "developing",
    )


@pytest.fixture(autouse=True)
def _clear_provider_cache():
    factory.get_llm_provider.cache_clear()
    yield
    factory.get_llm_provider.cache_clear()


# --- Schema-level guarantees ----------------------------------------------------------------------


def test_provider_schema_cannot_express_confirmed_from_evidence():
    with pytest.raises(Exception):
        GeneratedIdeaExpansion.model_validate(
            _valid_provider_payload(
                customer_segments=[
                    {
                        "title": "x",
                        "reason": "y",
                        "confidence_tier": "confirmed_from_evidence",
                    }
                ]
            )
        )


def test_provider_schema_bounds_item_count_per_category():
    many_items = [
        {
            "title": f"idea {i}",
            "reason": "r",
            "confidence_tier": "reasonable_hypothesis",
        }
        for i in range(10)
    ]
    provider = GeneratedIdeaExpansion.model_validate(
        _valid_provider_payload(feature_ideas=many_items)
    )
    assert len(provider.feature_ideas) == 4


# --- Merge-level safety checks (unit, no network) --------------------------------------------------


def test_valid_response_is_appended_never_replacing_deterministic_items():
    baseline = _baseline()
    original_pricing_count = len(baseline["pricing_models"])
    provider = GeneratedIdeaExpansion.model_validate(_valid_provider_payload())
    merged = merge_provider_idea_expansion_into_baseline(provider, baseline)

    assert merged["source"] == "ollama_enhanced"
    # Deterministic items are still all present, unchanged.
    assert len(merged["pricing_models"]) == original_pricing_count
    assert merged["mvp_simplification"] == baseline["mvp_simplification"]
    # New Gemini item was appended.
    assert any(
        i["title"] == "Offline mode" and i["source"] == "ollama"
        for i in merged["feature_ideas"]
    )
    assert all(
        i["confidence_tier"] != "confirmed_from_evidence"
        for i in merged["feature_ideas"]
        if i["source"] == "ollama"
    )


def test_named_company_in_non_partnership_category_is_rejected():
    baseline = _baseline()
    provider = GeneratedIdeaExpansion.model_validate(
        _valid_provider_payload(
            feature_ideas=[
                {
                    "title": "Copy Toast POS Inc's reorder flow",
                    "reason": "It works well.",
                    "confidence_tier": "reasonable_hypothesis",
                }
            ]
        )
    )
    merged = merge_provider_idea_expansion_into_baseline(provider, baseline)
    assert not any(i["source"] == "ollama" for i in merged["feature_ideas"])


def test_named_company_in_partnerships_is_allowed():
    baseline = _baseline()
    provider = GeneratedIdeaExpansion.model_validate(_valid_provider_payload())
    merged = merge_provider_idea_expansion_into_baseline(provider, baseline)
    assert any(
        i["title"] == "Microsoft for Startups" and i["source"] == "ollama"
        for i in merged["partnerships"]
    )


def test_url_in_partnerships_is_still_rejected():
    baseline = _baseline()
    provider = GeneratedIdeaExpansion.model_validate(
        _valid_provider_payload(
            partnerships=[
                {
                    "title": "Partner at https://example.com/signup",
                    "reason": "See link.",
                    "confidence_tier": "reasonable_hypothesis",
                }
            ]
        )
    )
    merged = merge_provider_idea_expansion_into_baseline(provider, baseline)
    assert not any(i["source"] == "ollama" for i in merged["partnerships"])


def test_empty_provider_response_keeps_source_deterministic():
    baseline = _baseline()
    provider = GeneratedIdeaExpansion.model_validate(
        {
            k: []
            for k in (
                "customer_segments",
                "adjacent_industries",
                "feature_ideas",
                "pricing_models",
                "pivot_opportunities",
                "partnerships",
                "go_to_market",
            )
        }
    )
    merged = merge_provider_idea_expansion_into_baseline(provider, baseline)
    assert merged["source"] == "deterministic"


def test_merge_never_mutates_the_original_baseline():
    baseline = _baseline()
    original_feature_ideas = list(baseline["feature_ideas"])
    provider = GeneratedIdeaExpansion.model_validate(_valid_provider_payload())
    merge_provider_idea_expansion_into_baseline(provider, baseline)
    assert baseline["feature_ideas"] == original_feature_ideas


# --- generate_idea_expansion_safely: end-to-end fallback behavior ----------------------------------


def test_no_api_key_falls_back_to_deterministic_baseline(monkeypatch):
    baseline = _baseline()
    result = generate_idea_expansion_safely(_context(), baseline)
    assert result == baseline


def test_provider_unavailable_falls_back_to_deterministic_baseline(monkeypatch):
    class _FailingProvider:
        def generate_idea_expansion(self, context):
            raise LLMUnavailable("simulated failure")

    monkeypatch.setattr(
        "app.analysis.idea_expansion_reviewer.get_llm_provider",
        lambda: _FailingProvider(),
    )
    baseline = _baseline()
    result = generate_idea_expansion_safely(_context(), baseline)
    assert result == baseline


def test_unexpected_exception_falls_back_to_deterministic_baseline(monkeypatch):
    class _CrashingProvider:
        def generate_idea_expansion(self, context):
            raise RuntimeError("boom")

    monkeypatch.setattr(
        "app.analysis.idea_expansion_reviewer.get_llm_provider",
        lambda: _CrashingProvider(),
    )
    baseline = _baseline()
    result = generate_idea_expansion_safely(_context(), baseline)
    assert result == baseline


def test_malformed_json_falls_back_to_deterministic_baseline(monkeypatch):
    response = _fake_response(_provider_envelope("not valid json{{"))
    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", lambda *a, **k: response)
    provider = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen3:8b")

    monkeypatch.setattr(
        "app.analysis.idea_expansion_reviewer.get_llm_provider", lambda: provider
    )
    baseline = _baseline()
    result = generate_idea_expansion_safely(_context(), baseline)
    assert result == baseline


def test_valid_provider_response_end_to_end_merges_successfully(monkeypatch):
    response = _fake_response(_provider_envelope(json.dumps(_valid_provider_payload())))
    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", lambda *a, **k: response)
    provider = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen3:8b")

    monkeypatch.setattr(
        "app.analysis.idea_expansion_reviewer.get_llm_provider", lambda: provider
    )
    baseline = _baseline()
    result = generate_idea_expansion_safely(_context(), baseline)
    assert result["source"] == "ollama_enhanced"
    assert result["mvp_simplification"] == baseline["mvp_simplification"]


# --- Business-track grounding + violation rejection --------------------------

_PHYSICAL_ARCHETYPE = {
    "archetype": "restaurant_food_beverage",
    "confidence": 0.9,
    "is_uncertain": False,
    "label": "Restaurant / Food & Beverage",
    "question_track": "physical_local",
}


def test_build_idea_expansion_context_threads_archetype_and_track():
    context = build_idea_expansion_context(
        "Chennai Fresh Juice",
        "A fresh juice shop near a college.",
        _VENTURE_POSITIONING,
        _FEATURE_GAP,
        _MVP_RECOMMENDATION,
        "early_stage",
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "geography": "Chennai, Tamil Nadu, India",
            "available_capital_amount": 50000,
            "startup_stage": "idea",
        },
    )
    assert context.business_archetype_label == "Restaurant / Food & Beverage"
    assert context.business_track == "physical_local"
    assert context.location_context == "Chennai, Tamil Nadu, India"
    assert context.budget_amount == 50000


def test_provider_partnership_recommending_cloud_infra_is_rejected_for_a_physical_local_business(
    monkeypatch,
):
    """The same "AWS/cloud infrastructure" partnership leak already fixed deterministically
    (app.analysis.idea_expansion._partnerships) must also be caught if Generated itself proposes it —
    the grounding_validator is a backstop independent of the deterministic gate."""
    payload = _valid_provider_payload(
        partnerships=[
            {
                "title": "AWS cloud infrastructure credits",
                "reason": "Scale your backend on the cloud.",
                "confidence_tier": "speculative_future_opportunity",
            },
        ],
    )
    response = _fake_response(_provider_envelope(json.dumps(payload)))
    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", lambda *a, **k: response)
    provider = OllamaProvider(base_url="http://127.0.0.1:11434", model="qwen3:8b")
    monkeypatch.setattr(
        "app.analysis.idea_expansion_reviewer.get_llm_provider", lambda: provider
    )

    baseline = _baseline()
    context = build_idea_expansion_context(
        "Chennai Fresh Juice",
        "A fresh juice shop near a college.",
        _VENTURE_POSITIONING,
        _FEATURE_GAP,
        _MVP_RECOMMENDATION,
        "early_stage",
        business_archetype=_PHYSICAL_ARCHETYPE,
    )
    result = generate_idea_expansion_safely(context, baseline)
    assert result["partnerships"] == baseline["partnerships"]


@pytest.fixture(autouse=True)
def _local_provider_available(monkeypatch):
    """Review unit tests isolate generation from the separately tested health probe."""
    monkeypatch.setattr(
        "app.ai.ollama_provider.OllamaProvider.is_healthy", lambda self: True
    )
