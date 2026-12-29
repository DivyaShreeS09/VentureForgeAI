"""The software design workspace over HTTP: persistence, approval, sharing and isolation."""

from test_support import at, share, venture
from tests.test_design_product import STOOL, brief
from tests.test_planning_api import url

BRIEF = {
    "name": "Foodly",
    "kind": "marketplace",
    "features": ["Browse menu", "Track order"],
}


def soft(sid, name=""):
    return url(sid, f"design/software{name}")


def start_and_approve(client, sid):
    proposal = client.post(soft(sid, "/start"), json={"brief": BRIEF}).json()
    response = client.post(
        soft(sid, "/proposal/approve"), json={"base_version": proposal["base_version"]}
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_a_draft_waits_for_approval_then_is_saved(client):
    sid = venture(client)
    assert client.get(soft(sid)).json()["document"] is None
    proposal = client.post(soft(sid, "/start"), json={"brief": BRIEF}).json()
    assert proposal["status"] == "pending" and len(proposal["document"]["screens"]) == 5
    assert client.get(soft(sid)).json()["document"] is None
    saved = start_and_approve(client, sid)
    assert saved["saved"]["version"] == 1 and saved["proposal"] is None
    assert [i for i in saved["issues"] if i["severity"] == "error"] == []


def test_an_app_without_a_name_is_called_after_its_venture(client):
    sid = venture(client)
    unnamed = {k: v for k, v in BRIEF.items() if k != "name"}
    drafted = client.post(soft(sid, "/start"), json={"brief": unnamed}).json()
    assert drafted["document"]["name"] == client.get(url(sid, "")).json()["name"]


def test_edits_are_proposals_and_a_stale_one_is_refused(client):
    sid = venture(client)
    start_and_approve(client, sid)
    ops = [{"op": "rename_screen", "id": "screen-1", "name": "Welcome"}]
    first = client.post(soft(sid, "/operations"), json={"operations": ops}).json()
    # Someone saves directly after the suggestion was made.
    doc = client.get(soft(sid)).json()["document"]
    client.put(
        soft(sid), json={"document": doc, "summary": "manual"}, headers=at(1)
    )
    stale = client.post(
        soft(sid, "/proposal/approve"), json={"base_version": first["base_version"]}
    )
    assert stale.status_code == 409
    again = client.post(soft(sid, "/operations"), json={"operations": ops}).json()
    done = client.post(
        soft(sid, "/proposal/approve"), json={"base_version": again["base_version"]}
    ).json()
    assert done["document"]["screens"][0]["name"] == "Welcome"
    assert len(done["versions"]) == 3


def test_nothing_applicable_is_reported_and_restore_works(client):
    sid = venture(client)
    start_and_approve(client, sid)
    bad = client.post(
        soft(sid, "/operations"),
        json={"operations": [{"op": "remove_screen", "id": "x"}]},
    )
    assert bad.status_code == 409
    doc = client.get(soft(sid)).json()["document"]
    doc["name"] = "Changed"
    client.put(soft(sid), json={"document": doc})
    restored = client.post(soft(sid, "/restore/1")).json()
    assert restored["document"]["name"] == "Foodly"
    assert client.post(soft(sid, "/restore/99")).status_code == 404


def test_viewers_read_but_cannot_change_and_strangers_see_nothing(
    client, make_user_client
):
    sid = venture(client)
    start_and_approve(client, sid)
    viewer = make_user_client("viewer-sw@example.com")
    stranger = make_user_client("stranger-sw@example.com")
    share(client, sid, "viewer-sw@example.com", "viewer")
    assert viewer.get(soft(sid)).status_code == 200
    assert viewer.put(soft(sid), json={"document": {"name": "x"}}).status_code == 403
    assert viewer.post(soft(sid, "/start"), json={"brief": BRIEF}).status_code == 403
    assert stranger.get(soft(sid)).status_code in (403, 404)


def product(sid, name=""):
    return url(sid, f"design/product{name}")


def test_product_mode_drafts_edits_and_totals_its_bill(client):
    sid = venture(client)
    vague = brief(names_a_physical_object=False, question="What is it?")
    refused = client.post(product(sid, "/start"), json={"brief": vague})
    assert refused.status_code == 422 and refused.json()["detail"] == "What is it?"
    assert client.get(product(sid)).json()["proposal"] is None
    proposal = client.post(product(sid, "/start"), json={"brief": brief(*STOOL)}).json()
    done = client.post(
        product(sid, "/proposal/approve"),
        json={"base_version": proposal["base_version"]},
    ).json()
    assert done["document"]["parts"] and done["bill"]["total"] == 0
    ops = [{"op": "set_cost", "id": "part-1", "unit_cost": 120, "source": "quote"}]
    edit = client.post(product(sid, "/operations"), json={"operations": ops}).json()
    client.post(
        product(sid, "/proposal/approve"), json={"base_version": edit["base_version"]}
    )
    view = client.get(product(sid)).json()
    assert view["bill"]["total"] == 120 and view["bill"]["missing"] > 0
    # Software and product documents are separate.
    assert client.get(soft(sid)).json()["document"] is None
    bad = client.put(product(sid), json={"document": {"parts": [{"id": ""}]}})
    assert bad.status_code == 422


def test_product_parts_reach_procurement_only_when_applied(client, make_user_client):
    sid = venture(client)
    procurement = url(sid, "design/procurement")
    wanted = {"source": "product"}
    assert client.get(procurement, params=wanted).status_code == 404  # nothing saved

    part = {"id": "leg", "name": "Leg", "quantity": 4, "size": [40, 40, 450]}
    part |= {"material": "wood", "unit_cost": 120, "cost_source": "quote"}
    seat = {"id": "seat", "name": "Seat", "size": [300, 300, 30], "material": "wood"}
    saved = client.put(
        url(sid, "design/product"),
        json={"document": {"name": "Stool", "parts": [part, seat]}},
    )
    assert saved.status_code == 200, saved.text

    proposed = client.get(procurement, params=wanted).json()
    assert [
        (c["item"], c["scene_quantity"], c["unit_price"]) for c in proposed["changes"]
    ] == [("Leg", 4, 120), ("Seat", 1, None)]
    plan = url(sid, "procurement")
    assert client.get(plan).json()["saved"] is None

    viewer = make_user_client("viewer@example.com")
    share(client, sid, "viewer@example.com", "viewer")
    body = {"procurement_version": 0, "items": ["Leg", "Seat"], "source": "product"}
    assert viewer.post(f"{procurement}/apply", json=body).status_code == 403

    assert client.post(f"{procurement}/apply", json=body).status_code == 200
    items = client.get(plan).json()["document"]["items"]
    assert [(i["name"], i["quantity"]) for i in items] == [("Leg", 4), ("Seat", 1)]
    assert items[0]["options"][0]["source"] == "quote" and items[1]["options"] == []
    assert client.post(f"{procurement}/apply", json=body).status_code == 409


def test_the_build_plan_is_read_from_the_design_and_can_be_proposed_for_execution(
    client,
):
    sid = venture(client)
    assert client.get(soft(sid, "/plan")).status_code == 404
    start_and_approve(client, sid)
    plan = client.get(soft(sid, "/plan"), params={"hourly_rate": 500}).json()
    assert plan["total_hours"] > 0
    assert plan["cost"] == round(plan["total_hours"] * 500)
    assert plan["milestones"][-1]["title"] == "Test and fix"
    assert "not a quote" in plan["note"]
    # With no hourly rate there is no cost, rather than an invented one.
    assert client.get(soft(sid, "/plan")).json()["cost"] is None
    # The first items go into an empty launch plan, and still wait for approval.
    proposed = client.post(soft(sid, "/plan/to-execution"), json={"hourly_rate": 500})
    assert proposed.status_code == 200, proposed.text
    assert proposed.json()["status"] == "pending"
    assert not (client.get(url(sid, "execution")).json().get("document") or {}).get(
        "milestones"
    )
    approved = client.post(
        url(sid, "execution/proposal/approve"), json={"base_version": 0}
    )
    assert approved.status_code == 200, approved.text
    saved = client.get(url(sid, "execution")).json()["document"]["milestones"]
    assert [m["title"] for m in saved] == [m["title"] for m in plan["milestones"]]


def test_an_app_people_sign_in_to_is_reviewed_even_before_its_records_are_planned(
    client,
):
    sid = venture(client)
    start_and_approve(client, sid)
    view = client.get(soft(sid)).json()
    assert view["document"]["entities"] == []
    assert {"Security", "Backup and recovery"} <= {n["name"] for n in view["needs"]}
