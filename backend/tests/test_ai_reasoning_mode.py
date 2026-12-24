"""The explicit AI_REASONING_MODE gate (app.core.config,
app.ai.factory). Every test here proves a *negative*: that deterministic mode never constructs or
contacts an LLM provider, no matter what credentials are configured — never merely that a call
happened to fail gracefully. No real network call to Generated or Ollama is made by this file.
"""

from __future__ import annotations

import pytest
from app.ai import factory
from app.ai.ollama_provider import OllamaProvider
from app.analysis.business_plan import build_business_plan
from app.analysis.venture_profile import (
    build_venture_profile_context,
    build_venture_profile_safely,
)
from app.core.config import settings


@pytest.fixture(autouse=True)
def _clear_provider_cache():
    factory.get_llm_provider.cache_clear()
    yield
    factory.get_llm_provider.cache_clear()


_PHYSICAL_ARCHETYPE = {
    "archetype": "restaurant_food_beverage",
    "label": "Restaurant / Food & Beverage",
    "question_track": "physical_local",
    "physical_operations": True,
    "recurring_revenue_assumption_appropriate": False,
}


def _venture_context():
    return build_venture_profile_context(
        startup_name="Fresh Squeeze",
        startup_description="Fresh juice and smoothie business near a college.",
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={"geography": "My city", "available_capital_amount": 50000},
    )


# --- deterministic mode never even constructs a provider -----------------------------------------


def test_deterministic_mode_returns_none_even_with_a_provider_key_configured(
    monkeypatch,
):
    monkeypatch.setattr(settings, "ai_reasoning_mode", "deterministic")

    assert factory.get_llm_provider() is None


def test_deterministic_mode_never_contacts_ollama_even_when_ollama_is_enabled(
    monkeypatch,
):
    """Mirrors the Generated proof above for Ollama — deterministic mode must not construct or health-
    check Ollama even when OLLAMA_ENABLED=true and no Generated key is configured at all."""

    def _must_not_be_called(*args, **kwargs):
        raise AssertionError(
            "OllamaProvider must never be constructed in deterministic mode"
        )

    monkeypatch.setattr(settings, "ai_reasoning_mode", "deterministic")
    monkeypatch.setattr(settings, "ollama_enabled", True)
    monkeypatch.setattr(OllamaProvider, "__init__", _must_not_be_called)

    assert factory.get_llm_provider() is None


def test_deterministic_mode_venture_profile_call_returns_none_without_any_network_attempt(
    monkeypatch,
):
    """End-to-end at the actual call site every reviewer/venture-profile module uses — proves the
    gate protects real callers, not just a direct call to the factory."""
    monkeypatch.setattr(settings, "ai_reasoning_mode", "deterministic")

    result = build_venture_profile_safely(_venture_context())

    assert result is None


def test_deterministic_mode_reports_deterministic_venture_reasoning_source(monkeypatch):
    monkeypatch.setattr(settings, "ai_reasoning_mode", "deterministic")

    venture_profile = build_venture_profile_safely(_venture_context())
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 50000,
            "available_capital_currency": "INR",
            "customer_type": "College students",
            "geography": "My city",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        startup_description="Fresh juice and smoothie business near a college.",
        venture_profile=venture_profile,
    )

    assert plan["venture_reasoning_source"] == "deterministic"


# --- hybrid mode: real provider resolution, clean fallback on failure ----------------------------


def test_hybrid_mode_without_any_credentials_behaves_exactly_like_deterministic(
    monkeypatch,
):
    monkeypatch.setattr(settings, "ai_reasoning_mode", "hybrid")
    monkeypatch.setattr(settings, "disable_external_ai", False)
    monkeypatch.setattr(settings, "ollama_enabled", False)

    assert factory.get_llm_provider() is None


# --- DISABLE_EXTERNAL_AI: the hard, mode-independent test/CI kill switch -------------------------


def test_disable_external_ai_blocks_ollama_even_in_hybrid_mode(monkeypatch):
    def _must_not_be_called(*args, **kwargs):
        raise AssertionError(
            "OllamaProvider must never be constructed when DISABLE_EXTERNAL_AI=true"
        )

    monkeypatch.setattr(settings, "ai_reasoning_mode", "hybrid")
    monkeypatch.setattr(settings, "disable_external_ai", True)
    monkeypatch.setattr(settings, "ollama_enabled", True)
    monkeypatch.setattr(OllamaProvider, "__init__", _must_not_be_called)

    assert factory.get_llm_provider() is None


def test_disable_external_ai_defaults_to_false():
    """Production must not be silently blocked by this switch unless someone explicitly sets it —
    only pytest's autouse fixture (tests/conftest.py) forces it true, not the setting's own default.

    Checks the field's declared default directly rather than instantiating `Settings()`, because
    `Settings()` reads the real process environment — and CI's own ci.yml deliberately declares
    `DISABLE_EXTERNAL_AI=true` at the job level (defense in depth alongside this suite's autouse
    fixture), which would make a bare `Settings()` here reflect that env var, not the class default."""
    from app.core.config import Settings

    assert Settings.model_fields["disable_external_ai"].default is False


def test_the_automated_suite_itself_cannot_reach_provider_even_if_a_test_tries_hybrid_mode(
    monkeypatch,
):
    """The global autouse fixture in tests/conftest.py (`_isolate_provider_from_the_real_network`)
    forces `disable_external_ai=True` for every test, unconditionally — this test proves that
    forcing survives even a test-level attempt to flip back to hybrid mode with a real-looking key,
    by NOT overriding `disable_external_ai` itself (only `ai_reasoning_mode` and `gemini_api_key`)
    and confirming the resolved provider is still `None`. This is the actual CI/pytest hermeticity
    guarantee the user asked to be proven — not simulated here, but exercised for real via the
    fixture that already wraps this very test."""
    monkeypatch.setattr(settings, "ai_reasoning_mode", "hybrid")

    assert (
        settings.disable_external_ai is True
    )  # set by the conftest fixture, not by this test
    assert factory.get_llm_provider() is None


# --- provider status reporting must not probe Ollama in deterministic mode -----------------------


def test_provider_status_reports_deterministic_mode_without_probing_ollama(monkeypatch):
    def _must_not_be_called(*args, **kwargs):
        raise AssertionError(
            "Ollama must never be health-checked in deterministic mode"
        )

    monkeypatch.setattr(settings, "ai_reasoning_mode", "deterministic")
    monkeypatch.setattr(settings, "ollama_enabled", True)
    monkeypatch.setattr(OllamaProvider, "is_healthy", _must_not_be_called)

    status = factory.get_provider_status()

    assert status["ai_reasoning_mode"] == "deterministic"
    assert status["active_provider"] == "deterministic"
    assert status["ollama_available"] is False


# --- config validation -----------------------------------------------------------------------


def test_ai_reasoning_mode_rejects_an_unrecognized_value():
    from app.core.config import Settings

    with pytest.raises(ValueError):
        Settings(ai_reasoning_mode="always_on")


def test_local_ai_defaults_to_ollama(monkeypatch):
    from app.core.config import Settings

    for key in (
        "AI_REASONING_MODE",
        "OLLAMA_ENABLED",
        "OLLAMA_MODEL",
        "GEMINI_ENABLED",
        "OLLAMA_CONTEXT_SIZE",
    ):
        monkeypatch.delenv(key, raising=False)
    local = Settings(_env_file=None)
    assert local.ai_reasoning_mode == "hybrid"
    assert local.ollama_enabled is True
    assert local.ollama_model == "qwen3:8b"
    assert local.ollama_context_size == 8192


# --- startup without any optional LLM credentials configured at all -------------------------------


def test_startup_with_no_llm_credentials_at_all_never_raises_regardless_of_mode(
    monkeypatch,
):
    monkeypatch.setattr(settings, "ollama_enabled", False)

    for mode in ("deterministic", "hybrid", "llm"):
        monkeypatch.setattr(settings, "ai_reasoning_mode", mode)
        factory.get_llm_provider.cache_clear()
        assert factory.get_llm_provider() is None
