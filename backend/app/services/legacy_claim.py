"""Assigning ventures created before accounts existed to an account.

Deliberately not exposed through the API: only someone with direct database access (the
operator of this installation, via scripts/claim_legacy_ventures.py) can do it, and it always
names an existing account and specific ventures. Nothing is ever claimed automatically.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analysis import Analysis
from app.models.startup import Startup
from app.models.user import User
from app.services.auth_service import audit


@dataclass(frozen=True)
class OrphanVenture:
    id: uuid.UUID
    name: str
    created_at: datetime
    analyses: int


def list_orphans(db: Session) -> list[OrphanVenture]:
    counts = dict(
        db.execute(
            select(Analysis.startup_id, func.count()).group_by(Analysis.startup_id)
        ).all()
    )
    rows = db.scalars(
        select(Startup).where(Startup.owner_id.is_(None)).order_by(Startup.created_at)
    )
    return [
        OrphanVenture(s.id, s.name, s.created_at, counts.get(s.id, 0)) for s in rows
    ]


def claim(db: Session, email: str, startup_ids: list[uuid.UUID]) -> list[OrphanVenture]:
    """Give the named ownerless ventures to the account with `email`.

    Raises ValueError for an unknown account, an unknown id, or a venture that already has an
    owner (so an existing venture can never be taken over this way). All-or-nothing.
    """
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        raise ValueError(f"No account uses {email!r}.")
    if not startup_ids:
        raise ValueError("Name at least one venture.")
    claimed: list[OrphanVenture] = []
    for startup_id in dict.fromkeys(startup_ids):
        startup = db.get(Startup, startup_id)
        if startup is None:
            raise ValueError(f"Venture {startup_id} does not exist.")
        if startup.owner_id is not None:
            raise ValueError(f"Venture {startup_id} already has an owner.")
        startup.owner_id = user.id
        count = db.scalar(
            select(func.count())
            .select_from(Analysis)
            .where(Analysis.startup_id == startup.id)
        )
        claimed.append(
            OrphanVenture(startup.id, startup.name, startup.created_at, count)
        )
        audit(db, "venture.legacy_claimed", user.id, "startup", startup.id)
    db.commit()
    return claimed
