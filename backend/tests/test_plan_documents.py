"""The business plan's money sections come from the person's own finance and procurement
documents, never from fixed splits for a kind of business."""

import copy

from app.analysis.business_plan import build_business_plan
from app.services import planning
from test_support import at, venture
from tests.conftest import wait_for_terminal_analysis
from tests.test_planning_api import FINANCE, PROCUREMENT, url


def make_plan(**market):
    return build_business_plan(
        business_archetype={"question_track": "physical_local", "label": "Cafe"},
        market_evidence={"available_capital_amount": 300000, **market},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label=None,
        next_stage_label=None,
        risk_assessment=[],
        startup_description="A small cafe near a college.",
    )


def test_a_new_plan_gives_no_budget_split_and_says_what_is_missing():
    plan = make_plan()
    money = plan["money_plan"]
    assert plan["business_plan_version"] == "v2"
    assert money["budget_allocation"]["available"] is False
    assert "categories" not in money["budget_allocation"]
    assert "smallest_starting_plan" not in money["budget_allocation"]
    assert money["launch_feasibility"] == "needs_more_cost_info"
    assert money["break_even"]["available"] is False
    assert plan["roadmap"] == [] and plan["do_this_first"] == []
    assert not any(plan["checklist"].values())


def test_the_same_budget_gives_the_same_plan_for_any_business_kind():
    a = make_plan()
    b = build_business_plan(
        business_archetype={"question_track": "digital", "label": "App"},
        market_evidence={"available_capital_amount": 300000},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label=None,
        next_stage_label=None,
        risk_assessment=[],
    )
    assert a["money_plan"]["budget_allocation"] == b["money_plan"]["budget_allocation"]


def test_documents_fill_the_money_sections_from_the_persons_own_figures(
    client, db_session
):
    sid = venture(client)
    client.put(url(sid, "finance"), json=FINANCE)
    client.put(url(sid, "procurement"), json=PROCUREMENT)
    stored = make_plan()
    untouched = copy.deepcopy(stored)

    plan = planning.apply_documents(db_session, _uuid(sid), stored)

    assert stored == untouched  # the stored plan is not edited
    money = plan["money_plan"]
    allocation = money["budget_allocation"]
    # 60,000 interiors + 40,000 oven (a quote), no working capital or reserve in FINANCE.
    assert allocation["available"] and allocation["total"] == 100000
    assert [c["name"] for c in allocation["categories"]] == ["Setup (one-time)"]
    assert allocation["categories"][0]["amount"] == 100000
    assert allocation["based_on"] == {"finance_version": 1, "procurement_version": 1}
    assert "not from typical proportions" in allocation["note"]
    assert money["launch_feasibility"] == "enough_info"
    assert "₹2,00,000 to spare" in money["launch_feasibility_text"]
    assert money["break_even"] == {
        "available": True,
        "text": money["break_even"]["text"],
    }
    assert "500 sales a month" in money["break_even"]["text"]
    # An unpriced item becomes a step, and procurement items are listed to buy.
    assert any("signage" in s["action"] for s in plan["do_this_first"])
    assert "oven x1" in plan["what_you_need"]["to_buy"]


def test_a_shortfall_is_reported_as_the_persons_own_gap(client, db_session):
    sid = venture(client)
    low = {"inputs": {**FINANCE["inputs"], "opening_cash": 50000}}
    client.put(url(sid, "finance"), json=low)
    plan = planning.apply_documents(db_session, _uuid(sid), make_plan())
    money = plan["money_plan"]
    assert money["launch_feasibility"] == "lean_pilot_recommended"
    assert "10,000 short" in money["launch_feasibility_text"]


def test_without_documents_or_for_old_plans_the_plan_is_returned_as_stored(
    client, db_session
):
    sid = venture(client)
    plan = make_plan()
    assert planning.apply_documents(db_session, _uuid(sid), plan) is plan
    client.put(url(sid, "finance"), json=FINANCE)
    old = {**make_plan(), "business_plan_version": "v1"}
    assert planning.apply_documents(db_session, _uuid(sid), old) is old


def test_the_analysis_endpoint_reflects_the_latest_documents(client):
    sid = venture(client)
    started = client.post(f"/api/v1/startups/{sid}/analyze").json()
    first = wait_for_terminal_analysis(client, started["id"])
    assert (
        first["business_plan"]["money_plan"]["budget_allocation"]["available"] is False
    )

    client.put(url(sid, "finance"), json=FINANCE)
    second = client.get(f"/api/v1/analyses/{started['id']}").json()
    allocation = second["business_plan"]["money_plan"]["budget_allocation"]
    assert allocation["available"] and allocation["total"] == 60000
    assert second["founder_dashboard"] is not None
    # Changing the document changes the served plan without a new analysis.
    client.put(
        url(sid, "finance"),
        json={"inputs": {**FINANCE["inputs"], "one_time_costs": []}},
        headers=at(1),
    )
    third = client.get(f"/api/v1/analyses/{started['id']}").json()
    assert (
        third["business_plan"]["money_plan"]["budget_allocation"]["available"] is False
    )


def _uuid(text):
    import uuid

    return uuid.UUID(text)
