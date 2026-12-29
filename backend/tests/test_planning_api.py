"""Saved finance and procurement documents: versions, sharing rules and shared arithmetic."""

import uuid

import pytest
from app.models.workspace import VentureDocument
from sqlalchemy import select
from test_support import at, share, venture

FINANCE = {
    "inputs": {
        "price_per_unit": 100,
        "variable_cost_per_unit": 40,
        "units_per_month": 500,
        "monthly_fixed_costs": [{"name": "rent", "amount": 30000}],
        "one_time_costs": [{"name": "interiors", "amount": 60000}],
        "opening_cash": 300000,
        "working_capital_months": 0,
        "emergency_reserve_months": 0,
    }
}
PROCUREMENT = {
    "items": [
        {
            "name": "oven",
            "options": [{"kind": "new", "unit_price": 40000, "source": "quote"}],
        },
        {"name": "signage"},
    ]
}


def url(sid, name):
    return f"/api/v1/startups/{sid}/{name}"


def test_an_unsaved_venture_has_an_empty_plan_that_lists_what_is_missing(client):
    sid = venture(client)
    view = client.get(url(sid, "finance")).json()
    assert view["saved"] is None and view["versions"] == []
    assert "price per unit" in view["result"]["missing_inputs"]


def test_each_save_adds_a_version_and_the_latest_is_calculated(client):
    sid = venture(client)
    first = client.put(url(sid, "finance"), json=FINANCE).json()
    assert first["saved"]["version"] == 1
    assert first["result"]["break_even"]["units_per_month"] == 500
    changed = {"inputs": {**FINANCE["inputs"], "price_per_unit": 120}}
    second = client.put(url(sid, "finance"), json=changed, headers=at(1)).json()
    assert second["saved"]["version"] == 2
    assert second["result"]["break_even"]["units_per_month"] == 375  # 30,000 / 80
    assert [v["version"] for v in second["versions"]] == [2, 1]
    assert client.get(url(sid, "finance")).json()["saved"]["version"] == 2


def test_a_what_if_is_calculated_without_being_saved(client):
    sid = venture(client)
    response = client.post(url(sid, "finance/calculate"), json=FINANCE)
    assert response.status_code == 200
    assert response.json()["result"]["capital"]["one_time_costs"] == 60000
    assert client.get(url(sid, "finance")).json()["saved"] is None


def test_restoring_adds_a_new_version_and_keeps_history(client):
    sid = venture(client)
    client.put(url(sid, "finance"), json=FINANCE)
    client.put(
        url(sid, "finance"), json={"inputs": {"price_per_unit": 999}}, headers=at(1)
    )
    restored = client.post(url(sid, "finance/restore/1")).json()
    assert restored["saved"]["version"] == 3
    assert restored["saved"]["summary"] == "Restored from version 1"
    assert restored["document"]["inputs"]["price_per_unit"] == 100
    assert len(restored["versions"]) == 3
    assert client.post(url(sid, "finance/restore/9")).status_code == 404


def test_nonsense_inputs_are_refused(client):
    sid = venture(client)
    for bad in (
        {"inputs": {"price_per_unit": -1}},
        {"inputs": {"one_time_costs": [{"name": "x", "amount": -5}]}},
        {"inputs": {"horizon_months": 1000}},
    ):
        assert client.put(url(sid, "finance"), json=bad).status_code == 422
    assert client.get(url(sid, "finance")).json()["saved"] is None


def test_chosen_procurement_costs_flow_into_the_finance_plan(client):
    sid = venture(client)
    saved = client.put(url(sid, "procurement"), json=PROCUREMENT).json()
    assert saved["result"]["needs_a_quote"] == ["signage"]
    assert saved["result"]["items"][0]["chosen"]["source"] == "quote"
    view = client.put(url(sid, "finance"), json=FINANCE).json()
    assert view["result"]["capital"]["one_time_costs"] == 100000  # 60,000 + 40,000 oven
    assert view["result"]["procurement_included"]["needs_a_quote"] == ["signage"]
    assert view["result"]["cost_sources"]["quote"] == 1
    apart = {**FINANCE, "include_procurement": False}
    result = client.post(url(sid, "finance/calculate"), json=apart).json()["result"]
    assert result["capital"]["one_time_costs"] == 60000
    assert "procurement_included" not in result


def test_editing_procurement_changes_the_next_finance_calculation(client):
    sid = venture(client)
    client.put(url(sid, "procurement"), json=PROCUREMENT)
    cheaper = {
        "items": [{"name": "oven", "options": [{"kind": "used", "unit_price": 15000}]}]
    }
    client.put(url(sid, "procurement"), json=cheaper, headers=at(1))
    capital = client.get(url(sid, "finance")).json()["result"]["capital"]
    assert capital["one_time_costs"] == 15000


def test_viewers_can_read_and_try_numbers_but_not_save(make_user_client):
    owner = make_user_client("owner@example.com")
    viewer = make_user_client("viewer@example.com")
    sid = venture(owner)
    owner.put(url(sid, "finance"), json=FINANCE)
    assert share(owner, sid, "viewer@example.com", "viewer").status_code in (200, 201)
    assert viewer.get(url(sid, "finance")).status_code == 200
    assert viewer.post(url(sid, "finance/calculate"), json=FINANCE).status_code == 200
    assert viewer.put(url(sid, "finance"), json=FINANCE).status_code == 403
    assert viewer.put(url(sid, "procurement"), json=PROCUREMENT).status_code == 403
    assert viewer.post(url(sid, "finance/restore/1")).status_code == 403


def test_editors_can_save(make_user_client):
    owner = make_user_client("owner@example.com")
    editor = make_user_client("editor@example.com")
    sid = venture(owner)
    share(owner, sid, "editor@example.com", "editor")
    assert editor.put(url(sid, "finance"), json=FINANCE).status_code == 200
    assert editor.put(url(sid, "procurement"), json=PROCUREMENT).status_code == 200


def test_strangers_and_anonymous_users_cannot_see_the_venture_plans(
    make_user_client, anonymous_client
):
    owner = make_user_client("owner@example.com")
    stranger = make_user_client("stranger@example.com")
    sid = venture(owner)
    owner.put(url(sid, "finance"), json=FINANCE)
    for call in (
        lambda c: c.get(url(sid, "finance")),
        lambda c: c.put(url(sid, "finance"), json=FINANCE),
        lambda c: c.post(url(sid, "finance/calculate"), json=FINANCE),
        lambda c: c.get(url(sid, "procurement")),
        lambda c: c.put(url(sid, "procurement"), json=PROCUREMENT),
    ):
        assert call(stranger).status_code == 404
        assert call(anonymous_client).status_code == 401


def test_plans_stay_with_their_own_venture(client):
    first, second = venture(client), venture(client)
    client.put(url(first, "finance"), json=FINANCE)
    assert client.get(url(second, "finance")).json()["saved"] is None


def test_export_includes_every_version_and_deleting_the_venture_removes_them(
    client, db_session
):
    sid = venture(client)
    client.put(url(sid, "finance"), json=FINANCE)
    client.put(url(sid, "finance"), json=FINANCE, headers=at(1))
    client.put(url(sid, "procurement"), json=PROCUREMENT)
    exported = client.get(f"/api/v1/startups/{sid}/export").json()["documents"]
    assert [(d["kind"], d["version"]) for d in exported] == [
        ("finance", 1),
        ("finance", 2),
        ("procurement", 1),
    ]
    assert client.delete(f"/api/v1/startups/{sid}").status_code == 204
    assert not db_session.scalars(
        select(VentureDocument).where(VentureDocument.startup_id == uuid.UUID(sid))
    ).all()


def test_the_assistant_tool_reads_the_saved_plans_and_nothing_else(client, db_session):
    import asyncio

    from app.assistant import tools
    from app.models.user import User

    sid = venture(client)
    user = db_session.scalar(select(User))
    ctx = tools.ToolContext(
        db=db_session, startup_id=uuid.UUID(sid), user=user, can_write=False
    )
    empty = asyncio.run(tools.execute(ctx, "saved_plans", {}))
    assert "No finance plan has been saved" in empty.output.summary
    client.put(url(sid, "procurement"), json=PROCUREMENT)
    client.put(url(sid, "finance"), json=FINANCE)
    result = asyncio.run(tools.execute(ctx, "saved_plans", {}))
    assert result.status == "ok"  # read-only, so a viewer-level context may run it
    assert "Capital needed: ₹1,00,000" in result.output.summary
    assert "signage" in result.output.summary  # still needs a price
    assert "figures entered by the user" in result.output.evidence[0]


@pytest.mark.parametrize(
    ("kind", "earns"),
    [("digital_product", "subscription"), ("service", "service"), (None, "sale")],
)
def test_a_first_finance_plan_counts_what_such_a_venture_sells(client, kind, earns):
    answers = {"discovery": {"venture_type": kind}} if kind else {}
    sid = client.post(
        "/api/v1/startups",
        json={
            "name": "Trial",
            "description": "Something people need.",
            "market_evidence": answers,
        },  # fmt: skip
    ).json()["id"]
    view = client.get(url(sid, "finance")).json()
    assert view["document"]["inputs"]["revenue_model"] == earns


def test_an_older_page_cannot_save_over_a_newer_version(client):
    """From an audit: with two tabs open, the second save silently undid the first."""
    startup_id = venture(client)
    url = f"/api/v1/startups/{startup_id}"
    since = {"X-Base-Version": "0"}
    saves = {
        "finance": lambda n: {"inputs": {"price_per_unit": n}},
        "procurement": lambda n: {"items": [{"name": f"Item {n}"}]},
        "sources": lambda n: {"items": []},
        "research/readiness": lambda n: {},
        "execution": lambda n: {"document": {}, "summary": str(n)},
        "design/software": lambda n: {"document": {"name": f"App {n}"}},
        "design/product": lambda n: {"document": {"name": f"Lamp {n}"}},
    }
    for path, body in saves.items():
        first = client.put(f"{url}/{path}", json=body(1), headers=since)
        assert first.status_code == 200, (path, first.text)
        late = client.put(f"{url}/{path}", json=body(2), headers=since)
        assert late.status_code == 409, path
        assert "newer version" in late.json()["detail"]
        assert late.json()["version"] == 1, path
        unnamed = client.put(f"{url}/{path}", json=body(2))
        assert unnamed.status_code == 409, path
        assert client.put(
            f"{url}/{path}", json=body(3), headers={"X-Base-Version": "1"}
        ).is_success
    saved = client.get(f"{url}/finance").json()
    assert saved["saved"]["version"] == 2
    assert saved["document"]["inputs"]["price_per_unit"] == 3
    # Going back to an earlier version is asked for by name, and hides nothing.
    back = client.post(f"{url}/finance/restore/1").json()
    assert back["saved"]["version"] == 3
    assert back["document"]["inputs"]["price_per_unit"] == 1


def test_a_blueprint_version_is_not_saved_over_a_newer_one(client):
    path = f"/api/v1/startups/{venture(client)}/blueprint/versions"
    body = {"introduction": "Ours.", "summary": "First"}
    assert client.post(path, json=body).is_success
    assert client.post(path, json=body).status_code == 409
    assert client.post(path, json=body, headers=at(1)).is_success
