"""What each role sees on its home page, and the role-specific actions behind it."""

import pytest
from test_support import at, venture
from tests.test_evidence import PDF, upload
from tests.test_network import N, people, uid  # noqa: F401  (people is a fixture)
from tests.test_planning_api import url

PLAN = {
    "inputs": {
        "price_per_unit": 100,
        "variable_cost_per_unit": 40,
        "units_per_month": 900,
        "monthly_fixed_costs": [{"name": "Rent", "amount": 30000}],
    }
}


def home(client, role=""):
    response = client.get("/api/v1/home", params={"role": role})
    assert response.status_code == 200, response.text
    return {s["title"]: s["entries"] for s in response.json()["sections"]}


def listing(client, kind, title, **more):
    body = {"kind": kind, "title": title, **more}
    response = client.post(f"{N}/listings", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def ask(client, kind, **more):
    body = {"kind": kind, "subject": f"About {kind}", **more}
    response = client.post(f"{N}/requests", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def answer(client, request_id, action="accept"):
    return client.post(f"{N}/requests/{request_id}/respond/{action}")


def test_every_role_has_its_own_home_and_starts_empty(people):  # noqa: F811
    seen = {name: tuple(home(client)) for name, client in people.items()}
    assert len(set(seen.values())) == len(people)
    for client in people.values():
        assert not [e for entries in home(client).values() for e in entries]
    refused = people["mentor"].get("/api/v1/home", params={"role": "investor"})
    assert refused.status_code == 403


def test_a_collaborator_sees_work_assigned_in_shared_ventures_only(people):  # noqa: F811
    founder, collab = people["founder"], people["collab"]
    sid = venture(founder)
    tasks = [
        {"id": "a", "title": "Design the menu", "assignee": "chitra"},
        {"id": "b", "title": "Sign the lease", "assignee": "Fiona"},
        {"id": "c", "title": "Old work", "assignee": "Chitra", "status": "done"},
    ]
    founder.put(url(sid, "execution"), json={"document": {"tasks": tasks}})
    assert home(collab)["Assigned to you"] == []
    rid = ask(founder, "collaboration", recipient_id=uid(collab))
    answer(collab, rid)
    founder.post(
        f"{N}/requests/{rid}/share", json={"startup_id": sid, "access": "editor"}
    )
    page = home(collab)
    assert [e["title"] for e in page["Assigned to you"]] == ["Design the menu"]
    shared = page["Ventures shared with you"][0]
    assert shared["state"] == "can edit" and shared["detail"] == "1 of 3 tasks done"


def test_a_researcher_sees_matching_needs_first(people, make_user_client):  # noqa: F811
    researcher = make_user_client("r@example.com", "researcher", display_name="Ravi")
    listing(people["founder"], "collaboration", "Need a chemist", skills=["Chemistry"])
    listing(people["founder"], "collaboration", "Need a driver", skills=["Driving"])
    researcher.put(
        f"{N}/profile",
        json={"expertise": ["chemistry"], "publications": [{"title": "On salts"}]},
    )
    page = home(researcher)
    first, second = page["Commercialisation opportunities"]
    assert (
        first["title"] == "Need a chemist" and "overlap: chemistry" in first["detail"]
    )
    assert second["title"] == "Need a driver"
    assert page["Your publications"][0]["title"] == "On salts"
    assert "industries" in page["Your research profile"][0]["detail"]


def test_a_mentor_follows_what_became_of_their_feedback(people):  # noqa: F811
    founder, mentor = people["founder"], people["mentor"]
    rid = ask(founder, "mentorship", recipient_id=uid(mentor))
    assert len(home(mentor)["Mentorship requests"]) == 1
    answer(mentor, rid)
    given = mentor.post(
        f"{N}/requests/{rid}/feedback", json={"next_steps": "Call five"}
    )
    assert home(founder)["Mentor feedback to act on"][0]["detail"] == "Call five"
    assert "given 1, acted on 0" in home(mentor)["People you mentor"][0]["detail"]
    mark = f"{N}/requests/{rid}/feedback/{given.json()['id']}"
    assert mentor.put(mark, json={"acted_on": True}).status_code == 403
    assert people["collab"].put(mark, json={"acted_on": True}).status_code == 404
    assert founder.put(mark, json={"acted_on": True}).json()["acted_on_at"]
    assert home(founder)["Mentor feedback to act on"] == []
    assert "given 1, acted on 1" in home(mentor)["People you mentor"][0]["detail"]


@pytest.fixture
def summary(people):  # noqa: F811
    founder = people["founder"]
    sid = venture(founder)
    lid = listing(founder, "venture_summary", "A campus cafe", startup_id=sid)
    return sid, lid


def test_an_investor_reviews_only_what_the_founder_approved(people, summary):  # noqa: F811
    founder, investor = people["founder"], people["investor"]
    sid, lid = summary
    pack = f"{N}/listings/{lid}/review-pack"
    assert founder.put(pack, json={"finance": True}).status_code == 409  # no plan yet
    founder.put(url(sid, "finance"), json=PLAN)
    shown = upload(founder, sid, "pilot.pdf").json()["id"]
    private = upload(founder, sid, "private.pdf").json()["id"]
    assert investor.put(pack, json={}).status_code == 404
    saved = founder.put(pack, json={"finance": True, "evidence": [shown]})
    assert saved.status_code == 200, saved.text

    assert home(investor)["Founder-approved summaries"][0]["title"] == "A campus cafe"
    public = investor.get(f"{N}/listings/{lid}").json()
    assert "review_pack" not in public and public["startup_id"] is None
    rid = ask(investor, "interest", listing_id=lid)
    review = f"{N}/requests/{rid}/review-pack"
    assert investor.get(review).status_code == 403  # the founder has not accepted
    assert investor.get(f"{review}/{shown}/file").status_code == 403
    answer(founder, rid)
    assert len(home(investor)["Ready to review"]) == 1
    seen = investor.get(review).json()
    assert seen["finance"]["break_even"]["units_per_month"] == 500
    assert [f["filename"] for f in seen["evidence"]] == ["pilot.pdf"]
    assert investor.get(f"{review}/{shown}/file").content == PDF
    assert investor.get(f"{review}/{private}/file").status_code == 404
    assert people["collab"].get(review).status_code == 404
    assert investor.get(f"/api/v1/startups/{sid}").status_code == 404

    # Later edits stay private, and archiving the summary ends access.
    founder.put(
        url(sid, "finance"), json={"inputs": {**PLAN["inputs"], "price_per_unit": 70}}
    )
    assert (
        investor.get(review).json()["finance"]["break_even"]["units_per_month"] == 500
    )
    founder.patch(f"{N}/listings/{lid}", json={"status": "archived"})
    assert investor.get(review).status_code == 404


def test_a_pack_cannot_name_another_ventures_file(people, summary):  # noqa: F811
    founder = people["founder"]
    other = upload(founder, venture(founder)).json()["id"]
    pack = f"{N}/listings/{summary[1]}/review-pack"
    assert founder.put(pack, json={"evidence": [other]}).status_code == 404


def test_suppliers_are_saved_removed_and_hidden_when_archived(people):  # noqa: F811
    founder, supplier = people["founder"], people["supplier"]
    lid = listing(supplier, "supplier", "Coffee beans", skills=["Beans"])
    one = f"{N}/saved-suppliers/{lid}"
    saved = founder.put(one, json={"note": "Good sample"}).json()
    assert saved[0]["listing"]["title"] == "Coffee beans"
    assert founder.put(one, json={"note": "Cheaper"}).json()[0]["note"] == "Cheaper"
    assert supplier.get(f"{N}/saved-suppliers").json() == []
    assert supplier.put(one, json={}).status_code == 422  # their own listing
    assert people["collab"].delete(one).status_code == 404
    need = listing(founder, "collaboration", "A need")
    wrong = people["collab"].put(f"{N}/saved-suppliers/{need}", json={})
    assert wrong.status_code == 422

    supplier.patch(f"{N}/listings/{lid}", json={"status": "archived"})
    hidden = founder.get(f"{N}/saved-suppliers").json()
    assert hidden[0]["listing"] is None and hidden[0]["note"] == "Cheaper"
    assert founder.delete(one).json() == []


def test_a_supplier_follows_a_quote_into_procurement(people):  # noqa: F811
    founder, supplier = people["founder"], people["supplier"]
    sid = venture(founder)
    lid = listing(supplier, "supplier", "Coffee beans")
    payload = {"item": "Beans", "quantity": 20}
    rid = ask(founder, "quotation", listing_id=lid, startup_id=sid, payload=payload)
    assert "Beans × 20" in home(supplier)["Quotation requests to answer"][0]["detail"]
    supplier.post(f"{N}/requests/{rid}/quote", json={"unit_price": 450})
    assert len(home(founder)["Waiting for your answer"]) == 1
    answer(founder, rid)
    founder.post(f"{N}/requests/{rid}/to-procurement", json={"procurement_version": 0})
    detail = home(supplier)["Accepted quotes"][0]["detail"]
    assert "₹450 each" in detail and "In their procurement plan" in detail


def test_history_lists_what_was_saved_in_the_persons_own_ventures(people):  # noqa: F811
    founder, other = people["founder"], people["supplier"]
    sid = venture(founder)
    for saved, price in enumerate((100, 120)):
        inputs = {**PLAN["inputs"], "price_per_unit": price}
        founder.put(url(sid, "finance"), json={"inputs": inputs}, headers=at(saved))
    rows = founder.get("/api/v1/history").json()
    assert [(r["what"], r["version"]) for r in rows] == [
        ("Finance plan", 2),
        ("Finance plan", 1),
    ]
    assert rows[0]["to"] == f"/ventures/{sid}/plan?tab=finance"
    assert other.get("/api/v1/history").json() == []
