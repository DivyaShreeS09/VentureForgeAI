"""The Blueprint: read from saved records, labelled by where each statement comes from."""

import asyncio
import json
import uuid
from datetime import UTC, datetime

from app.analysis import financial_model
from app.analysis.financial_model import FinanceInputs, rupees_text
from app.models.analysis import Analysis
from app.models.assistant import VentureFact
from app.models.startup import Startup
from app.services import blueprint, documents, ideas
from test_support import at, share, venture
from tests.test_planning_api import url


def block(view, title):
    return next(
        b
        for s in view["document"]["sections"]
        for b in s["blocks"]
        if b["title"] == title
    )


def put_latest(client, path, body):
    """Saves from a page that shows the newest version."""
    base = (client.get(path).json()["versions"] or [{"version": 0}])[0]["version"]
    assert client.put(path, json=body, headers=at(base)).status_code == 200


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
    put_latest(client, url(sid, "finance"), body)


def test_an_empty_venture_invents_nothing(client):
    view = client.get(url(venture(client), "blueprint")).json()
    assert view["document"]["figures"] is None
    assert view["versions"] == [] and view["changed"] and view["assessment_id"] is None
    assert block(view, "What you have tested")["statements"] == []
    assert block(view, "What you have tested")["empty"]
    # The one suggestion is what to do next, which a planning rule wrote.
    assert set(view["basis"]) <= {"user", "unknown", "calculation", "suggestion"}
    assert view["basis"].get("suggestion", 0) == 1
    assert block(view, "Do next")["statements"][0]["basis"] == "suggestion"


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


def test_the_assistant_is_told_the_gap_the_locations_and_what_customers_said(
    client, db_session
):
    sid = venture(client)
    save_finance(client, sid, opening_cash=10000)
    said = {"id": "f1", "on": "2026-01-05", "source": "Visitor", "text": "Add sockets."}
    body = {"document": {"feedback": [said]}}
    assert client.put(url(sid, "execution"), json=body).status_code == 200
    told = blueprint.standing(db_session, uuid.UUID(sid))
    gap = client.get(url(sid, "finance")).json()["result"]["capital"]
    assert rupees_text(-gap["surplus_or_shortfall"]) in told
    assert "What closes the opening shortfall" in told and "Add sockets." in told

    def area(label, rivals):
        roles = {"competitors": {"count": rivals}}
        return {"label": label, "profile": {"roles": roles}}

    assert blueprint._compared([area("Fort", 3), area("Lake", 9)], 500) == [
        "Mapped competitors within 500 m: Lake 9, Fort 3 (Lake has the most)."
    ]


def test_money_told_to_the_assistant_that_finance_does_not_have_is_pointed_out(
    client, db_session
):
    sid = venture(client)
    save_finance(client, sid, opening_cash=2500000)

    def told(value):
        db_session.add(
            VentureFact(
                startup_id=uuid.UUID(sid),
                key="startup_budget",
                value=value,
                provenance="user_provided",
                source="message:1",
                created_at=datetime.now(UTC),
            )
        )
        db_session.commit()
        return blueprint.standing(db_session, uuid.UUID(sid))

    assert "You told the assistant" not in told("25 lakh")
    db_session.query(VentureFact).delete()
    assert "assistant ₹24,00,000, but Finance has ₹25,00,000" in told("24 lakh")


def test_setbacks_and_cheaper_routes_come_from_the_founders_own_figures(client):
    sid = venture(client)
    save_finance(client, sid, opening_cash=20000)
    items = [
        {
            "name": "Fridge",
            "quantity": 1,
            "chosen": "new",
            "options": [
                {"kind": "new", "unit_price": 60000},
                {"kind": "used", "unit_price": 25000},
            ],
        }
    ]
    assert client.put(url(sid, "procurement"), json={"items": items}).status_code == 200
    view = client.get(url(sid, "blueprint")).json()
    hurts = [x["text"] for x in block(view, "What would hurt most")["statements"]]
    # 10% off a price of 200 on 1,000 sales is the largest of the four moves.
    assert len(hurts) == 4 and hurts[0].startswith("If the price has to be 10% lower")
    other = block(view, "Cheaper at the start")["statements"][0]["text"]
    assert "buying used needs ₹25,000" in other and "₹60,000" in other
    assert "still missing" in block(view, "If money is short")["statements"][-1]["text"]


def test_ideas_with_figures_nobody_gave_are_dropped(client, db_session):
    class Model:
        async def complete_json(self, messages, schema):
            item = {"idea": "Sell filter coffee early", "why": "Commuters pass by"}
            made_up = {"idea": "Raise the price", "why": "It adds 40,000 rupees"}
            lesson = {
                "topic": "Food licence",
                "why": "Needed to sell",
                "how": "Ask the food office",
            }
            return json.dumps(
                {
                    "improvements": [
                        {**item, "test": "Count early walkers"},
                        {**made_up, "test": "Ask ten buyers first"},
                    ],
                    "to_learn": [lesson],
                }
            )

    sid = venture(client)
    startup = db_session.get(Startup, uuid.UUID(sid))
    asyncio.run(
        ideas.write(db_session, startup, Model(), "No records.", startup.owner_id)
    )
    db_session.commit()
    view = client.get(url(sid, "blueprint")).json()
    shown = block(view, "Ways to improve it")["statements"]
    assert [s["text"] for s in shown] == ["Sell filter coffee early"]
    assert shown[0]["basis"] == "suggestion"
    assert [s["title"] for s in view["document"]["deck"]]


def test_old_advice_is_dated_and_advice_about_the_records_is_left_out(
    client, db_session
):
    """From an audit: a corrected purchase list was still called out as mismatched."""
    sid = venture(client)
    startup = db_session.get(Startup, uuid.UUID(sid))
    lesson = {"topic": "Campus buying", "why": "They buy yearly", "how": "Ask one"}
    stale = {**lesson, "why": "The design and procurement lists do not match"}
    documents.save(
        db_session,
        startup.id,
        ideas.KIND,
        {"improvements": [], "to_learn": [lesson, stale]},
        "",
        startup.owner_id,
    )
    db_session.commit()

    def shown():
        view = client.get(url(sid, "blueprint")).json()
        return block(view, "What to learn")["statements"]

    assert [s["text"] for s in shown()] == ["Campus buying"]
    assert "before your latest changes" not in shown()[0]["detail"]
    saved = {"document": {"items": []}}
    assert (
        client.put(url(sid, "procurement"), json=saved["document"]).status_code == 200
    )
    assert "before your latest changes" in shown()[0]["detail"]


def test_an_assessment_from_before_the_design_changed_is_dated_and_not_pitched(
    client, db_session
):
    """From an audit: a bench with a solar roof was still sold on its panel on a pole."""
    sid = venture(client)
    words = {
        "venture_reasoning_source": "llm",
        "why_this_could_work": [{"advantage": "The panel on a pole is cheap to mount"}],
        "blueprint": {"where_to_find_customers": "Campus gates"},
        "what_to_check": ["Whether the pole blocks the path"],
    }
    now = datetime.now(UTC)
    db_session.add(
        Analysis(
            startup_id=uuid.UUID(sid),
            status="COMPLETED",
            business_plan=words,
            created_at=now,
            updated_at=now,
        )
    )
    db_session.commit()
    titles = ("Possible advantages", "Who it is for")

    def read():
        view = client.get(url(sid, "blueprint")).json()
        said = [block(view, t)["statements"][-1]["detail"] for t in titles]
        return said, "panel on a pole" in str(view["document"]["deck"])

    assert read() == (["", ""], True)
    body = {"document": {"name": "Solar bench", "parts": []}}
    assert client.put(url(sid, "design/product"), json=body).status_code == 200
    said, pitched = read()
    assert all("before your latest changes" in x for x in said) and not pitched


def test_a_product_with_every_part_removed_does_not_break_the_blueprint(client):
    """From an audit: the whole document answered with a server error."""
    sid = venture(client)
    body = {"document": {"name": "Lamp", "parts": []}}
    assert client.put(url(sid, "design/product"), json=body).status_code == 200
    view = client.get(url(sid, "blueprint"))
    assert view.status_code == 200
    assert view.json()["document"]["studios"] == []


def test_unknown_funds_are_not_reported_as_a_shortfall_but_confirmed_zero_is():
    costs = [{"name": "Rent", "amount": 1000}]
    unknown = financial_model.plan(FinanceInputs(monthly_fixed_costs=costs))["capital"]
    nothing = financial_model.plan(
        FinanceInputs(monthly_fixed_costs=costs, opening_cash_confirmed=True)
    )["capital"]
    assert unknown["available"] is None and unknown["surplus_or_shortfall"] is None
    assert nothing["available"] == 0
    assert nothing["surplus_or_shortfall"] == -nothing["total"] < 0
