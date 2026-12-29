"""Where a venture stands. Written from defects seen in the running app: saved records were
read as validation, stock risks contradicted the records, and an unknown fee sat in the margin."""

import uuid

from app.analysis import financial_model, position
from app.analysis.execution import Execution
from app.analysis.financial_model import FinanceInputs
from app.services import blueprint
from test_support import venture
from tests.test_blueprint import block, save_finance
from tests.test_planning_api import url


def plan(**parts):
    return Execution.model_validate(parts)


def finance(**changes):
    return financial_model.plan(
        FinanceInputs.model_validate(
            {
                "price_per_unit": 1500,
                "variable_cost_per_unit": 100,
                "units_per_month": 120,
                "opening_cash": 900000,
                "monthly_fixed_costs": [{"name": "Two developers", "amount": 90000}],
                "one_time_costs": [{"name": "Security review", "amount": 60000}],
                **changes,
            }
        )
    )


def read(execution=None, money=None, **more):
    records = {
        "plan": execution or plan(),
        "finance": money,
        "units_per_month": 120 if money else None,
        "conflicts": [],
        "needs": {"software": True},
        "files": [],
        "sources": [],
        "searches": [],
        "procurement": None,
        "design_gaps": [],
        **more,
    }
    return position.read(records, today="2026-12-29")


def finished(tests, learned, result="8 of 10 agreed", n=1, on="2026-12-20"):
    return {
        "id": f"experiment-{n}",
        "hypothesis": "Clinics will pay",
        "status": "finished",
        "tests": tests,
        "learned": learned,
        "result": result,
        "ended_on": on,
    }


INTERVIEWS = {"id": "t1", "title": "Interview 10 receptionists", "status": "done",
              "evidence": "Notes from 10 interviews"}  # fmt: skip


def test_full_funding_and_saved_files_do_not_make_demand_look_settled():
    p = read(plan(), finance(), files=[{"filename": "notes.txt"}])
    assert p["money"]["status"] == "covered"
    assert p["demand"]["status"] == "untested"
    assert p["direction"]["key"] == "test"
    assert any(x["key"] == "demand" for x in p["unresolved"])


def test_a_finished_interview_task_asks_what_it_showed_instead_of_counting_as_proof():
    p = read(plan(tasks=[INTERVIEWS]), finance())
    assert p["demand"]["status"] == "activity"
    assert "Interview 10 receptionists" in p["next"]["title"]
    assert p["next"]["record_from"] == "t1"


def test_the_recorded_outcome_moves_the_position_and_is_not_asked_again():
    interest = {**finished("interest", "supports"), "from_task": "t1"}
    p = read(plan(tasks=[INTERVIEWS], experiments=[interest]), finance())
    assert p["demand"]["status"] == "interest"
    assert p["next"].get("record_from") is None
    assert (
        "₹1,500" in p["next"]["title"]
    )  # what is tested next is payment, at the price

    paid = finished("payment", "supports", "3 of 5 clinics paid a deposit", 2)
    p = read(plan(tasks=[INTERVIEWS], experiments=[interest, paid]), finance())
    assert p["demand"]["status"] == "paid"
    assert p["direction"]["key"] == "proceed"
    assert "3 of 5 clinics paid a deposit" in p["demand"]["found"][0]["text"]
    assert p["demand"]["does_not_show"]


def test_a_result_against_the_idea_changes_the_direction_until_a_later_one_replaces_it():
    against = finished("payment", "against", "None of 6 would pay", 1, "2026-12-20")
    p = read(plan(experiments=[against]), finance())
    assert p["direction"]["key"] == "rethink"
    later = finished("payment", "supports", "4 of 6 paid less", 2, "2026-12-27")
    p = read(plan(experiments=[against, later]), finance())
    assert p["direction"]["key"] == "proceed"


def test_money_states_are_kept_apart():
    assert read(money=None)["money"]["status"] == "unknown"
    assert read(money=finance(opening_cash=0))["money"]["status"] == "unconfirmed"
    none = finance(opening_cash=0, opening_cash_confirmed=True)
    assert read(money=none)["money"]["status"] == "short"
    no_setup = read(money=finance(one_time_costs=[]))["money"]
    assert no_setup["provisional"] and "set-up" in no_setup["text"].lower()


def test_a_smaller_start_is_offered_before_reserves_are_spent():
    short = finance(
        opening_cash=300000,
        one_time_costs=[
            {"name": "Interior work", "amount": 300000},
            {"name": "Sign", "amount": 5000},
        ],
    )
    fit = short["fit_to_budget"]
    assert fit["reduce_first"][0]["name"] == "Interior work"
    assert all(s["reduces_safety_margin"] for s in fit["steps"])
    p = read(plan(experiments=[finished("payment", "supports")]), short)
    assert p["direction"]["key"] == "fund"
    assert any("Interior work" in a["text"] for a in p["alternatives"])


def test_a_set_up_cost_that_is_all_estimate_is_not_split_against_itself():
    """From an audit: “₹11,000 of the ₹11,000 set-up cost is an estimate”."""

    def said(*sources):
        costs = [
            {"name": f"Item {n}", "amount": 6000 - 1000 * n, "source": source}
            for n, source in enumerate(sources)
        ]
        found = read(money=finance(one_time_costs=costs))["unresolved"]
        return next(x["text"] for x in found if x["key"] == "estimates")

    whole = said("estimate", "estimate")
    assert whole == "The whole ₹11,000 set-up cost is an estimate, not a quote."
    assert said("estimate", "quote").startswith("₹6,000 of the ₹11,000")


def test_the_fee_inside_the_margin_is_a_named_cost_and_the_parts_add_up():
    unit = finance(other_variable_share=0.02)["unit_economics"]
    assert unit["fee_per_unit"] == 30
    assert (
        unit["price_per_unit"] - unit["variable_cost_per_unit"] - unit["fee_per_unit"]
        == unit["contribution_per_unit"]
    )


def test_a_subscription_counts_paying_customers_not_sales():
    words = finance(revenue_model="subscription", sold_as="clinics")["words"]
    assert words["volume"] == "paying clinics"
    assert finance()["words"]["volume"] == "sales a month"


def test_the_blueprint_opens_with_the_position_and_drops_stock_risks(
    client, db_session
):
    sid = venture(client)
    save_finance(client, sid)
    task = {**INTERVIEWS, "id": "t1"}
    risk = {"id": "r1", "description": "Rent rises", "likelihood": 3, "impact": 4}
    body = {"document": {"tasks": [task], "risks": [risk]}}
    assert client.put(url(sid, "execution"), json=body).status_code == 200
    doc = client.get(url(sid, "blueprint")).json()["document"]
    assert doc["position"]["next"]["record_from"] == "t1"
    risks = [x["text"] for x in block({"document": doc}, "Risks")["statements"]]
    assert "Rent rises" in risks
    assert not any("confirmed this problem is real" in x for x in risks)
    overview = client.get(url(sid, "checkup")).json()["position"]
    assert overview == doc["position"]
    told = blueprint.standing(db_session, uuid.UUID(sid))
    assert overview["direction"]["title"] in told


def test_a_deck_asks_for_money_only_when_the_founder_wrote_an_ask(client):
    sid = venture(client)
    save_finance(client, sid)
    titles = lambda: [  # noqa: E731
        s["title"] for s in client.get(url(sid, "blueprint")).json()["document"]["deck"]
    ]
    assert "What we are asking for" not in titles()
    assert "What it costs" in titles()
    body = {"document": {"pitch": {"funding_ask": "₹5,00,000 for the first site."}}}
    assert client.put(url(sid, "execution"), json=body).status_code == 200
    assert "What we are asking for" in titles()


def test_a_mixed_test_is_not_suggested_again_as_if_nothing_had_been_asked():
    mixed = plan(experiments=[finished("payment", "mixed", "2 of 12 paid a deposit")])
    act = read(mixed, finance())["next"]
    assert "2 of 12 paid a deposit" in act["why"]
    assert act["title"].startswith("Ask those who did not say yes")


def test_showing_the_problem_exists_is_not_read_as_people_wanting_the_answer():
    waited = finished("problem", "supports", "Half of 84 people waited over 20 minutes")
    p = read(plan(experiments=[waited]), finance())
    assert p["demand"]["status"] == "heard"
    assert "untested" in p["demand"]["title"]


def test_only_goods_are_told_to_try_a_stall():
    """From an audit: a climbing gym was told to sell from a stall for one weekend."""
    gym = read(
        money=finance(), needs={"space": True}, description="An indoor climbing gym"
    )
    said = gym["next"]["title"] + " ".join(a["text"] for a in gym["alternatives"])
    assert "stall" not in said and "borrowed or hired space" in said
    shop = read(money=finance(), needs={"space": True}, description="A juice shop")
    assert "stall" in " ".join(a["text"] for a in shop["alternatives"])
