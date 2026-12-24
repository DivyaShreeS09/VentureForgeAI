"""Account, session and role rules. Routes stay thin; every decision lives here."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.assistant.purge import purge_startups, purge_user
from app.core import security
from app.core.config import settings
from app.models.analysis import Analysis
from app.models.startup import Startup, VentureMember
from app.models.user import ADULT_ONLY_ROLES, ROLES, AuditEvent, AuthSession, User
from app.schemas.auth import RegisterRequest, RolesUpdateRequest

# last_seen_at is refreshed at most this often to avoid a write on every request.
_TOUCH_INTERVAL = timedelta(minutes=5)
_LOCKED_MESSAGE = "Too many failed attempts. Please try again later."
_BAD_LOGIN = "Invalid email or password."


def utcnow() -> datetime:
    return datetime.now(UTC)


def as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC like PostgreSQL does."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def audit(
    db: Session,
    action: str,
    user_id: uuid.UUID | None = None,
    target_type: str | None = None,
    target_id: object | None = None,
    **detail: object,
) -> None:
    db.add(
        AuditEvent(
            user_id=user_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            detail=detail,
            created_at=utcnow(),
        )
    )


def validate_roles(age_group: str, primary_role: str, roles: list[str]) -> list[str]:
    """Return the de-duplicated role list, or raise 422 if the combination is invalid."""
    unique = list(dict.fromkeys(roles))
    if primary_role not in unique:
        raise HTTPException(
            422,
            "The primary role must be one of your roles.",
        )
    if any(role not in ROLES for role in unique):
        raise HTTPException(422, "Unknown role.")
    if age_group == "minor" and any(role in ADULT_ONLY_ROLES for role in unique):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Investor and supplier roles are only available to adults.",
        )
    return unique


def _check_password(password: str, email: str) -> None:
    problem = security.password_problem(password, email)
    if problem:
        raise HTTPException(422, problem)


def _new_session(
    db: Session, user: User, user_agent: str | None
) -> tuple[AuthSession, str]:
    token = security.new_token()
    now = utcnow()
    session = AuthSession(
        user_id=user.id,
        token_hash=security.hash_token(token),
        csrf_token=security.new_token(),
        user_agent=(user_agent or "")[:200] or None,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(hours=settings.auth_session_ttl_hours),
    )
    db.add(session)
    return session, token


def register_user(
    db: Session, payload: RegisterRequest, user_agent: str | None
) -> tuple[User, AuthSession, str, str]:
    """Create an account and its first session. Returns (user, session, token, recovery)."""
    roles = validate_roles(payload.age_group, payload.role, [payload.role])
    _check_password(payload.password, payload.email)
    if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "An account with this email already exists."
        )
    now = utcnow()
    recovery_code = security.new_recovery_code()
    user = User(
        email=payload.email,
        display_name=payload.display_name,
        password_hash=security.hash_password(payload.password),
        primary_role=payload.role,
        roles=roles,
        age_group=payload.age_group,
        failed_login_count=0,
        recovery_code_hash=security.hash_recovery_code(recovery_code),
        password_changed_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()
    session, token = _new_session(db, user, user_agent)
    audit(db, "account.registered", user.id, "user", user.id, role=payload.role)
    db.commit()
    return user, session, token, recovery_code


def known_device(db: Session, email: str, token: str | None) -> uuid.UUID | None:
    """The earlier sign-in to this account that this browser's device cookie proves, if any."""
    if not token:
        return None
    return db.scalar(
        select(AuthSession.id)
        .join(User, User.id == AuthSession.user_id)
        .where(
            User.email == email, AuthSession.token_hash == security.hash_token(token)
        )
    )


def login(
    db: Session,
    email: str,
    password: str,
    user_agent: str | None,
    known: bool = False,
) -> tuple[User, AuthSession, str]:
    """`known`: a browser that signed in to this account before. Its attempts are limited on
    their own, so strangers who lock the account do not lock out its owner there."""
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    now = utcnow()
    if user is None:
        security.burn_password_check(password)
        audit(db, "login.failed", reason="unknown_account")
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _BAD_LOGIN)
    if not known and user.locked_until and as_utc(user.locked_until) > now:
        audit(db, "login.blocked", user.id, "user", user.id)
        db.commit()  # frees the row before the slow check
        security.burn_password_check(password)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _LOCKED_MESSAGE)
    locks = False
    if not known:
        # Counted before the slow password check, so attempts sent together all count.
        user.failed_login_count += 1
        locks = user.failed_login_count >= settings.auth_max_failed_logins
        if locks:
            user.locked_until = now + timedelta(minutes=settings.auth_lockout_minutes)
            user.failed_login_count = 0
    db.commit()
    if not security.verify_password(password, user.password_hash):
        if locks:
            audit(db, "account.locked", user.id, "user", user.id)
        audit(db, "login.failed", user.id, "user", user.id)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _BAD_LOGIN)
    if not known:
        user.failed_login_count = 0
        user.locked_until = None
    session, token = _new_session(db, user, user_agent)
    audit(db, "login.succeeded", user.id, "user", user.id)
    db.commit()
    return user, session, token


def resolve_session(db: Session, token: str) -> tuple[AuthSession, User] | None:
    """Return the live session and user for a bearer token, or None if it is not valid."""
    session = db.scalar(
        select(AuthSession).where(AuthSession.token_hash == security.hash_token(token))
    )
    if session is None or session.revoked_at is not None:
        return None
    now = utcnow()
    idle = timedelta(hours=settings.auth_idle_timeout_hours)
    if as_utc(session.expires_at) <= now or now - as_utc(session.last_seen_at) > idle:
        return None
    user = db.get(User, session.user_id)
    if user is None:
        return None
    if now - as_utc(session.last_seen_at) > _TOUCH_INTERVAL:
        session.last_seen_at = now
        db.commit()
    return session, user


def revoke_session(db: Session, session: AuthSession) -> None:
    session.revoked_at = utcnow()
    audit(db, "logout", session.user_id, "user", session.user_id)
    db.commit()


def revoke_all_sessions(
    db: Session, user_id: uuid.UUID, keep: uuid.UUID | None = None
) -> None:
    now = utcnow()
    rows = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)
        )
    )
    for row in rows:
        if row.id != keep:
            row.revoked_at = now


def change_password(
    db: Session,
    user: User,
    current_session: AuthSession,
    current_password: str,
    new_password: str,
) -> None:
    if not security.verify_password(current_password, user.password_hash):
        audit(db, "password.change_failed", user.id, "user", user.id)
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Current password is incorrect.")
    _check_password(new_password, user.email)
    user.password_hash = security.hash_password(new_password)
    user.password_changed_at = utcnow()
    user.updated_at = user.password_changed_at
    revoke_all_sessions(db, user.id, keep=current_session.id)
    audit(db, "password.changed", user.id, "user", user.id)
    db.commit()


def recover_account(
    db: Session,
    email: str,
    recovery_code: str,
    new_password: str,
    user_agent: str | None,
) -> tuple[User, AuthSession, str, str]:
    """Reset a password with the single-use recovery code issued at registration."""
    user = db.scalar(select(User).where(User.email == email))
    supplied = security.hash_recovery_code(recovery_code)
    if (
        user is None
        or user.recovery_code_hash is None
        or not security.constant_time_equal(user.recovery_code_hash, supplied)
    ):
        security.burn_password_check(new_password)
        audit(db, "recovery.failed", user.id if user else None)
        db.commit()
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "The email or recovery code is not valid."
        )
    _check_password(new_password, user.email)
    now = utcnow()
    new_code = security.new_recovery_code()
    user.password_hash = security.hash_password(new_password)
    user.password_changed_at = now
    user.updated_at = now
    user.recovery_code_hash = security.hash_recovery_code(new_code)
    user.failed_login_count = 0
    user.locked_until = None
    revoke_all_sessions(db, user.id)
    session, token = _new_session(db, user, user_agent)
    audit(db, "recovery.succeeded", user.id, "user", user.id)
    db.commit()
    return user, session, token, new_code


def update_roles(db: Session, user: User, payload: RolesUpdateRequest) -> User:
    user.roles = validate_roles(user.age_group, payload.primary_role, payload.roles)
    user.primary_role = payload.primary_role
    user.updated_at = utcnow()
    audit(db, "roles.updated", user.id, "user", user.id, roles=user.roles)
    db.commit()
    return user


def delete_account(db: Session, user: User, password: str) -> None:
    """Permanently remove the account and every venture it owns."""
    if not security.verify_password(password, user.password_hash):
        audit(db, "account.delete_failed", user.id, "user", user.id)
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password is incorrect.")
    # Explicit deletes: SQLite test databases do not enforce ON DELETE CASCADE.
    owned = [
        row for row in db.scalars(select(Startup.id).where(Startup.owner_id == user.id))
    ]
    purge_user(db, user.id)
    from app.services import network  # imported here: it needs this module

    network.purge_user(db, user.id)
    purge_startups(db, owned)
    if owned:
        db.execute(delete(Analysis).where(Analysis.startup_id.in_(owned)))
        db.execute(delete(VentureMember).where(VentureMember.startup_id.in_(owned)))
        db.execute(delete(Startup).where(Startup.id.in_(owned)))
    db.execute(delete(VentureMember).where(VentureMember.user_id == user.id))
    audit(db, "account.deleted", None, "user", user.id, ventures_deleted=len(owned))
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.delete(user)
    db.commit()
