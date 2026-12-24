"""Local inference configuration and request options."""

import httpx
from app.ai import factory
from app.ai.ollama_provider import OllamaProvider
from app.core.config import settings


def test_hybrid_mode_resolves_local_provider(monkeypatch):
    monkeypatch.setattr(settings, "ai_reasoning_mode", "hybrid")
    monkeypatch.setattr(settings, "disable_external_ai", False)
    monkeypatch.setattr(settings, "ollama_enabled", True)
    assert isinstance(factory.get_llm_provider()._inner, OllamaProvider)


def test_ollama_sends_configured_context_without_thinking_tokens(monkeypatch):
    sent = {}

    def post(url, *, json, timeout):
        sent.update(json)
        sent["timeout"] = timeout
        return httpx.Response(
            200,
            json={"response": '{"ready":true}'},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr("app.ai.ollama_provider.httpx.post", post)
    provider = OllamaProvider(
        "http://localhost:11434", "qwen3:8b", context_size=4096, request_timeout=20
    )
    assert provider._call("Return JSON") == {"ready": True}
    assert sent["options"]["num_ctx"] == 4096
    assert sent["think"] is False
    assert sent["timeout"] == 20
