"""Ollama local-fallback provider and the Generated->Ollama->deterministic
composition. Never makes a real network call — both Generated and Ollama are mocked throughout,
matching the existing convention in tests/test_ai_layer.py. Ollama was not installed on the
machine this was built on (confirmed: no `ollama` binary, nothing listening on
localhost:11434) — see the final report for the exact install/pull commands and an explicit
statement that live Ollama behavior was never observed, only mocked-HTTP-verified.
"""

from __future__ import annotations

import json

import httpx
import pytest
from app.ai import factory
from app.ai.base import LLMUnavailable
from app.ai.ollama_provider import OllamaProvider
from app.ai.schemas import NarrativeContext, NarrativeEnhancement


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
    )


def _fake_response(json_body: dict, status_code: int = 200) -> httpx.Response:
    request = httpx.Request("POST", "https://example.invalid")
    return httpx.Response(status_code, json=json_body, request=request)


# --- OllamaProvider: real transport, mocked HTTP -------------------------------------------------


def test_ollama_provider_requires_base_url_and_model():
    with pytest.raises(ValueError):
        OllamaProvider(base_url="", model="llama3.2:3b")
    with pytest.raises(ValueError):
        OllamaProvider(base_url="http://localhost:11434", model="")


def test_ollama_generate_narrative_success(monkeypatch):
    valid_payload = {
        "executive_summary": "A promising early-stage telehealth startup.",
        "strategic_observations": ["Clear problem statement."],
        "strengths": [],
        "weaknesses": [],
        "recommendations": [],
    }
    response = _fake_response({"response": json.dumps(valid_payload)})
    captured = {}

    def _fake_post(url, json, timeout):
        captured["url"] = url
        captured["json"] = json
        return response

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _fake_post)
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    result = provider.generate_narrative(_context())

    assert isinstance(result, NarrativeEnhancement)
    assert result.executive_summary == valid_payload["executive_summary"]
    assert captured["url"] == "http://localhost:11434/api/generate"
    assert captured["json"]["model"] == "llama3.2:3b"
    assert captured["json"]["format"] == "json"
    assert captured["json"]["stream"] is False


def test_ollama_generate_narrative_times_out(monkeypatch):
    def _raise_timeout(*args, **kwargs):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _raise_timeout)
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    with pytest.raises(LLMUnavailable):
        provider.generate_narrative(_context())


def test_ollama_retries_once_after_a_transient_5xx_and_then_succeeds(monkeypatch):
    """Live-tested: a real
    `llama-server` crash under memory pressure returns HTTP 500 and then recovers on its own within
    a few seconds — the exact cause of a real 'Chennai Fresh Juice received zero AI enrichment'
    failure in a live 5-scenario run. One retry after a short pause must turn that into a success."""
    monkeypatch.setattr("app.ai.ollama_provider.time.sleep", lambda seconds: None)
    valid_payload = {
        "executive_summary": "Recovered after one retry.",
        "strategic_observations": [],
        "strengths": [],
        "weaknesses": [],
        "recommendations": [],
    }
    responses = [
        _fake_response(
            {"error": "llama-server process has terminated"}, status_code=500
        ),
        _fake_response({"response": json.dumps(valid_payload)}),
    ]
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        return responses[calls["count"] - 1]

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _fake_post)
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    result = provider.generate_narrative(_context())

    assert result.executive_summary == "Recovered after one retry."
    assert calls["count"] == 2


def test_ollama_does_not_retry_a_persistent_5xx_beyond_once(monkeypatch):
    """A second consecutive failure must still raise — one retry is a recovery attempt for a
    transient crash, never a way to mask a genuinely broken/overloaded server."""
    monkeypatch.setattr("app.ai.ollama_provider.time.sleep", lambda seconds: None)
    response = _fake_response({"error": "still crashing"}, status_code=500)
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        return response

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _fake_post)
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    with pytest.raises(LLMUnavailable):
        provider.generate_narrative(_context())
    assert calls["count"] == 2


def test_ollama_does_not_retry_a_plain_timeout(monkeypatch):
    """A timeout means the model IS running but is slow — retrying would only double the wait for
    no evidenced benefit, unlike a 5xx/connection failure which can be a transient crash."""
    monkeypatch.setattr(
        "app.ai.ollama_provider.time.sleep",
        lambda seconds: (_ for _ in ()).throw(
            AssertionError("must not sleep/retry on a plain timeout")
        ),
    )
    calls = {"count": 0}

    def _raise_timeout(*args, **kwargs):
        calls["count"] += 1
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _raise_timeout)
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    with pytest.raises(LLMUnavailable):
        provider.generate_narrative(_context())
    assert calls["count"] == 1


def test_ollama_tries_configured_fallback_model_after_memory_exhaustion(monkeypatch):
    """Live-confirmed on the reference hardware that
    the primary model can fail to even load with 'unable to allocate CPU_REPACK buffer' — when a
    smaller fallback_model is configured, it must be tried once rather than giving up entirely."""
    monkeypatch.setattr("app.ai.ollama_provider.time.sleep", lambda seconds: None)
    valid_payload = {
        "executive_summary": "Answered by the fallback model.",
        "strategic_observations": [],
        "strengths": [],
        "weaknesses": [],
        "recommendations": [],
    }
    oom_response = _fake_response(
        {"error": "unable to allocate CPU_REPACK buffer of size 1327104000"},
        status_code=500,
    )
    calls: list[dict] = []

    def _fake_post(url, json, timeout):
        calls.append(json)
        if json["model"] == "qwen2.5:3b-instruct":
            return oom_response
        return _fake_response({"response": __import__("json").dumps(valid_payload)})

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _fake_post)
    provider = OllamaProvider(
        base_url="http://localhost:11434",
        model="qwen2.5:3b-instruct",
        fallback_model="qwen2.5:0.5b-instruct",
    )
    result = provider.generate_narrative(_context())

    assert result.executive_summary == "Answered by the fallback model."
    models_tried = [c["model"] for c in calls]
    assert models_tried[:2] == [
        "qwen2.5:3b-instruct",
        "qwen2.5:3b-instruct",
    ]  # primary + its one retry
    assert models_tried[-1] == "qwen2.5:0.5b-instruct"


def test_ollama_does_not_try_fallback_model_when_none_configured(monkeypatch):
    """Empty fallback_model (the default) must behave byte-for-byte like before the setting existed — a
    machine that never installed a second model sees zero behavior change."""
    monkeypatch.setattr("app.ai.ollama_provider.time.sleep", lambda seconds: None)
    oom_response = _fake_response(
        {"error": "unable to allocate CPU_REPACK buffer"}, status_code=500
    )
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        return oom_response

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _fake_post)
    provider = OllamaProvider(
        base_url="http://localhost:11434", model="qwen2.5:3b-instruct"
    )
    with pytest.raises(LLMUnavailable):
        provider.generate_narrative(_context())
    assert calls["count"] == 2  # primary + its one retry, no fallback attempt


def test_ollama_skips_the_primary_models_full_retry_cycle_within_the_memory_exhaustion_ttl(
    monkeypatch,
):
    """Once the primary model is known to have failed from memory exhaustion, the NEXT call within
    the short TTL window must go straight to the fallback model — never repeat the primary's full
    timeout+retry cycle for a failure already known to be persistent."""
    monkeypatch.setattr("app.ai.ollama_provider.time.sleep", lambda seconds: None)
    valid_payload = {
        "executive_summary": "ok",
        "strategic_observations": [],
        "strengths": [],
        "weaknesses": [],
        "recommendations": [],
    }
    oom_response = _fake_response(
        {"error": "unable to allocate CPU_REPACK buffer"}, status_code=500
    )
    calls: list[str] = []

    def _fake_post(url, json, timeout):
        calls.append(json["model"])
        if json["model"] == "qwen2.5:3b-instruct":
            return oom_response
        return _fake_response({"response": __import__("json").dumps(valid_payload)})

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _fake_post)
    provider = OllamaProvider(
        base_url="http://localhost:11434",
        model="qwen2.5:3b-instruct",
        fallback_model="qwen2.5:0.5b-instruct",
    )

    provider.generate_narrative(
        _context()
    )  # first call: tries primary (fails), then fallback
    calls.clear()
    provider.generate_narrative(
        _context()
    )  # second call, within the TTL: must skip the primary entirely

    assert calls == ["qwen2.5:0.5b-instruct"]


def test_ollama_rejects_malformed_json(monkeypatch):
    response = _fake_response({"response": "not valid json{{"})
    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", lambda *a, **k: response)
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    with pytest.raises(LLMUnavailable):
        provider.generate_narrative(_context())


def test_ollama_rejects_schema_violation(monkeypatch):
    response = _fake_response(
        {"response": json.dumps({"strengths": ["ok"]})}
    )  # missing required field
    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", lambda *a, **k: response)
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    with pytest.raises(LLMUnavailable):
        provider.generate_narrative(_context())


# --- Ollama Capability Hardening: flat founder-reasoning contract for the small local model ------
#
# qwen2.5:0.5b-instruct (the confirmed-working fallback on this project's memory-constrained
# reference hardware — see app.ai.ollama_provider's docstring) cannot reliably produce the richer,
# multi-enum GeminiUnifiedStrategicIntelligence shape Gemini answers: live testing found it repeats
# the literal "reasonable_hypothesis|speculative_future_opportunity" enum-choices string instead of
# picking one, and cannot reliably nest three sections of typed lists. Ollama's
# `generate_unified_strategic_intelligence` now asks for the flat, enum-free `OllamaFounderReasoning`
# contract instead and maps it deterministically onto the same canonical shape. These tests never
# make a real network call — see the file's own docstring for why (Ollama's presence/absence on the
# test machine must never affect whether these pass).


def _mentor_context():
    from app.ai.schemas import MentorContext

    return MentorContext(
        startup_name="Chennai Fresh Juice",
        startup_description="A small juice shop near a college in Chennai.",
        venture_positioning_text="Restaurant / Food & Beverage",
        strengths=["Low startup cost"],
        real_weaknesses=["No confirmed demand yet"],
        funding_level="idea",
        customer_and_market_facts="College students",
        business_model_facts="Direct sales",
        competitor_landscape_facts="A few tea stalls nearby",
        revenue_scenarios_facts="Unknown until pilot",
        mvp_single_core_problem_facts="Affordable fresh juice near campus",
        mvp_minimum_workflow_facts="Set up a stall",
        mvp_success_metric_facts="Repeat customers",
        mvp_pilot_environment_facts="College gate",
        idea_understanding_facts={"summary": "Fresh juice shop near a college"},
        business_track="physical_local",
        stage="idea",
    )


def _idea_and_strategic_contexts():
    from app.ai.schemas import IdeaExpansionContext, StrategicOpportunityContext

    return (
        IdeaExpansionContext(
            startup_name="x", startup_description="x", funding_level="idea"
        ),
        StrategicOpportunityContext(
            startup_name="x", startup_description="x", funding_level="idea"
        ),
    )


def test_ollama_unified_call_uses_the_flat_founder_reasoning_prompt_not_the_rich_provider_shape(
    monkeypatch,
):
    """The prompt Ollama sends must be the short, enum-free founder-reasoning prompt — never the
    long 3-section prompt with `reasonable_hypothesis|speculative_future_opportunity`-style enum
    choices embedded in it, which is exactly what the small model cannot reliably follow."""
    captured = {}

    def _fake_post(url, json, timeout):
        captured["prompt"] = json["prompt"]
        return _fake_response({"response": "{}"})

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _fake_post)
    provider = OllamaProvider(
        base_url="http://localhost:11434", model="qwen2.5:0.5b-instruct"
    )
    idea_ctx, strategic_ctx = _idea_and_strategic_contexts()
    provider.generate_unified_strategic_intelligence(
        _mentor_context(), idea_ctx, strategic_ctx
    )

    prompt = captured["prompt"]
    assert "opportunity" in prompt and "main_concern" in prompt
    assert "reasonable_hypothesis" not in prompt
    assert "speculative_future_opportunity" not in prompt
    assert (
        "adjacent_opportunities" not in prompt
    )  # the rich strategic-opportunity section
    assert "customer_segments" not in prompt  # the rich idea-expansion section


def test_ollama_small_model_output_is_normalized_into_the_canonical_unified_shape(
    monkeypatch,
):
    """Step 2/6: the small model's flat, enum-free JSON must be normalized into the exact same
    GeneratedUnifiedStrategicIntelligence shape Generated's richer response takes, with every domain/
    category enum assigned deterministically — never asked of the model itself."""
    from app.ai.schemas import (
        GeneratedUnifiedStrategicIntelligence,
        MentorAdviceCategory,
        MentorAdviceDomain,
    )

    flat_payload = {
        "opportunity": "Selling to nearby offices as well as students could grow daily volume.",
        "main_concern": "It is not yet proven that enough people will pay at this location.",
        "first_experiment": "Run a one-day trial stall near the college gate and count paying customers.",
        "money_move": "Spend on ingredients for a small trial before renting a permanent stall.",
        "highest_upside_move": "Testing a subscription for regulars once daily footfall is confirmed.",
        "what_would_change_my_mind": "Seeing fewer than ten paying customers on the trial day.",
    }
    fake_response = _fake_response({"response": json.dumps(flat_payload)})
    monkeypatch.setattr(
        "app.ai.ollama_provider.httpx.post", lambda url, json, timeout: fake_response
    )
    provider = OllamaProvider(
        base_url="http://localhost:11434", model="qwen2.5:0.5b-instruct"
    )
    idea_ctx, strategic_ctx = _idea_and_strategic_contexts()
    result = provider.generate_unified_strategic_intelligence(
        _mentor_context(), idea_ctx, strategic_ctx
    )

    assert isinstance(result, GeneratedUnifiedStrategicIntelligence)
    assert len(result.mentor_advice.advice) == 6
    assert result.idea_expansion.customer_segments == []
    assert result.strategic_opportunity.adjacent_opportunities == []
    domains = {item.domain for item in result.mentor_advice.advice}
    categories = {item.category for item in result.mentor_advice.advice}
    assert MentorAdviceDomain.FEATURE_IDEA in domains
    assert MentorAdviceDomain.RISK_MITIGATION in domains
    assert MentorAdviceCategory.EXPERIMENT_SUGGESTION in categories
    # No item may self-certify as "evidence" — the schema-level guard applies here exactly as it
    # does for a Gemini-authored item, since these are real GeminiMentorAdviceItem instances.
    assert MentorAdviceCategory.EVIDENCE not in categories


def test_ollama_founder_reasoning_never_requires_the_model_to_produce_any_enum_value():
    """Step 6, item 2: OllamaFounderReasoning has zero enum fields — a small model that returns
    plain strings for all six fields (or omits some) must validate successfully; nothing about this
    schema can ever produce a Pydantic enum-membership error."""
    from app.ai.schemas import OllamaFounderReasoning

    assert not any(
        hasattr(field.annotation, "__members__")
        for field in OllamaFounderReasoning.model_fields.values()
    )
    partial = OllamaFounderReasoning.model_validate(
        {
            "opportunity": "Sell to offices too.",
            "main_concern": None,
            "extra_unexpected_field": {"nested": "ignored by pydantic by default"},
        }
    )
    assert partial.opportunity == "Sell to offices too."
    assert partial.main_concern == ""  # non-string coerced to "" rather than raising


def test_ollama_founder_reasoning_maps_only_non_empty_fields_to_advice_items():
    """A small model that only manages to fill in some of the six fields must still produce a
    partially useful result — never a total validation failure — matching this schema's design
    goal of graceful, per-field degradation rather than all-or-nothing."""
    from app.ai.ollama_provider import _map_founder_reasoning_to_unified_intelligence
    from app.ai.schemas import OllamaFounderReasoning

    reasoning = OllamaFounderReasoning(
        opportunity="A real opportunity sentence.", main_concern=""
    )
    result = _map_founder_reasoning_to_unified_intelligence(reasoning)
    assert len(result.mentor_advice.advice) == 1
    assert result.mentor_advice.advice[0].text == "A real opportunity sentence."


def test_ollama_founder_reasoning_still_passes_through_existing_mentor_safety_filters(
    monkeypatch,
):
    """Step 3/6, item 3: safety must never be bypassed for the small model's simplified output —
    the same app.analysis.mentor_reviewer._safe_advice_items checks (no unsupported numeric claims,
    no unattested proper nouns, no citation-style claims, no business-track/geography violations)
    that run on a Generated response must run, unchanged, on Ollama's mapped output too."""
    from app.ai.ollama_provider import _map_founder_reasoning_to_unified_intelligence
    from app.ai.schemas import OllamaFounderReasoning
    from app.analysis.mentor_reviewer import _safe_advice_items

    reasoning = OllamaFounderReasoning(
        opportunity="This market is worth exactly 12,000 crore rupees.",  # invented number -> rejected
        main_concern="According to a recent study, most juice shops fail in year one.",  # citation claim -> rejected
        first_experiment="Run a one-day trial stall near the college gate and count paying customers.",  # safe
    )
    unified = _map_founder_reasoning_to_unified_intelligence(reasoning)
    safe_items = _safe_advice_items(
        unified.mentor_advice,
        baseline={},
        startup_name="Chennai Fresh Juice",
        startup_description="A juice shop.",
        business_track="physical_local",
    )
    safe_texts = {item["text"] for item in safe_items}
    assert "This market is worth exactly 12,000 crore rupees." not in safe_texts
    assert (
        "According to a recent study, most juice shops fail in year one."
        not in safe_texts
    )
    assert (
        "Run a one-day trial stall near the college gate and count paying customers."
        in safe_texts
    )


def test_ollama_founder_reasoning_schema_failure_falls_back_to_deterministic_without_crashing(
    monkeypatch,
):
    """Step 5/6, item 4: if the small model's response fails even the lenient flat schema (e.g. the
    whole payload isn't a JSON object), the call must raise LLMUnavailable — never crash the
    pipeline or leave a partially-built result — exactly like every other malformed-response path
    already covered above for generate_narrative."""
    response = _fake_response({"response": "not valid json{{"})
    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", lambda *a, **k: response)
    provider = OllamaProvider(
        base_url="http://localhost:11434", model="qwen2.5:0.5b-instruct"
    )
    idea_ctx, strategic_ctx = _idea_and_strategic_contexts()
    with pytest.raises(LLMUnavailable):
        provider.generate_unified_strategic_intelligence(
            _mentor_context(), idea_ctx, strategic_ctx
        )


def test_ollama_unified_call_makes_exactly_one_http_request_on_success(monkeypatch):
    """Step 6, item 5: the successful path must remain exactly one network call — Ollama's
    simplified contract must never turn into two requests (e.g. one for founder reasoning plus a
    second for idea_expansion/strategic_opportunity); those two sections simply stay empty from
    Ollama, which every downstream reviewer already treats as 'nothing to add' without a second
    provider call (see app.analysis.idea_expansion_reviewer.generate_idea_expansion_safely's
    `prefetched is not None` short-circuit)."""
    call_count = {"n": 0}

    def _fake_post(url, json, timeout):
        call_count["n"] += 1
        return _fake_response({"response": "{}"})

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", _fake_post)
    provider = OllamaProvider(
        base_url="http://localhost:11434", model="qwen2.5:0.5b-instruct"
    )
    idea_ctx, strategic_ctx = _idea_and_strategic_contexts()
    provider.generate_unified_strategic_intelligence(
        _mentor_context(), idea_ctx, strategic_ctx
    )

    assert call_count["n"] == 1


def test_market_analysis_never_fabricates_live_citations():
    from app.analysis.nodes import market_analysis_node

    result = market_analysis_node({"market_evidence": {}})
    evidence = result["market_intelligence"]["live_market_context"]
    assert evidence["grounded"] is False
    assert evidence["citations"] == []
    assert "No live market evidence" in evidence["summary"]


def test_ollama_is_healthy_true_when_model_is_pulled(monkeypatch):
    def _fake_get(url, timeout):
        return _fake_response(
            {"models": [{"name": "llama3.2:3b"}, {"name": "mistral:latest"}]}
        )

    monkeypatch.setattr("app.ai.ollama_provider.httpx.get", _fake_get)
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    assert provider.is_healthy() is True


def test_ollama_is_healthy_matches_bare_model_family_without_a_tag(monkeypatch):
    monkeypatch.setattr(
        "app.ai.ollama_provider.httpx.get",
        lambda url, timeout: _fake_response({"models": [{"name": "llama3.2:latest"}]}),
    )
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2")
    assert provider.is_healthy() is True


def test_ollama_is_healthy_false_when_model_not_pulled(monkeypatch):
    monkeypatch.setattr(
        "app.ai.ollama_provider.httpx.get",
        lambda url, timeout: _fake_response({"models": [{"name": "mistral:latest"}]}),
    )
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    assert provider.is_healthy() is False


def test_ollama_is_healthy_false_when_server_unreachable(monkeypatch):
    def _raise(*args, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("app.ai.ollama_provider.httpx.get", _raise)
    provider = OllamaProvider(base_url="http://localhost:11434", model="llama3.2:3b")
    assert provider.is_healthy() is False


# --- FallbackProvider: Gemini -> Ollama -> deterministic composition -----------------------------


class _StubProvider:
    def __init__(self, narrative_result=None, raises: Exception | None = None):
        self._narrative_result = narrative_result
        self._raises = raises
        self.called = False

    def generate_narrative(self, context):
        self.called = True
        if self._raises:
            raise self._raises
        return self._narrative_result


def _narrative(summary: str) -> NarrativeEnhancement:
    return NarrativeEnhancement(
        executive_summary=summary,
        strategic_observations=[],
        strengths=[],
        weaknesses=[],
        recommendations=[],
    )


# --- factory.get_llm_provider / get_provider_status composition ----------------------------------


def test_factory_returns_ollama_alone_when_provider_unconfigured(monkeypatch):
    monkeypatch.setattr("app.ai.factory.settings.ai_reasoning_mode", "hybrid")
    monkeypatch.setattr("app.ai.factory.settings.disable_external_ai", False)
    monkeypatch.setattr("app.ai.factory.settings.ollama_enabled", True)
    monkeypatch.setattr(
        "app.ai.factory.settings.ollama_base_url", "http://localhost:11434"
    )
    monkeypatch.setattr("app.ai.factory.settings.ollama_model", "llama3.2:3b")

    provider = factory.get_llm_provider()
    assert isinstance(provider._inner, OllamaProvider)


def test_factory_returns_none_when_neither_configured(monkeypatch):
    monkeypatch.setattr("app.ai.factory.settings.ollama_enabled", False)
    assert factory.get_llm_provider() is None


def test_provider_status_never_raises_when_ollama_server_is_down(monkeypatch):
    monkeypatch.setattr(OllamaProvider, "is_healthy", lambda self: False)
    monkeypatch.setattr("app.ai.factory.settings.ai_reasoning_mode", "hybrid")
    monkeypatch.setattr("app.ai.factory.settings.disable_external_ai", False)
    monkeypatch.setattr("app.ai.factory.settings.ollama_enabled", True)
    monkeypatch.setattr(
        "app.ai.factory.settings.ollama_base_url", "http://localhost:11434"
    )
    monkeypatch.setattr("app.ai.factory.settings.ollama_model", "llama3.2:3b")

    status = factory.get_provider_status()
    assert status == {
        "ai_reasoning_mode": "hybrid",
        "disable_external_ai": False,
        "ollama_available": False,
        "active_provider": "deterministic",
    }


# --- CachedProvider: "do not repeatedly ask AI the same question" ------------------------


def test_cached_provider_reuses_a_result_for_byte_identical_context():
    from app.ai import response_cache
    from app.ai.response_cache import CachedProvider

    response_cache.clear()
    stub = _StubProvider(narrative_result=_narrative("first real call"))
    provider = CachedProvider(stub)
    ctx = _context()

    first = provider.generate_narrative(ctx)
    second = provider.generate_narrative(ctx)

    assert first.executive_summary == "first real call"
    assert second.executive_summary == "first real call"
    assert stub.called is True

    # A second, distinct stub proves the cache — not a second real call — answered the repeat.
    stub.called = False
    third = provider.generate_narrative(ctx)
    assert third.executive_summary == "first real call"
    assert stub.called is False
    response_cache.clear()


def test_cached_provider_does_not_reuse_a_result_for_a_different_context():
    from app.ai import response_cache
    from app.ai.response_cache import CachedProvider

    response_cache.clear()
    stub = _StubProvider(narrative_result=_narrative("answer"))
    provider = CachedProvider(stub)

    provider.generate_narrative(_context())
    stub.called = False
    different_context = NarrativeContext(
        startup_name="A Different Venture",
        startup_description="Something else entirely.",
        predicted_industry="retail",
        industry_confidence=0.5,
        industry_is_uncertain=True,
        funding_score=10,
        funding_level="early",
    )
    provider.generate_narrative(different_context)
    assert stub.called is True  # cache miss for a different venture context
    response_cache.clear()


def test_cached_provider_does_not_cache_a_failure(monkeypatch):
    from app.ai import response_cache
    from app.ai.response_cache import CachedProvider

    response_cache.clear()
    stub = _StubProvider(raises=LLMUnavailable("quota exceeded"))
    provider = CachedProvider(stub)
    ctx = _context()

    with pytest.raises(LLMUnavailable):
        provider.generate_narrative(ctx)

    # A subsequent, working provider (e.g. quota reset) must be tried again, not blocked by a
    # cached failure — only successful results are ever stored.
    stub._raises = None
    stub._narrative_result = _narrative("recovered")
    result = provider.generate_narrative(ctx)
    assert result.executive_summary == "recovered"
    response_cache.clear()
