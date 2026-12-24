"""Sliding-window rate limits stored in PostgreSQL, so they survive restarts and are shared by
every server process using the same database."""

from datetime import timedelta

from fastapi import HTTPException, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.user import RateLimitEvent
from app.services.auth_service import utcnow

# rule name -> (attempts allowed, window in seconds)
RULES: dict[str, tuple[int, int]] = {
    "login": (10, 300),
    "register": (10, 3600),
    "recovery_ip": (5, 3600),
    "recovery_account": (10, 3600),
    "sensitive": (10, 300),
    "assistant": (40, 300),
    "geo": (30, 300),
    "research": (30, 300),
    "design": (30, 300),
    "network": (20, 3600),
    "voice": (20, 300),
    "evidence": (60, 300),
    "network_message": (60, 300),
}


def client_address(request: Request) -> str:
    """The caller's address. X-Forwarded-For is honoured only when the deployment says a trusted
    proxy sets it; otherwise any client could pick its own address."""
    if settings.auth_trust_forwarded_for:
        forwarded = request.headers.get("x-forwarded-for", "")
        chain = [part.strip() for part in forwarded.split(",") if part.strip()]
        if chain:
            return chain[-min(settings.auth_forwarded_hops, len(chain))][:64]
    return request.client.host if request.client else "unknown"


def enforce(db: Session, rule: str, key: str) -> None:
    """Record one attempt and raise 429 once the window is full."""
    limit, window = RULES[rule]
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
            "Too many attempts. Please try again later.",
        )
    db.add(RateLimitEvent(rule=rule, key=key, created_at=now))
    db.commit()
