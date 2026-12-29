"""Authentication and resource-level authorization for every protected route.

`current_user` is the single gate: it validates the session cookie and, for state-changing
methods, the CSRF token and request origin. Routes must not read the cookie themselves.
"""

import uuid
from dataclasses import dataclass
from enum import IntEnum

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import settings
from app.database.session import get_db
from app.models.analysis import Analysis
from app.models.startup import Startup, VentureMember
from app.models.user import AuthSession, User
from app.services import auth_service
from app.services.source_cache import SourceError

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_HEADER = "x-csrf-token"


class Access(IntEnum):
    VIEWER = 1
    EDITOR = 2
    OWNER = 3


def base_version(x_base_version: int = Header(0, ge=0)) -> int:
    """The saved version the page was showing when it sent this change. Left out, it means
    none was saved yet, so a change that does not say never covers one it has not seen."""
    return x_base_version


@dataclass(frozen=True)
class Principal:
    """The authenticated caller: a user plus the session that proved it."""

    user: User
    session: AuthSession


_HTTP_FOR = {
    "disabled": status.HTTP_503_SERVICE_UNAVAILABLE,
    "offline": status.HTTP_503_SERVICE_UNAVAILABLE,
    "rate_limited": status.HTTP_429_TOO_MANY_REQUESTS,
    "quota": status.HTTP_429_TOO_MANY_REQUESTS,
    "provider_error": status.HTTP_502_BAD_GATEWAY,
    "bad_request": status.HTTP_422_UNPROCESSABLE_ENTITY,
    "not_found": status.HTTP_404_NOT_FOUND,
}


def source_failure(exc: SourceError) -> HTTPException:
    """The HTTP answer for a public data service that could not answer: the kind of failure and
    a message fit for a person."""
    return HTTPException(
        _HTTP_FOR[exc.kind], {"kind": exc.kind, "message": exc.message}
    )


async def read_limited(request: Request, limit: int, message: str) -> bytes:
    """The request body, refused as soon as it passes `limit` bytes."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, message)
    return bytes(body)


def allowed_origins() -> set[str]:
    return {o.strip() for o in settings.backend_cors_origins.split(",") if o.strip()}


def check_origin(request: Request) -> None:
    """Reject state-changing browser requests that come from an unlisted origin."""
    if request.method in _SAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is not None and origin not in allowed_origins():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Request origin is not allowed.")


def _unauthenticated() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in to continue.")


def current_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    token = request.cookies.get(settings.auth_cookie_name)
    if not token:
        raise _unauthenticated()
    resolved = auth_service.resolve_session(db, token)
    if resolved is None:
        raise _unauthenticated()
    session, user = resolved
    if request.method not in _SAFE_METHODS:
        check_origin(request)
        supplied = request.headers.get(CSRF_HEADER, "")
        if not supplied or not security.constant_time_equal(
            supplied, session.csrf_token
        ):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, "Missing or invalid CSRF token."
            )
    return Principal(user=user, session=session)


def current_user(principal: Principal = Depends(current_principal)) -> User:
    return principal.user


def access_level(db: Session, startup: Startup, user: User) -> Access | None:
    """The caller's access to a venture, or None if they have none."""
    if startup.owner_id == user.id:
        return Access.OWNER
    member = db.scalar(
        select(VentureMember).where(
            VentureMember.startup_id == startup.id, VentureMember.user_id == user.id
        )
    )
    if member is None:
        return None
    return Access.EDITOR if member.access == "editor" else Access.VIEWER


def require_startup(
    db: Session, startup_id: uuid.UUID, user: User, minimum: Access
) -> Startup:
    """Load a venture the caller may use at `minimum` level.

    A venture the caller cannot see at all is reported as 404, so ids cannot be probed;
    a member with too little access gets 403.
    """
    startup = db.get(Startup, startup_id)
    level = access_level(db, startup, user) if startup is not None else None
    if startup is None or level is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Startup not found")
    if level < minimum:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "You do not have permission to do that."
        )
    return startup


def require_analysis(
    db: Session, analysis_id: uuid.UUID, user: User, minimum: Access
) -> Analysis:
    analysis = db.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis not found")
    try:
        require_startup(db, analysis.startup_id, user, minimum)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_404_NOT_FOUND:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Analysis not found"
            ) from exc
        raise
    return analysis
