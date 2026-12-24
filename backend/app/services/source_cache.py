"""What every call to a public data service shares: a failure vocabulary, a polite pace and a
PostgreSQL cache. The cache holds only public data, keyed by a hash of the exact request, so
nothing about a person or venture is stored in it."""

import hashlib
import json
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.workspace import SourceCacheEntry
from app.services import rate_limit
from app.services.auth_service import utcnow

ErrorKind = Literal[
    "disabled",
    "offline",
    "rate_limited",
    "provider_error",
    "bad_request",
    "not_found",
    "quota",
]


class SourceError(Exception):
    """A lookup that could not be done. `kind` says why; `message` is fit for a person."""

    def __init__(self, kind: ErrorKind, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


def new_http() -> httpx.Client:
    """The HTTP client for public data services; tests replace this so nothing real is
    ever contacted."""
    return httpx.Client(
        timeout=settings.geo_timeout_seconds,
        headers={"User-Agent": settings.geo_user_agent, "Accept-Language": "en"},
        follow_redirects=False,
    )


_lock = threading.Lock()
_last_call: dict[str, float] = {}


def wait_turn(provider: str, interval: float) -> None:
    """Keep at least `interval` seconds between calls to one provider (this process)."""
    with _lock:
        wait = _last_call.get(provider, 0.0) + interval - time.monotonic()
        if wait > 0:
            time.sleep(min(wait, 5.0))
        _last_call[provider] = time.monotonic()


# --- circuit breaker and request de-duplication (per process) ---------------------------------

# Failures that say the service is in trouble, as opposed to our request being wrong.
_UNHEALTHY = {"offline", "rate_limited", "provider_error", "quota"}
# provider -> (failures in a row, paused until, kind of the last failure)
_health: dict[str, tuple[int, float, ErrorKind]] = {}
_flights = tuple(threading.Lock() for _ in range(32))


@contextmanager
def guarded(provider: str, name: str):
    """Stop asking a service that keeps failing. After a few failures in a row it is left alone
    for a while, twice as long each further time, up to a limit. Any success clears it."""
    failures, until, last = _health.get(provider, (0, 0.0, "provider_error"))
    wait = until - time.monotonic()
    if wait > 0:
        raise SourceError(
            last,
            f"{name} has failed {failures} times in a row, so it is not being asked again "
            f"for about {max(1, round(wait / 60))} minute(s). Saved results still work.",
        )
    try:
        yield
    except SourceError as exc:
        if exc.kind in _UNHEALTHY:
            failures += 1
            over = failures - settings.provider_failure_threshold
            if over >= 0:
                pause = min(
                    settings.provider_pause_seconds * 2 ** min(over, 8),
                    settings.provider_pause_limit_seconds,
                )
                until = time.monotonic() + pause
            _health[provider] = (failures, until, exc.kind)
        raise
    else:
        _health.pop(provider, None)


@contextmanager
def single_flight(key: str):
    """Let one caller at a time fetch a given request, so identical requests made together
    reach the service once and the rest are answered from the cache."""
    with _flights[int(key[:8], 16) % len(_flights)]:
        yield


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def cache_key(provider: str, request: dict) -> str:
    text = json.dumps([provider, request], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def load(db: Session, key: str) -> tuple[SourceCacheEntry | None, bool]:
    """The saved entry and whether it is still fresh."""
    entry = db.get(SourceCacheEntry, key)
    if entry is None:
        return None, False
    return entry, aware(entry.expires_at) > utcnow()


def save(
    db: Session, key: str, provider: str, payload: dict, ttl: timedelta
) -> datetime:
    now = utcnow()
    if not rate_limit.has_room(db):
        return now  # the answer is still used; a nearly full database just does not keep it
    entry = db.get(SourceCacheEntry, key)
    if entry is None:
        entry = SourceCacheEntry(key=key, provider=provider)
        db.add(entry)
    entry.payload = payload
    entry.fetched_at = now
    entry.expires_at = now + ttl
    db.commit()
    return now
