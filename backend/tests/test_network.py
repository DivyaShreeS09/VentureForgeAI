"""The Network: roles, privacy, requests, messages, blocking, moderation and the supplier
quotation that ends in a procurement proposal the founder approves."""

import pytest
from app.analysis import network as rules
from test_support import venture
from tests.test_planning_api import url

N = "/api/v1/network"
PROFILE = {
    "headline": "Barista trainer",
    "skills": ["Coffee", "Training"],
    "industries": ["Food"],
    "location": "Chennai",
    "listed": True,
}


@pytest.fixture
def people(make_user_client):
    return {
        "founder": make_user_client("f@example.com", "founder", display_name="Fiona"),
        "mentor": make_user_client("m@example.com", "mentor", display_name="Mohan"),
        "supplier": make_user_client(
            "s@example.com", "supplier", display_name="Sita Supplies"
        ),
        "investor": make_user_client("i@example.com", "investor", display_name="Ira"),
        "collab": make_user_client(
            "c@example.com", "collaborator", display_name="Chitra"
        ),
    }


def uid(client):
    return client.get("/api/v1/auth/me").json()["user"]["id"]


def test_matching_explains_overlap_without_a_score():
    me = {"industries": ["Food"], "skills": ["Coffee"], "location": "Chennai"}
    other = {"industries": ["food"], "expertise": ["coffee"], "location": "chennai"}
    reasons = rules.explain(me, other)
    assert len(reasons) == 3 and "Both are in chennai." in reasons
    ranked = rules.rank(me, [{"name": "none"}, other])
    assert [r["reasons"] == reasons for r in ranked] == [True]
    assert "score" not in ranked[0]


def test_profiles_are_hidden_until_listed_and_never_show_email(people):
    c = people["collab"]
    c.put(f"{N}/profile", json={**PROFILE, "listed": False})
    assert people["founder"].get(f"{N}/people").json() == []
    saved = c.put(f"{N}/profile", json={"listed": True}).json()
    assert saved["listed"] and "not verified" in saved["verification"]
    found = people["founder"].get(f"{N}/people", params={"role": "collaborator"}).json()
    assert [p["name"] for p in found] == ["Chitra"] and "email" not in found[0]
    matches = people["founder"].get(f"{N}/matches").json()["matches"]
    assert matches == []  # the founder typed nothing, so nothing is claimed
    people["founder"].put(
        f"{N}/profile", json={"skills": ["coffee"], "location": "chennai"}
    )
    matches = people["founder"].get(f"{N}/matches").json()["matches"]
    assert matches and matches[0]["reasons"]


def test_roles_limit_who_can_publish_and_request(people):
    body = {"kind": "supplier", "title": "Espresso machines"}
    assert people["founder"].post(f"{N}/listings", json=body).status_code == 403
    assert people["supplier"].post(f"{N}/listings", json=body).status_code == 201
    mentor_ask = {"kind": "mentorship", "subject": "Please mentor me"}
    assert people["supplier"].post(f"{N}/requests", json=mentor_ask).status_code == 404
    got = people["founder"].post(
        f"{N}/requests", json={**mentor_ask, "recipient_id": uid(people["mentor"])}
    )
    assert got.status_code == 201
    wrong = {**mentor_ask, "recipient_id": uid(people["supplier"])}
    assert people["founder"].post(f"{N}/requests", json=wrong).status_code == 422


def test_listing_search_archive_and_report_moderation(people, monkeypatch):
    s, f = people["supplier"], people["founder"]
    listing = s.post(
        f"{N}/listings",
        json={"kind": "supplier", "title": "Espresso machines", "industries": ["Food"]},
    ).json()
    assert [x["title"] for x in f.get(f"{N}/listings", params={"q": "espresso"}).json()]
    assert f.get(f"{N}/listings", params={"industry": "steel"}).json() == []
    assert (
        f.patch(f"{N}/listings/{listing['id']}", json={"title": "x" * 5}).status_code
        == 404
    )
    report = f.post(
        f"{N}/reports",
        json={
            "target_type": "listing",
            "target_id": listing["id"],
            "reason": "Looks fake",
        },
    ).json()
    assert f.get(f"{N}/moderation/reports").status_code == 403
    monkeypatch.setattr("app.core.config.settings.moderator_emails", ["f@example.com"])
    assert len(f.get(f"{N}/moderation/reports").json()) == 1
    f.post(f"{N}/moderation/reports/{report['id']}/remove")
    assert f.get(f"{N}/listings").json() == []
    assert s.get(f"{N}/listings/mine").json()[0]["status"] == "removed"
    assert (
        s.patch(f"{N}/listings/{listing['id']}", json={"status": "active"}).status_code
        == 409
    )


def test_venture_summaries_name_no_venture_and_investors_express_interest(people):
    f, i = people["founder"], people["investor"]
    sid = venture(f)
    draft = f.get(f"{N}/summary-draft/{sid}")
    assert draft.status_code == 200
    assert i.get(f"{N}/summary-draft/{sid}").status_code == 404
    listing = f.post(
        f"{N}/listings",
        json={
            "kind": "venture_summary",
            "title": "Campus cafe",
            "startup_id": sid,
            "details": {"problem": "Late-night study food", "traction": "None yet"},
        },
    ).json()
    assert listing["startup_id"] is None
    seen = i.get(f"{N}/listings", params={"kind": "venture_summary"}).json()
    assert seen[0]["details"]["problem"] == "Late-night study food"
    sent = i.post(
        f"{N}/requests",
        json={"kind": "interest", "listing_id": listing["id"], "subject": "Interested"},
    )
    assert sent.status_code == 201
    other = people["collab"].post(
        f"{N}/requests",
        json={
            "kind": "interest",
            "listing_id": listing["id"],
            "subject": "Hello there",
        },
    )
    assert other.status_code == 403
    # An investor cannot be given a venture through a request.
    rid = sent.json()["id"]
    f.post(f"{N}/requests/{rid}/respond/accept")
    shared = f.post(f"{N}/requests/{rid}/share", json={"startup_id": sid})
    assert shared.status_code == 422


def test_requests_messages_are_private_and_blocking_stops_contact(people):
    f, m, s = people["founder"], people["mentor"], people["supplier"]
    req = f.post(
        f"{N}/requests",
        json={"kind": "mentorship", "recipient_id": uid(m), "subject": "Mentor me"},
    ).json()
    rid = req["id"]
    assert s.get(f"{N}/requests/{rid}").status_code == 404
    assert s.get(f"{N}/requests/{rid}/messages").status_code == 404
    assert (
        s.post(f"{N}/requests/{rid}/messages", json={"body": "hi"}).status_code == 404
    )
    f.post(f"{N}/requests/{rid}/messages", json={"body": "Hello Mohan"})
    assert m.get(f"{N}/requests").json()[0]["unread"] == 1
    thread = m.get(f"{N}/requests/{rid}/messages").json()
    assert thread[0]["body"] == "Hello Mohan" and not thread[0]["mine"]
    assert m.get(f"{N}/requests").json()[0]["unread"] == 0
    assert f.get(f"{N}/requests/{rid}/messages").json()[0]["read"] is True
    m.put(f"{N}/blocks/{uid(f)}")
    assert f.post(f"{N}/requests/{rid}/messages", json={"body": "?"}).status_code == 403
    again = {"kind": "mentorship", "recipient_id": uid(m), "subject": "Again please"}
    assert f.post(f"{N}/requests", json=again).status_code == 403
    m.delete(f"{N}/blocks/{uid(f)}")
    assert f.post(f"{N}/requests", json=again).status_code == 201


def test_mentor_reviews_only_after_the_founder_shares(people):
    f, m = people["founder"], people["mentor"]
    sid = venture(f)
    rid = f.post(
        f"{N}/requests",
        json={
            "kind": "mentorship",
            "recipient_id": uid(m),
            "startup_id": sid,
            "subject": "Review my cafe",
        },
    ).json()["id"]
    assert m.get(url(sid, "execution")).status_code == 404
    assert (
        f.post(f"{N}/requests/{rid}/respond/accept").status_code == 409
    )  # not the recipient
    assert (
        m.post(f"{N}/requests/{rid}/feedback", json={"strengths": "x"}).status_code
        == 403
    )
    assert m.post(f"{N}/requests/{rid}/respond/accept").status_code == 200
    assert m.get(url(sid, "execution")).status_code == 404  # accepting shares nothing
    assert (
        f.post(
            f"{N}/requests/{rid}/share", json={"startup_id": sid, "access": "editor"}
        ).status_code
        == 422
    )
    assert (
        f.post(f"{N}/requests/{rid}/share", json={"startup_id": sid}).status_code == 200
    )
    assert m.get(url(sid, "execution")).status_code == 200
    assert m.post(url(sid, "execution/start"), json={"brief": {}}).status_code == 403
    done = m.post(
        f"{N}/requests/{rid}/feedback",
        json={"strengths": "Clear idea", "next_steps": "Test pricing"},
    )
    assert done.status_code == 201
    assert (
        f.get(f"{N}/requests/{rid}/feedback").json()[0]["next_steps"] == "Test pricing"
    )


def test_a_supplier_quote_reaches_procurement_only_with_founder_approval(people):
    f, s = people["founder"], people["supplier"]
    sid = venture(f)
    ask = {
        "kind": "quotation",
        "recipient_id": uid(s),
        "startup_id": sid,
        "subject": "Espresso machine",
        "payload": {"item": "Espresso machine", "quantity": 1},
    }
    assert f.post(f"{N}/requests", json={**ask, "payload": {}}).status_code == 422
    rid = f.post(f"{N}/requests", json=ask).json()["id"]
    assert (
        f.post(f"{N}/requests/{rid}/quote", json={"unit_price": 1}).status_code == 403
    )
    assert (
        f.post(f"{N}/requests/{rid}/respond/accept").status_code == 409
    )  # nothing quoted yet
    quoted = s.post(
        f"{N}/requests/{rid}/quote", json={"unit_price": 85000, "lead_time_days": 14}
    )
    assert quoted.json()["payload"]["quote"]["verified"] is False
    assert (
        f.post(
            f"{N}/requests/{rid}/to-procurement", json={"procurement_version": 0}
        ).status_code
        == 409
    )
    assert f.post(f"{N}/requests/{rid}/respond/accept").status_code == 200
    assert f.get(url(sid, "procurement")).json()["saved"] is None
    stale = f.post(
        f"{N}/requests/{rid}/to-procurement", json={"procurement_version": 5}
    )
    assert stale.status_code == 409
    ok = f.post(f"{N}/requests/{rid}/to-procurement", json={"procurement_version": 0})
    assert ok.status_code == 200, ok.text
    saved = f.get(url(sid, "procurement")).json()
    option = saved["document"]["items"][0]["options"][0]
    assert option["source"] == "quote" and option["supplier"] == "Sita Supplies"
    assert "not independently verified" in option["note"]
    twice = f.post(
        f"{N}/requests/{rid}/to-procurement", json={"procurement_version": 1}
    )
    assert twice.status_code == 409


def test_request_rate_limit(people, monkeypatch):
    monkeypatch.setitem(
        __import__("app.services.rate_limit", fromlist=["RULES"]).RULES,
        "network",
        (2, 3600),
    )
    mentor = uid(people["mentor"])
    for n in range(2):
        body = {
            "kind": "mentorship",
            "recipient_id": mentor,
            "subject": f"Ask {n} please",
        }
        assert people["founder"].post(f"{N}/requests", json=body).status_code == 201
    body = {"kind": "mentorship", "recipient_id": mentor, "subject": "One more"}
    assert people["founder"].post(f"{N}/requests", json=body).status_code == 429


def test_assistant_tools_read_saved_records_and_respect_viewers(people, db_session):
    import asyncio
    import uuid

    from app.assistant import tools
    from app.models.user import User
    from sqlalchemy import select

    f, s = people["founder"], people["supplier"]
    sid = venture(f)
    user = db_session.scalar(select(User).where(User.email == "f@example.com"))
    ctx = tools.ToolContext(
        db=db_session, startup_id=uuid.UUID(sid), user=user, can_write=True
    )
    empty = asyncio.run(tools.execute(ctx, "execution_overview", {}))
    assert "No execution record" in empty.output.summary
    f.post(url(sid, "execution/start"), json={"brief": {"goals": ["Open the shop"]}})
    f.post(url(sid, "execution/proposal/approve"), json={"base_version": 0})
    ops = [{"op": "add_item", "collection": "tasks", "item": {"title": "Sign lease"}}]
    drafted = asyncio.run(tools.execute(ctx, "edit_execution", {"operations": ops}))
    assert drafted.status == "ok", drafted.error
    assert "proposal only" in drafted.output.summary
    assert f.get(url(sid, "execution")).json()["proposal"] is not None
    viewer = tools.ToolContext(
        db=db_session, startup_id=uuid.UUID(sid), user=user, can_write=False
    )
    refused = asyncio.run(tools.execute(viewer, "edit_execution", {"operations": ops}))
    assert refused.status == "error"
    strategy = {
        "target_customer": "Students at the nearby college",
        "problem": "No quiet study cafe nearby",
        "offer": "Study cafe with cheap coffee",
        "differentiation": "Open late with power sockets",
        "business_model": "Coffee and snacks at a low ticket size",
        "assumptions": [{"text": "Students stay two hours", "basis": "assumption"}],
        "experiments": ["Sell coffee from a stall for a week"],
    }
    drafted = asyncio.run(tools.execute(ctx, "draft_strategy", strategy))
    assert drafted.status == "ok", drafted.error
    assert "proposal only" in drafted.output.summary
    assert (
        asyncio.run(tools.execute(viewer, "draft_strategy", strategy)).status == "error"
    )
    f.post(
        f"{N}/requests",
        json={
            "kind": "quotation",
            "recipient_id": uid(s),
            "startup_id": sid,
            "subject": "Grinder",
            "payload": {"item": "Grinder"},
        },
    )
    overview = asyncio.run(tools.execute(ctx, "network_overview", {}))
    assert "Grinder" in overview.output.summary


def test_deleting_an_account_removes_its_network_data(people, db_session):
    from app.models.network import (
        NetworkListing,
        NetworkMessage,
        NetworkProfile,
        NetworkRequest,
    )
    from sqlalchemy import func, select
    from test_support import TEST_PASSWORD

    s, f = people["supplier"], people["founder"]
    s.put(f"{N}/profile", json=PROFILE)
    s.post(f"{N}/listings", json={"kind": "supplier", "title": "Espresso machines"})
    rid = f.post(
        f"{N}/requests",
        json={
            "kind": "quotation",
            "recipient_id": uid(s),
            "startup_id": venture(f),
            "subject": "Grinder",
            "payload": {"item": "Grinder"},
        },
    ).json()["id"]
    f.post(f"{N}/requests/{rid}/messages", json={"body": "hello"})
    gone = s.post("/api/v1/auth/delete-account", json={"password": TEST_PASSWORD})
    assert gone.status_code == 204, gone.text
    for model in (NetworkProfile, NetworkListing, NetworkRequest, NetworkMessage):
        assert db_session.scalar(select(func.count()).select_from(model)) == 0
    assert f.get(f"{N}/requests").json() == []


def test_nobody_can_send_a_request_to_themselves(people):
    """From an audit: a founder was offered to collaborate on their own listing."""
    f = people["founder"]
    made = f.post(
        f"{N}/listings", json={"kind": "collaboration", "title": "A designer needed"}
    )
    assert made.status_code == 201, made.text
    ask = {"kind": "collaboration", "subject": "Work with me"}
    for to in ({"listing_id": made.json()["id"]}, {"recipient_id": uid(f)}):
        got = f.post(f"{N}/requests", json={**ask, **to})
        assert got.status_code == 422 and "your own" in got.json()["detail"]
