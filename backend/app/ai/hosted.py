"""An open model behind an OpenAI-compatible API, for a server that cannot run Ollama.

The online demo uses Cloudflare Workers AI's free daily allowance. When that is used up the
service refuses further requests; nothing is billed, and the app says so until the next day.
"""

import json
import logging
import math
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import Integer, cast, delete, func, select

from app.ai.base import LLMUnavailable
from app.ai.ollama_provider import OllamaProvider
from app.core.config import settings
from app.database.session import SessionLocal
from app.models.user import RateLimitEvent

logger = logging.getLogger(__name__)
USED_UP = "Today's free AI allowance is used up. It starts again at 00:00 UTC."
MAX_TOKENS = 2048
# A drafted app with ten screens is far longer than any chat answer.
MAX_JSON_TOKENS = 4096
# Held to a JSON schema, Gemma 4 can write blank lines until its limit; on one line it does not.
ONE_LINE = {
    "role": "system",
    "content": "Write the JSON on a single line, without line breaks or extra spaces.",
}
SPENT = "model_neurons"  # one row per call in rate_limit_events; its key is the cost
_used_up_until: datetime | None = None


def ready() -> bool:
    configured = settings.hosted_ai_base_url and settings.hosted_ai_api_key
    return bool(configured) and not used_up()


def used_up() -> bool:
    """Has the service refused, or has everyone together reached the site's own daily limit?"""
    if _used_up_until is not None and datetime.now(UTC) < _used_up_until:
        return True
    return spent_today() >= settings.hosted_ai_daily_neurons


def _today() -> datetime:
    return datetime.combine(datetime.now(UTC).date(), datetime.min.time(), UTC)


def spent_today() -> int:
    """Neurons used since 00:00 UTC by the whole site; kept in the database, as the free server
    restarts often."""
    with SessionLocal() as db:
        return db.scalar(
            select(func.coalesce(func.sum(cast(RateLimitEvent.key, Integer)), 0)).where(
                RateLimitEvent.rule == SPENT, RateLimitEvent.created_at >= _today()
            )
        )


@contextmanager
def metered(body: dict) -> Iterator[dict]:
    """Record what one request cost, also when it is cut short. An unknown cost is counted
    high: the prompt plus the longest answer, at Gemma 4 26B's rates."""
    bill: dict = {}
    try:
        yield bill
    finally:
        if not bill.get("refused"):
            prompt = len(json.dumps(body)) / 4
            guess = (
                prompt * 9091 + body.get("max_tokens", MAX_TOKENS) * 27273
            ) / 1_000_000
            cost = math.ceil(bill.get("neurons") or guess)
            with SessionLocal() as db:
                db.execute(
                    delete(RateLimitEvent).where(
                        RateLimitEvent.rule == SPENT,
                        RateLimitEvent.created_at < _today(),
                    )
                )
                now = datetime.now(UTC)
                db.add(RateLimitEvent(rule=SPENT, key=str(cost), created_at=now))
                db.commit()


def note_usage(bill: dict, answer: dict) -> None:
    """A stream also reports partial figures, which leave out the prompt."""
    usage = answer.get("usage") or {}
    if usage.get("prompt_tokens"):
        bill["neurons"] = usage.get("neurons")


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
        "max_tokens": MAX_TOKENS,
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
        body = payload(
            [ONE_LINE, {"role": "user", "content": prompt}],
            temperature=0.3,
            response_format={"type": "json_object"},
        )
        try:
            with metered(body) as bill:
                response = httpx.post(
                    url(), headers=headers(), json=body, timeout=min(timeout, 60)
                )
                bill["refused"] = response.status_code != 200
                note_refusal(response)
                response.raise_for_status()
                answer = response.json()
                note_usage(bill, answer)
            content = answer["choices"][0]["message"]["content"]
            parsed = content if isinstance(content, dict) else json.loads(content)
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMUnavailable(
                f"The hosted model failed: {type(exc).__name__}"
            ) from exc
        if not isinstance(parsed, dict):
            raise LLMUnavailable("The hosted model did not return an object")
        return parsed
