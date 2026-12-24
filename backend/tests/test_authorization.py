"""Resource-level authorization: ownership, sharing levels and cross-user isolation."""

import uuid

import pytest
from app.models.analysis import Analysis
from app.models.startup import Startup, VentureMember
from app.services.auth_service import utcnow
from sqlalchemy import select
from test_support import wait_for_terminal_analysis

STARTUP = {
    "name": "Nova",
    "description": "A subscription analytics dashboard for small retail teams.",
}
MISSING = "00000000-0000-0000-0000-000000000000"


def _venture(owner) -> str:
    response = owner.post("/api/v1/startups", json=STARTUP)
    assert response.status_code == 201
    return response.json()["id"]


def _share(owner, startup_id, email, access="viewer"):
    return owner.put(
        f"/api/v1/startups/{startup_id}/members",
        json={"email": email, "access": access},
    )


@pytest.fixture
def people(make_user_client):
    return {
        "owner": make_user_client("owner@example.com"),
        "other": make_user_client("other@example.com"),
        "mentor": make_user_client("mentor@example.com", role="mentor"),
    }


# --- every protected route requires a session ----------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/startups"),
        ("post", "/startups"),
        ("get", f"/startups/{MISSING}"),
        ("delete", f"/startups/{MISSING}"),
        ("post", f"/startups/{MISSING}/analyze"),
        ("get", f"/startups/{MISSING}/export"),
        ("get", f"/startups/{MISSING}/members"),
        ("put", f"/startups/{MISSING}/members"),
        ("get", f"/analyses/{MISSING}"),
        ("get", f"/analyses/{MISSING}/events"),
        ("post", f"/analyses/{MISSING}/industry-correction"),
        ("patch", f"/analyses/{MISSING}/revenue-assumptions"),
        ("post", "/predict/industry"),
        ("get", "/auth/me"),
        ("post", "/auth/logout"),
    ],
)
def test_protected_routes_reject_anonymous_callers(anonymous_client, method, path):
    response = getattr(anonymous_client, method)(f"/api/v1{path}")
    assert response.status_code == 401


@pytest.mark.parametrize("path", ["/health", "/taxonomy", "/models/status"])
def test_public_routes_stay_public(anonymous_client, path):
    assert anonymous_client.get(f"/api/v1{path}").status_code == 200


# --- isolation between users ---------------------------------------------------------


def test_another_user_cannot_read_or_change_a_venture(people):
    startup_id = _venture(people["owner"])
    other = people["other"]
    assert other.get(f"/api/v1/startups/{startup_id}").status_code == 404
    assert other.post(f"/api/v1/startups/{startup_id}/analyze").status_code == 404
    assert other.get(f"/api/v1/startups/{startup_id}/export").status_code == 404
    assert other.delete(f"/api/v1/startups/{startup_id}").status_code == 404
    assert other.get(f"/api/v1/startups/{startup_id}/members").status_code == 404
    assert _share(other, startup_id, "other@example.com").status_code == 404
    assert other.get("/api/v1/startups").json() == []


def test_unauthorized_responses_do_not_reveal_whether_a_venture_exists(people):
    startup_id = _venture(people["owner"])
    other = people["other"]
    real = other.get(f"/api/v1/startups/{startup_id}")
    fake = other.get(f"/api/v1/startups/{uuid.uuid4()}")
    assert real.status_code == fake.status_code == 404
    assert real.json() == fake.json()


def test_another_user_cannot_touch_an_analysis(people):
    owner, other = people["owner"], people["other"]
    startup_id = _venture(owner)
    analysis = owner.post(f"/api/v1/startups/{startup_id}/analyze").json()
    done = wait_for_terminal_analysis(owner, analysis["id"])
    assert done["status"] == "COMPLETED"
    base = f"/api/v1/analyses/{analysis['id']}"
    assert other.get(base).status_code == 404
    assert other.get(f"{base}/events").status_code == 404
    assert (
        other.post(
            f"{base}/industry-correction",
            json={"primary_domain": "EdTech"},
        ).status_code
        == 404
    )
    assert (
        other.patch(
            f"{base}/revenue-assumptions", json={"initial_customers": 5}
        ).status_code
        == 404
    )


def test_ventures_created_before_accounts_existed_are_unreachable(people, db_session):
    orphan = Startup(
        name="Legacy",
        description="A venture stored before accounts existed.",
        funding_answers={},
        company_metrics={},
        revenue_assumptions={},
        market_evidence={},
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db_session.add(orphan)
    db_session.commit()
    assert people["owner"].get(f"/api/v1/startups/{orphan.id}").status_code == 404
    assert people["owner"].get("/api/v1/startups").json() == []


def test_the_client_cannot_choose_the_venture_owner(people, db_session):
    owner = people["owner"]
    response = owner.post(
        "/api/v1/startups", json={**STARTUP, "owner_id": str(uuid.uuid4())}
    )
    assert response.status_code == 201
    stored = db_session.scalar(select(Startup))
    assert stored.owner_id is not None
    assert owner.get(f"/api/v1/startups/{response.json()['id']}").status_code == 200


# --- sharing -------------------------------------------------------------------------


def test_viewer_can_read_but_not_modify(people):
    owner, mentor = people["owner"], people["mentor"]
    startup_id = _venture(owner)
    granted = _share(owner, startup_id, "mentor@example.com", "viewer")
    assert granted.status_code == 200
    assert granted.json()["access"] == "viewer"
    assert mentor.get(f"/api/v1/startups/{startup_id}").status_code == 200
    assert mentor.get(f"/api/v1/startups/{startup_id}/export").status_code == 200
    assert mentor.post(f"/api/v1/startups/{startup_id}/analyze").status_code == 403
    assert mentor.delete(f"/api/v1/startups/{startup_id}").status_code == 403
    assert mentor.get(f"/api/v1/startups/{startup_id}/members").status_code == 403
    assert _share(mentor, startup_id, "other@example.com").status_code == 403


def test_editor_can_run_and_adjust_an_analysis_but_not_share_or_delete(people):
    owner, mentor = people["owner"], people["mentor"]
    startup_id = _venture(owner)
    _share(owner, startup_id, "mentor@example.com", "editor")
    analysis = mentor.post(f"/api/v1/startups/{startup_id}/analyze")
    assert analysis.status_code == 201
    wait_for_terminal_analysis(mentor, analysis.json()["id"])
    patched = mentor.patch(
        f"/api/v1/analyses/{analysis.json()['id']}/revenue-assumptions",
        json={"initial_customers": 10},
    )
    assert patched.status_code == 200
    assert mentor.delete(f"/api/v1/startups/{startup_id}").status_code == 403
    assert _share(mentor, startup_id, "other@example.com").status_code == 403
    # The owner still sees the editor's analysis.
    assert owner.get(f"/api/v1/analyses/{analysis.json()['id']}").status_code == 200


def test_sharing_with_one_person_does_not_expose_the_venture_to_others(people):
    owner = people["owner"]
    startup_id = _venture(owner)
    _share(owner, startup_id, "mentor@example.com")
    assert people["other"].get(f"/api/v1/startups/{startup_id}").status_code == 404


def test_revoking_access_takes_effect_immediately(people):
    owner, mentor = people["owner"], people["mentor"]
    startup_id = _venture(owner)
    member = _share(owner, startup_id, "mentor@example.com").json()
    assert mentor.get(f"/api/v1/startups/{startup_id}").status_code == 200
    removed = owner.delete(f"/api/v1/startups/{startup_id}/members/{member['user_id']}")
    assert removed.status_code == 204
    assert mentor.get(f"/api/v1/startups/{startup_id}").status_code == 404


def test_a_member_can_leave_but_not_remove_others(people):
    owner, mentor, other = people["owner"], people["mentor"], people["other"]
    startup_id = _venture(owner)
    mentor_row = _share(owner, startup_id, "mentor@example.com").json()
    other_row = _share(owner, startup_id, "other@example.com").json()
    blocked = mentor.delete(
        f"/api/v1/startups/{startup_id}/members/{other_row['user_id']}"
    )
    assert blocked.status_code == 403
    left = mentor.delete(
        f"/api/v1/startups/{startup_id}/members/{mentor_row['user_id']}"
    )
    assert left.status_code == 204
    assert mentor.get(f"/api/v1/startups/{startup_id}").status_code == 404
    assert other.get(f"/api/v1/startups/{startup_id}").status_code == 200


def test_sharing_validates_the_target_and_can_change_the_level(people):
    owner = people["owner"]
    startup_id = _venture(owner)
    assert _share(owner, startup_id, "ghost@example.com").status_code == 404
    assert _share(owner, startup_id, "owner@example.com").status_code == 422
    assert _share(owner, startup_id, "mentor@example.com", "viewer").status_code == 200
    upgraded = _share(owner, startup_id, "mentor@example.com", "editor")
    assert upgraded.json()["access"] == "editor"
    listed = owner.get(f"/api/v1/startups/{startup_id}/members").json()
    assert [m["email"] for m in listed] == ["mentor@example.com"]
    assert (
        owner.put(
            f"/api/v1/startups/{startup_id}/members",
            json={"email": "mentor@example.com", "access": "owner"},
        ).status_code
        == 422
    )


def test_listing_shows_owned_and_shared_ventures_with_access_labels(people):
    owner, mentor = people["owner"], people["mentor"]
    own = mentor.post("/api/v1/startups", json={**STARTUP, "name": "Mine"}).json()["id"]
    shared = _venture(owner)
    _share(owner, shared, "mentor@example.com", "viewer")
    listing = mentor.get("/api/v1/startups").json()
    assert {(row["id"], row["access"]) for row in listing} == {
        (own, "owner"),
        (shared, "viewer"),
    }
    assert len(mentor.get("/api/v1/startups?limit=1").json()) == 1
    assert mentor.get("/api/v1/startups?limit=0").status_code == 422


# --- deletion and export -------------------------------------------------------------


def test_owner_deletion_removes_venture_analyses_and_sharing(people, db_session):
    owner = people["owner"]
    startup_id = _venture(owner)
    _share(owner, startup_id, "mentor@example.com")
    analysis = owner.post(f"/api/v1/startups/{startup_id}/analyze").json()
    wait_for_terminal_analysis(owner, analysis["id"])
    assert owner.delete(f"/api/v1/startups/{startup_id}").status_code == 204
    assert owner.get(f"/api/v1/startups/{startup_id}").status_code == 404
    assert owner.get(f"/api/v1/analyses/{analysis['id']}").status_code == 404
    assert db_session.scalar(select(Analysis)) is None
    assert db_session.scalar(select(VentureMember)) is None


def test_export_contains_the_venture_and_its_analyses_as_a_download(people):
    owner = people["owner"]
    startup_id = _venture(owner)
    analysis = owner.post(f"/api/v1/startups/{startup_id}/analyze").json()
    wait_for_terminal_analysis(owner, analysis["id"])
    response = owner.get(f"/api/v1/startups/{startup_id}/export")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    document = response.json()
    assert document["startup"]["id"] == startup_id
    assert [a["id"] for a in document["analyses"]] == [analysis["id"]]
