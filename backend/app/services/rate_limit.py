"""Sliding-window rate limits stored in PostgreSQL, so they survive restarts and are shared by
every server process using the same database."""

import hashlib
import hmac
from datetime import timedelta

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.models.user import RateLimitEvent
from app.services.auth_service import utcnow

# rule name -> (attempts allowed, window in seconds)
RULES: dict[str, tuple[int, int]] = {
    "login": (10, 300),
    "device_login": (5, 900),  # a browser this account has signed in from before
    # Every account tried from one address, so high enough for a shared network.
    "sign_in_ip": (100, 300),
    "register": (10, 3600),
    "recovery_ip": (5, 3600),
    "recovery_account": (10, 3600),
    "sensitive": (10, 300),
    "assistant": (40, 300),
    "geo": (30, 300),
    "research": (30, 300),
    "design": (30, 300),
    "analysis": (30, 3600),
    "network": (20, 3600),
    "voice": (20, 300),
    "evidence": (60, 300),
    "network_message": (60, 300),
}

DAY_FULL = (
    "You have used your share of today's free AI allowance. Please come back tomorrow."
)


def _through_website(request: Request) -> bool:
    """Did the website's own proxy forward this? Anyone can call the API directly instead."""
    key = request.headers.get("x-api-proxy-key", "")
    digest = hashlib.sha256(key.encode()).hexdigest()
    return hmac.compare_digest(digest, settings.api_proxy_key_sha256.lower())


def client_address(request: Request) -> str:
    """The caller's address. X-Forwarded-For is honoured only when the deployment says a trusted
    proxy sets it, and only the entries those proxies added: a caller can write the earlier ones."""
    if settings.auth_trust_forwarded_for:
        forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
        chain = [part.strip() for part in forwarded.split(",") if part.strip()]
        if chain:
            hops = settings.auth_forwarded_hops + _through_website(request)
            return chain[-min(hops, len(chain))][:64]
    return request.client.host if request.client else "unknown"


def has_room(db: Session, extra_mb: int = 0) -> bool:
    """Is the database below its set size limit, plus `extra_mb`?"""
    if not settings.database_limit_mb or db.get_bind().dialect.name != "postgresql":
        return True
    size = db.scalar(select(func.pg_database_size(func.current_database())))
    return size < (settings.database_limit_mb + extra_mb) * 1_000_000


def ensure_room(db: Session) -> None:
    """Refuse something new when the database is close to its plan's size limit."""
    if not has_room(db):
        raise HTTPException(
            status.HTTP_507_INSUFFICIENT_STORAGE,
            "This free online version is full, so nothing new can be added. "
            "Your saved work is still available.",
        )


def guard_storage(request: Request, db: Session = Depends(get_db)) -> None:
    """On every route: once the reserve for existing work is used too, only reading, deleting
    and account access still work."""
    writes = request.method in {"POST", "PUT", "PATCH"}
    if writes and "/auth/" not in request.url.path and not has_room(db, extra_mb=50):
        raise HTTPException(
            status.HTTP_507_INSUFFICIENT_STORAGE,
            "This free online version is full, so changes cannot be saved. "
            "Your saved work is still available.",
        )


def enforce(db: Session, rule: str, key: str) -> None:
    """Record one attempt and raise 429 once the window is full."""
    if rule in {"assistant", "design", "analysis"} and settings.ai_provider == "hosted":
        limit = settings.hosted_ai_daily_requests
        _record(db, "model_day", key.removeprefix("user:"), limit, 86_400, DAY_FULL)
    _record(db, rule, key, *RULES[rule])


def _record(
    db: Session,
    rule: str,
    key: str,
    limit: int,
    window: int,
    message: str = "Too many attempts. Please try again later.",
) -> None:
    if db.get_bind().dialect.name == "postgresql":
        # Held until the commit below, so requests arriving together are counted one by one.
        db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"rate:{rule}"))))
    now = utcnow()
    cutoff = now - timedelta(seconds=window)
    db.execute(
        delete(RateLimitEvent).where(
            RateLimitEvent.rule == rule, RateLimitEvent.created_at < cutoff
        )
    )
    used = db.scalar(
        select(func.count())
        .select_from(RateLimitEvent)
        .where(
            RateLimitEvent.rule == rule,
            RateLimitEvent.key == key,
            RateLimitEvent.created_at >= cutoff,
        )
    )
    if used >= limit:
        db.commit()
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            message,
        )
    db.add(RateLimitEvent(rule=rule, key=key, created_at=now))
    db.commit()
