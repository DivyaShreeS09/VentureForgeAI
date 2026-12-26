"""The Blueprint: read from saved records, labelled by where each statement comes from."""

from test_support import share, venture
from tests.test_planning_api import url


def block(view, title):
    return next(
        b
        for s in view["document"]["sections"]
        for b in s["blocks"]
        if b["title"] == title
    )


def save_finance(client, sid, **changes):
    inputs = {
        "price_per_unit": 200,
        "variable_cost_per_unit": 80,
        "units_per_month": 1000,
        "opening_cash": 100000,
        "monthly_fixed_costs": [{"name": "Rent", "amount": 30000}],
        "one_time_costs": [{"name": "Oven", "amount": 50000}],
        **changes,
    }
    body = {"inputs": inputs, "include_procurement": True}
    assert client.put(url(sid, "finance"), json=body).status_code == 200


def test_an_empty_venture_invents_nothing(client):
    view = client.get(url(venture(client), "blueprint")).json()
    assert view["document"]["figures"] is None
    assert view["versions"] == [] and view["changed"] and view["assessment_id"] is None
    assert block(view, "What you have tested")["statements"] == []
    assert block(view, "What you have tested")["empty"]
    assert set(view["basis"]) <= {"user", "unknown", "calculation"}


def test_the_figures_are_the_ones_finance_shows(client):
    sid = venture(client)
    save_finance(client, sid)
    finance = client.get(url(sid, "finance")).json()["result"]
    view = client.get(url(sid, "blueprint")).json()
    assert view["document"]["figures"]["total"] == finance["capital"]["total"]
    assert (
        view["document"]["figures"]["break_even_units"]
        == finance["break_even"]["units_per_month"]
    )
    # Price 200 less 80 leaves 120, or 60%.
    assert "₹120" in block(view, "What a sale leaves")["statements"][0]["text"]
    assert "60%" in block(view, "What a sale leaves")["statements"][0]["text"]


def test_customers_named_in_an_answer_stay_an_assumption(client):
    answers = {
        "venture_type": "service",
        "stage": "idea",
        "customers": ["consumers"],
        "operating": ["online"],
    }
    sid = client.post(
        "/api/v1/startups",
        json={
            "name": "Tutor desk",
            "description": "Evening maths tutoring for school children in Madurai.",
            "market_evidence": {"discovery": answers},
        },
    ).json()["id"]
    view = client.get(url(sid, "blueprint")).json()
    assert block(view, "Who it is for")["statements"][0]["basis"] == "assumption"
    tested = block(view, "Still to be tested")["statements"]
    assert "individual consumers" in tested[0]["text"]


def test_a_cost_typed_in_two_places_is_reported_as_a_conflict(client):
    sid = venture(client)
    save_finance(client, sid)
    items = [{"name": "Oven", "options": [{"kind": "new", "unit_price": 50000}]}]
    client.put(url(sid, "procurement"), json={"items": items})
    view = client.get(url(sid, "blueprint")).json()
    assert (
        "counted twice" in block(view, "Records that disagree")["statements"][0]["text"]
    )


def test_a_saved_version_keeps_its_figures_when_the_plan_changes(client):
    sid = venture(client)
    save_finance(client, sid)
    path = url(sid, "blueprint/versions")
    saved = client.post(path, json={"introduction": "Ours.", "summary": "First"}).json()
    assert saved["versions"][0]["version"] == 1 and saved["changed"] is False
    before = saved["document"]["figures"]["total"]

    save_finance(client, sid, one_time_costs=[{"name": "Oven", "amount": 90000}])
    now = client.get(url(sid, "blueprint")).json()
    assert now["changed"] is True and now["introduction"] == "Ours."
    assert now["document"]["figures"]["total"] == before + 40000
    old = client.get(f"{path}/1").json()
    assert old["document"]["figures"]["total"] == before
    assert client.get(f"{path}/9").status_code == 404


def test_a_kept_source_appears_with_its_link_and_only_editors_may_keep_one(
    client, make_user_client
):
    sid = venture(client)
    item = {
        "title": "Rice husk composites",
        "url": "https://doi.org/10.1/x",
        "origin": "Journal of Materials",
        "year": 2021,
        "note": "Strength data",
    }
    assert client.put(url(sid, "sources"), json={"items": [item]}).status_code == 200
    shown = block(client.get(url(sid, "blueprint")).json(), "Published sources")
    assert shown["statements"][0]["link"] == item["url"]
    assert shown["statements"][0]["basis"] == "source"
    bad = {**item, "url": "javascript:alert(1)"}
    assert client.put(url(sid, "sources"), json={"items": [bad]}).status_code == 422

    viewer = make_user_client("viewer@example.com")
    assert viewer.get(url(sid, "blueprint")).status_code == 404
    share(client, sid, "viewer@example.com", "viewer")
    assert viewer.get(url(sid, "blueprint")).status_code == 200
    assert viewer.put(url(sid, "sources"), json={"items": []}).status_code == 403
    assert viewer.post(url(sid, "blueprint/versions"), json={}).status_code == 403
