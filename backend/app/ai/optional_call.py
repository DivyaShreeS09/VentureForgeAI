"""One way to ask the model for an optional addition: any failure means "no addition", never a
failed analysis."""

import logging
from collections.abc import Callable
from typing import TypeVar

from app.ai.base import LLMUnavailable
from app.ai.factory import is_resolved_ollama_known_unhealthy

logger = logging.getLogger(__name__)
T = TypeVar("T")


def ask_optional(provider, what: str, call: Callable[..., T]) -> T | None:
    """`call(provider)`, or None when there is no provider, it is known to be down, or the call
    fails for any reason."""
    if provider is None:
        return None
    if is_resolved_ollama_known_unhealthy(provider):
        logger.info("Ollama is not healthy; skipping %s without waiting for it", what)
        return None
    try:
        return call(provider)
    except LLMUnavailable as exc:
        logger.info("%s unavailable, continuing without it: %s", what, exc)
    except Exception:
        # This layer is additive by design and must never take down the deterministic result.
        logger.exception("Unexpected error in %s; continuing without it", what)
    return None
