"""Venture listing, sharing and deletion."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.assistant.purge import purge_startups
from app.models.analysis import Analysis
from app.models.startup import Startup, VentureMember
from app.models.user import User
from app.schemas.sharing import MemberResponse, StartupSummary
from app.services.auth_service import audit, utcnow


def list_visible_startups(
    db: Session, user: User, limit: int, offset: int
) -> list[StartupSummary]:
    shared_ids = select(VentureMember.startup_id).where(
        VentureMember.user_id == user.id
    )
    rows = db.scalars(
        select(Startup)
        .where(or_(Startup.owner_id == user.id, Startup.id.in_(shared_ids)))
        .order_by(Startup.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    access = {
        m.startup_id: m.access
        for m in db.scalars(
            select(VentureMember).where(VentureMember.user_id == user.id)
        )
    }
    return [
        StartupSummary(
            id=s.id,
            name=s.name,
            created_at=s.created_at,
            access="owner" if s.owner_id == user.id else access.get(s.id, "viewer"),
        )
        for s in rows
    ]


def list_members(db: Session, startup_id: uuid.UUID) -> list[MemberResponse]:
    rows = db.execute(
        select(VentureMember, User)
        .join(User, User.id == VentureMember.user_id)
        .where(VentureMember.startup_id == startup_id)
        .order_by(VentureMember.created_at)
    ).all()
    return [_member_response(member, user) for member, user in rows]


def _member_response(member: VentureMember, user: User) -> MemberResponse:
    return MemberResponse(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        primary_role=user.primary_role,
        access=member.access,
        created_at=member.created_at,
    )


def grant_access(
    db: Session, startup: Startup, owner: User, email: str, access: str
) -> MemberResponse:
    target = db.scalar(select(User).where(User.email == email))
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No account uses that email.")
    if target.id == owner.id:
        raise HTTPException(422, "You already own this venture.")
    member = db.scalar(
        select(VentureMember).where(
            VentureMember.startup_id == startup.id, VentureMember.user_id == target.id
        )
    )
    if member is None:
        member = VentureMember(
            startup_id=startup.id,
            user_id=target.id,
            access=access,
            granted_by=owner.id,
            created_at=utcnow(),
        )
        db.add(member)
    else:
        member.access = access
    audit(
        db,
        "venture.shared",
        owner.id,
        "startup",
        startup.id,
        member=str(target.id),
        access=access,
    )
    db.commit()
    return _member_response(member, target)


def revoke_access(
    db: Session, startup: Startup, actor: User, member_id: uuid.UUID
) -> None:
    member = db.scalar(
        select(VentureMember).where(
            VentureMember.startup_id == startup.id, VentureMember.user_id == member_id
        )
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    db.delete(member)
    audit(
        db, "venture.unshared", actor.id, "startup", startup.id, member=str(member_id)
    )
    db.commit()


def delete_startup(db: Session, startup: Startup, actor: User) -> None:
    """Permanently delete a venture, its analyses and its sharing records."""
    # Explicit deletes: SQLite test databases do not enforce ON DELETE CASCADE.
    db.execute(delete(Analysis).where(Analysis.startup_id == startup.id))
    db.execute(delete(VentureMember).where(VentureMember.startup_id == startup.id))
    purge_startups(db, [startup.id])
    audit(db, "venture.deleted", actor.id, "startup", startup.id)
    db.delete(startup)
    db.commit()
