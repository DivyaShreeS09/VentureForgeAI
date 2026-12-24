"""Pre-authentication ventures are only ever claimed explicitly, by id, for an existing account."""

import uuid

import pytest
from app.models.startup import Startup
from app.models.user import AuditEvent
from app.services import legacy_claim
from app.services.auth_service import utcnow
from sqlalchemy import select


def _orphan(db, name="Legacy cafe") -> Startup:
    startup = Startup(
        name=name,
        description="A venture stored before accounts existed.",
        funding_answers={},
        company_metrics={},
        revenue_assumptions={},
        market_evidence={},
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(startup)
    db.commit()
    return startup


def test_registering_never_adopts_orphaned_ventures(client, db_session):
    orphan = _orphan(db_session)
    assert db_session.get(Startup, orphan.id).owner_id is None
    assert client.get("/api/v1/startups").json() == []


def test_claim_assigns_only_the_named_ventures_and_is_audited(client, db_session):
    wanted, other = _orphan(db_session, "Mine"), _orphan(db_session, "Not mine")
    listed = legacy_claim.list_orphans(db_session)
    assert {o.name for o in listed} == {"Mine", "Not mine"}

    done = legacy_claim.claim(db_session, "Founder@Example.com", [wanted.id, wanted.id])

    assert [o.name for o in done] == ["Mine"]
    assert db_session.get(Startup, wanted.id).owner_id is not None
    assert db_session.get(Startup, other.id).owner_id is None
    assert [v["name"] for v in client.get("/api/v1/startups").json()] == ["Mine"]
    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.action == "venture.legacy_claimed")
    )
    assert event.target_id == str(wanted.id)


def test_claim_refuses_unknown_accounts_ids_and_owned_ventures(client, db_session):
    orphan = _orphan(db_session)
    with pytest.raises(ValueError, match="No account"):
        legacy_claim.claim(db_session, "nobody@example.com", [orphan.id])
    with pytest.raises(ValueError, match="does not exist"):
        legacy_claim.claim(db_session, "founder@example.com", [uuid.uuid4()])
    with pytest.raises(ValueError, match="at least one"):
        legacy_claim.claim(db_session, "founder@example.com", [])
    legacy_claim.claim(db_session, "founder@example.com", [orphan.id])
    with pytest.raises(ValueError, match="already has an owner"):
        legacy_claim.claim(db_session, "founder@example.com", [orphan.id])
    assert db_session.get(Startup, orphan.id) is not None


def test_a_failed_claim_changes_nothing(client, db_session):
    good = _orphan(db_session)
    with pytest.raises(ValueError):
        legacy_claim.claim(db_session, "founder@example.com", [good.id, uuid.uuid4()])
    db_session.rollback()
    assert db_session.get(Startup, good.id).owner_id is None
