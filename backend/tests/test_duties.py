"""Safety, privacy and compliance come first. From an audit of the running app: it suggested
putting off electrical safety testing, and a clinic pilot came before the privacy work."""

import pytest
from app.analysis import duties, execution
from app.analysis.execution import Brief, Execution
from tests.test_position import finance, plan, read

PILOT = {
    "id": "t4",
    "title": "Run a two-week pilot at two clinics",
    "due": "2027-01-25",
}
PRIVACY = {
    "id": "t5",
    "title": "Write the patient data privacy notice",
    "due": "2027-02-06",
}
SAFETY_COST = [
    {"name": "Electrical safety testing", "amount": 60000, "essential": False},
    {"name": "Hand tools", "amount": 20000},
]


def test_safety_testing_is_never_offered_as_a_saving():
    money = finance(one_time_costs=SAFETY_COST, opening_cash=100000)
    p = read(money=money, needs={"product": True})
    first = p["alternatives"][0]
    assert "Hand tools" in first["text"] and "Electrical" not in first["text"]
    assert "Do not put off “Electrical safety testing”" in first["detail"]
    assert not any("Electrical" in a["text"] for a in p["alternatives"])
    fit = money["fit_to_budget"]
    assert [x["name"] for x in fit["reduce_first"]] == ["Hand tools"]
    assert not any("Electrical" in s["action"] for s in fit["steps"])


def test_a_pilot_waits_for_the_privacy_work_and_is_not_the_next_step():
    p = read(plan(tasks=[PILOT, PRIVACY]), finance())
    assert "pilot" not in p["next"]["title"]
    order = next(x for x in p["unresolved"] if x["key"] == "order")
    assert order["critical"] and PRIVACY["title"] in order["text"]
    doc = Execution.model_validate({"tasks": [PILOT, PRIVACY]})
    assert [s["id"] for s in execution.stuck(doc)] == ["t4"]
    assert "duty_first" in {i.code for i in execution.check(doc)}


def test_the_warning_goes_once_the_plan_puts_the_duty_first_or_it_is_done():
    linked = plan(tasks=[{**PILOT, "depends_on": ["t5"]}, PRIVACY])
    done = plan(tasks=[PILOT, {**PRIVACY, "status": "done", "evidence": "Signed"}])
    for doc in (linked, done):
        assert duties.too_early(doc.tasks) == []


def test_a_duty_placed_after_the_pilot_is_flagged_without_freezing_both():
    doc = plan(tasks=[PILOT, {**PRIVACY, "depends_on": ["t4"]}])
    assert duties.too_early(doc.tasks)
    assert [s["id"] for s in execution.stuck(doc)] == ["t5"]


def test_a_missing_protection_is_named_only_where_it_applies():
    install = {"id": "t1", "title": "Install the pilot bench"}
    bench = {"needs": {"product": True}, "description": "A solar phone charging bench"}
    p = read(plan(tasks=[install]), **bench)
    assert any(
        x["key"] == "duty" and "electrical" in x["text"] for x in p["unresolved"]
    )
    lamp = {**bench, "description": "A clay oil lamp"}
    p = read(plan(tasks=[install]), **lamp)
    assert not any(x["key"] == "duty" for x in p["unresolved"])


def test_getting_ready_for_a_pilot_is_not_the_pilot():
    for title in ("Choose two clinics for the pilot", "Show a mock-up at the stall"):
        assert not duties.goes_live(title)
    assert not duties.is_duty("Security deposit")
    assert not duties.is_duty("Voltage regulator")
    assert duties.is_duty("Regulatory filing")


def test_a_suggested_plan_puts_duties_before_the_live_step():
    goals = [
        {"title": "Try it", "steps": ["Pilot with one clinic", "Do a security review"]},
        {"title": "Get the trade licence"},
    ]
    doc = execution.starter(Brief.model_validate({"goals": goals}))
    assert [t.title for t in doc.tasks][:2] == [
        "Do a security review",
        "Pilot with one clinic",
    ]
    assert duties.too_early(doc.tasks) == []


CARE = [
    "Training and police checks",
    "Background checks for carers",
    "Water quality testing",
    "Crash mats",
    "Staff training",
]


@pytest.mark.parametrize("cost", CARE)
def test_what_protects_people_is_never_offered_as_a_saving(cost):
    assert duties.is_duty(cost)


@pytest.mark.parametrize("cost", ["Training room chairs", "Climbing holds", "Sofa"])
def test_ordinary_costs_can_still_be_saved_on(cost):
    assert not duties.is_duty(cost)


def test_police_checks_come_before_the_first_visits():
    first = {"id": "t1", "title": "Pilot with three families"}
    check = {"id": "t2", "title": "Police verification of staff"}
    p = read(plan(tasks=[first, check]))
    assert any(x["key"] == "order" and x["critical"] for x in p["unresolved"])


@pytest.mark.parametrize(
    ("about", "needs", "word"),
    [
        ("Trained helpers visiting elderly parents at home", {}, "give care"),
        ("A small bakery and café", {"space": True}, "food safety"),
        ("A rainwater filter for village homes", {"product": True}, "tests the water"),
        ("An indoor climbing gym", {"space": True}, "getting hurt"),
    ],
)
def test_each_kind_of_risk_to_people_is_named_when_no_step_covers_it(
    about, needs, word
):
    tasks = [{"id": "t1", "title": "Launch to the public"}]
    p = read(plan(tasks=tasks), needs=needs, description=about)
    assert any(x["key"] == "duty" and word in x["text"] for x in p["unresolved"])


def test_an_app_for_cafes_is_not_told_to_register_as_a_food_business():
    tasks = [{"id": "t1", "title": "Launch to the public"}]
    about = "A table booking app for cafés"
    p = read(plan(tasks=tasks), needs={"software": True}, description=about)
    assert not any(x["key"] == "duty" for x in p["unresolved"])


def test_a_cost_too_small_to_matter_is_not_offered_as_the_way_to_close_a_gap():
    """From an audit: a ₹200 post was offered against a gap of a lakh."""
    costs = [{"name": "Jig", "amount": 85000}, {"name": "Post", "amount": 200}]
    fit = finance(one_time_costs=costs, opening_cash=1000)["fit_to_budget"]
    assert [x["name"] for x in fit["reduce_first"]] == ["Jig"]
