"""An open model behind an OpenAI-compatible API, for a server that cannot run Ollama.

The online demo uses Cloudflare Workers AI's free daily allowance. When that is used up the
service refuses further requests; nothing is billed, and the app says so until the next day.
"""

import json
import logging
from datetime import UTC, datetime, timedelta

import httpx

from app.ai.base import LLMUnavailable
from app.ai.ollama_provider import OllamaProvider
from app.core.config import settings

logger = logging.getLogger(__name__)
USED_UP = "Today's free AI allowance is used up. It starts again at 00:00 UTC."
_used_up_until: datetime | None = None


def ready() -> bool:
    configured = settings.hosted_ai_base_url and settings.hosted_ai_api_key
    return bool(configured) and not used_up()


def used_up() -> bool:
    return _used_up_until is not None and datetime.now(UTC) < _used_up_until


def note_refusal(response: httpx.Response) -> bool:
    """Remember a spent daily allowance. An ordinary "too many requests" is not one."""
    global _used_up_until
    if response.status_code != 429 or "daily" not in response.text.lower():
        return False
    tomorrow = datetime.now(UTC).date() + timedelta(days=1)
    _used_up_until = datetime.combine(tomorrow, datetime.min.time(), UTC)
    logger.warning("The hosted model's daily allowance is used up")
    return True


def url() -> str:
    return f"{settings.hosted_ai_base_url.rstrip('/')}/chat/completions"


def headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.hosted_ai_api_key}"}


def payload(messages: list[dict], **extra) -> dict:
    return {
        "model": settings.hosted_ai_model,
        "messages": messages,
        "max_tokens": 2048,
        "chat_template_kwargs": {"enable_thinking": False},
        **extra,
    }


class HostedProvider(OllamaProvider):
    """The report's optional AI additions: the same prompts and checks, another transport."""

    def __init__(self) -> None:
        super().__init__(settings.hosted_ai_base_url, settings.hosted_ai_model)

    def is_healthy(self) -> bool:
        return ready()

    def _call(self, prompt: str, timeout: float = 60) -> dict:
        if used_up():
            raise LLMUnavailable(USED_UP)
        try:
            response = httpx.post(
                url(),
                headers=headers(),
                json=payload(
                    [{"role": "user", "content": prompt}],
                    temperature=0.3,
                    response_format={"type": "json_object"},
                ),
                timeout=min(timeout, 60),
            )
            note_refusal(response)
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            parsed = content if isinstance(content, dict) else json.loads(content)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMUnavailable(
                f"The hosted model failed: {type(exc).__name__}"
            ) from exc
        if not isinstance(parsed, dict):
            raise LLMUnavailable("The hosted model did not return an object")
        return parsed
