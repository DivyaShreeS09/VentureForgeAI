"""Resolve cached inference (local, or hosted when chosen) or deterministic operation."""

from functools import lru_cache

from app.ai.base import LLMProvider
from app.ai.hosted import HostedProvider
from app.ai.ollama_provider import OllamaProvider
from app.ai.response_cache import CachedProvider
from app.core.config import settings


def _build_provider() -> OllamaProvider:
    if settings.ai_provider == "hosted":
        return HostedProvider()
    return OllamaProvider(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        context_size=settings.ollama_context_size,
        request_timeout=settings.ollama_request_timeout,
    )


@lru_cache(maxsize=1)
def get_llm_provider() -> LLMProvider | None:
    if settings.disable_external_ai or settings.ai_reasoning_mode == "deterministic":
        return None
    if settings.ai_provider == "ollama" and not settings.ollama_enabled:
        return None
    if settings.ai_provider == "hosted" and not settings.hosted_ai_api_key:
        return None
    return CachedProvider(_build_provider())


def is_resolved_ollama_known_unhealthy(provider) -> bool:
    inner = getattr(provider, "_inner", provider)
    return isinstance(inner, OllamaProvider) and not inner.is_healthy()


def get_provider_status() -> dict:
    blocked = (
        settings.disable_external_ai or settings.ai_reasoning_mode == "deterministic"
    )
    enabled = settings.ai_provider == "hosted" or settings.ollama_enabled
    available = enabled and not blocked and get_llm_provider() is not None
    available = available and _build_provider().is_healthy()
    return {
        "ai_reasoning_mode": settings.ai_reasoning_mode,
        "disable_external_ai": settings.disable_external_ai,
        "ollama_available": available,
        "active_provider": settings.ai_provider if available else "deterministic",
    }
