"""Execution records: deterministic summaries, checks and typed operations, then the API."""

from datetime import date

from app.analysis import execution as ex
from test_support import share, venture
from tests.test_planning_api import url

TODAY = date(2026, 12, 15)


def add(doc, collection, **item):
    out = ex.apply_operations(
        doc, [{"op": "add_item", "collection": collection, "item": item}], TODAY
    )
    assert not out.refused, out.refused
    return out.document


def sample():
    d = ex.Execution()
    d = add(d, "milestones", title="Open the shop")
    d = add(
        d,
        "tasks",
        title="Sign lease",
        status="done",
        evidence="signed copy",
        milestone="milestone-1",
    )
    d = add(
        d,
        "tasks",
        title="Fit out",
        depends_on=["task-1"],
        milestone="milestone-1",
        due="2026-12-18",
        status="doing",
    )
    d = add(
        d,
        "tasks",
        title="Hire barista",
        depends_on=["task-2"],
        due="2026-12-10",
        priority="high",
    )
    return d


def test_progress_blockers_and_this_week_come_from_the_records():
    d = sample()
    assert ex.milestone_progress(d)[0]["percent"] == 50
    # Waiting for earlier work is not the same as blocked, and is counted apart.
    shown = ex.summary(d, today=TODAY)
    assert [b["title"] for b in shown["waiting"]] == ["Hire barista"]
    assert shown["blocked"] == []
    assert [t["title"] for t in ex.this_week(d, TODAY)] == ["Fit out"]
    assert any(i.code == "overdue" for i in ex.check(d, TODAY))


def test_a_dependency_loop_or_missing_link_is_refused():
    d = sample()
    out = ex.apply_operations(
        d,
        [
            {
                "op": "update_item",
                "collection": "tasks",
                "id": "task-1",
                "changes": {"depends_on": ["task-3"]},
            }
        ],
        TODAY,
    )
    assert out.refused and "depends on itself" in out.refused[0]["reason"]
    out = ex.apply_operations(
        d,
        [
            {
                "op": "add_item",
                "collection": "tasks",
                "item": {"title": "x", "milestone": "ghost"},
            }
        ],
        TODAY,
    )
    assert out.refused


def test_dates_that_cannot_all_hold_are_pointed_out():
    plan = ex.Execution(
        milestones=[ex.Milestone(id="m1", title="Pilot live", due="2027-01-27")],
        tasks=[
            ex.Task(id="t1", title="Security review", due="2027-01-29"),
            ex.Task(
                id="t2",
                title="Run the pilot",
                due="2027-01-28",
                milestone="m1",
                depends_on=["t1"],
            ),
        ],
    )

    def said():
        found = ex.check(plan, today=ex.date(2027, 1, 1))
        return {i.code: i.message for i in found}

    assert "after its milestone 'Pilot live' on 2027-01-27" in said()["after_milestone"]
    assert "before 'Security review' on 2027-01-29" in said()["dates_out_of_order"]

    plan.milestones[0].due = plan.tasks[1].due = "2027-02-15"
    assert not {"after_milestone", "dates_out_of_order"} & said().keys()


def test_done_needs_no_invented_evidence_but_is_flagged_and_dated():
    d = add(ex.Execution(), "tasks", title="Register")
    out = ex.apply_operations(
        d,
        [
            {
                "op": "update_item",
                "collection": "tasks",
                "id": "task-1",
                "changes": {"status": "done"},
            }
        ],
        TODAY,
    ).document
    assert out.tasks[0].done_on == "2026-12-15"
    assert any(i.code == "no_evidence" for i in ex.check(out, TODAY))


def test_risk_order_is_the_persons_own_rating_and_closed_risks_drop_out():
    d = add(
        ex.Execution(), "risks", description="Supplier delay", likelihood=4, impact=4
    )
    d = add(d, "risks", description="Rent rise", likelihood=2, impact=3)
    d = add(d, "risks", description="Old", likelihood=5, impact=5, status="closed")
    order = ex.risk_order(d)
    assert [r["description"] for r in order] == [
        "Supplier delay",
        "Rent rise",
    ] and order[0]["rating"] == 16


def test_variance_sets_actuals_beside_the_expected_plan_month():
    d = add(ex.Execution(), "actuals", month=1, revenue=40000, expenses=45000)
    plan = [
        {
            "month": 1,
            "revenue": 48000,
            "variable_costs": 12800,
            "fixed_costs": 30000,
            "tax": 0,
        }
    ]
    row = ex.variance(d, plan)[0]
    assert (
        row["revenue_difference"] == -8000
        and row["expense_difference"] == 2200
        and row["actual_profit"] == -5000
    )
    assert ex.variance(d, [])[0]["planned_revenue"] is None


def test_unknown_operations_and_bad_fields_are_refused_not_run():
    out = ex.apply_operations(
        ex.Execution(),
        [
            {"op": "exec", "code": "1"},
            {
                "op": "add_item",
                "collection": "tasks",
                "item": {"title": "x", "due": "tomorrow"},
            },
        ],
        TODAY,
    )
    assert len(out.refused) == 2 and not out.applied


def test_the_starter_gives_pointers_not_requirements():
    d = ex.starter(ex.Brief(goals=["Find a site"], risks=["Cash runs short"]), TODAY)
    assert (
        d.tasks[0].title == "Find a site"
        and d.risks[0].description == "Cash runs short"
    )
    assert d.legal and all(
        p.source_url.startswith("https://") and p.checked_on is None for p in d.legal
    )


def execution(sid, name=""):
    return url(sid, f"execution{name}")


def test_execution_api_saves_proposes_and_isolates(client, make_user_client):
    sid = venture(client)
    brief = {"goals": ["Find a site"], "risks": []}
    proposal = client.post(execution(sid, "/start"), json={"brief": brief}).json()
    assert proposal["status"] == "pending"
    client.post(
        execution(sid, "/proposal/approve"),
        json={"base_version": proposal["base_version"]},
    )
    view = client.get(execution(sid)).json()
    assert view["saved"]["version"] == 1 and view["summary"]["counts"]["tasks"] == 1
    ops = [
        {
            "op": "add_item",
            "collection": "actuals",
            "item": {"month": 1, "revenue": 1000, "expenses": 500},
        }
    ]
    edit = client.post(execution(sid, "/operations"), json={"operations": ops}).json()
    client.post(
        execution(sid, "/proposal/approve"), json={"base_version": edit["base_version"]}
    )
    assert (
        client.get(execution(sid)).json()["summary"]["variance"][0]["actual_profit"]
        == 500
    )
    viewer = make_user_client("exec-viewer@example.com")
    stranger = make_user_client("exec-stranger@example.com")
    assert share(client, sid, "exec-viewer@example.com", "viewer").status_code in (
        200,
        201,
    )
    assert viewer.get(execution(sid)).status_code == 200
    assert (
        viewer.post(execution(sid, "/operations"), json={"operations": ops}).status_code
        == 403
    )
    assert stranger.get(execution(sid)).status_code in (403, 404)


def test_goals_with_steps_become_milestones_and_dependent_tasks():
    brief = ex.Brief(
        goals=[
            {"title": "Recruit tutors", "steps": ["List schools", "Invite tutors"]},
            {"title": "Run a pilot", "steps": ["Book lessons"], "after": [1, 2, 9]},
            "Collect feedback",
        ]
    )
    d = ex.starter(brief, TODAY)
    assert [m.title for m in d.milestones] == ["Recruit tutors", "Run a pilot"]
    assert [(t.title, t.milestone, t.depends_on) for t in d.tasks] == [
        ("List schools", "milestone-1", []),
        ("Invite tutors", "milestone-1", ["task-1"]),
        ("Book lessons", "milestone-2", ["task-2"]),
        ("Collect feedback", None, []),
    ]
    assert all(t.due is None for t in d.tasks)  # no invented dates
    assert not [i for i in ex.check(d, TODAY) if i.severity == "error"]


def test_drafting_a_first_plan_keeps_a_result_recorded_before_there_was_one(client):
    sid = venture(client)
    asked = {
        "id": "experiment-1",
        "hypothesis": "People will pay",
        "status": "finished",
        "result": "2 of 12 paid",
    }
    saved = client.put(
        f"/api/v1/startups/{sid}/execution",
        json={"document": {"experiments": [asked]}, "base_version": 0},
    )
    assert saved.status_code == 200, saved.text
    r = client.post(
        f"/api/v1/startups/{sid}/execution/start",
        json={"brief": {"goals": ["Open the shop"]}},
    )
    draft = r.json()["document"]
    assert [t["title"] for t in draft["tasks"]] == ["Open the shop"]
    assert draft["experiments"][0]["result"] == "2 of 12 paid"
    assert draft["legal"]
