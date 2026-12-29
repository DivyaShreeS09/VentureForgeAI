from app.analysis import checkup
from app.analysis.execution import Execution

NO_RESULT = {"missing_inputs": ["price per unit"]}


def result(shortfall=0, needed=100, low_cash=None, margin=0.5):
    months = [
        {"month": 1, "cash_at_end": 5},
        {"month": 2, "cash_at_end": low_cash or 5},
    ]
    return {
        "missing_inputs": [],
        "capital": {"total": 1000, "available": 1000 + shortfall, "surplus_or_shortfall": shortfall},
        "break_even": {"units_per_month": needed},
        "cash_flow": {
            "conservative": {
                "months": months,
                "cash_runs_out_in_month": 2 if low_cash else None,
                "lowest_cash": low_cash or 0,
            }
        },
        "unit_economics": {"contribution_margin": margin},
    }  # fmt: skip


def by_area(checks):
    return {c["area"]: c for c in checks}


def test_an_empty_venture_is_not_started_rather_than_failing():
    checks = by_area(checkup.run({}, NO_RESULT, Execution(), 0, set()))
    assert checks["Finance"]["status"] == "not_started"
    assert checks["Execution"]["status"] == "not_started"
    assert checks["Design"]["status"] == "not_started"
    assert all(c["status"] != "failing" for c in checks.values())


def test_finance_rules_report_the_figures_they_read():
    checks = by_area(
        checkup.run(
            {"units_per_month": 90},
            result(-500, 100, low_cash=-3),
            Execution(),
            2,
            set(),
        )
    )
    assert checks["Funding"]["status"] == "gap" and "₹500" in checks["Funding"]["found"]
    assert checks["Break-even"]["status"] == "gap"
    assert checks["Cash in the cautious case"]["found"].endswith("month 2.")
    # A file is a record that somebody attached something, not a finding.
    assert checks["Evidence"]["status"] == "recorded"


def test_enough_volume_and_cash_pass_and_a_thin_margin_is_watched():
    ok = by_area(
        checkup.run(
            {"units_per_month": 150},
            result(margin=0.1),
            Execution(),
            0,
            {"design_scene"},
        )
    )
    assert ok["Break-even"]["status"] == "ok"
    assert ok["Margin per sale"]["status"] == "watch"
    assert ok["Design"]["status"] == "recorded"
    assert ok["Evidence"]["status"] == "gap"
    assert (
        by_area(checkup.run({"units_per_month": 110}, result(), Execution(), 0, set()))[
            "Break-even"
        ]["status"]
        == "watch"
    )


def test_unknown_money_is_not_read_as_no_money():
    known = result(low_cash=-3000)
    known["capital"].update(available=None, surplus_or_shortfall=None)
    checks = by_area(checkup.run({"units_per_month": 0}, known, Execution(), 0, set()))
    cash = checks["Cash in the cautious case"]
    assert "₹3,000 is needed" in cash["found"] and "below zero" not in cash["found"]
    # A planned volume of nothing is a gap, not a check to leave out.
    assert checks["Break-even"]["status"] == "gap"


def test_overdue_tasks_are_named():
    execution = Execution.model_validate(
        {
            "tasks": [
                {
                    "id": "t1",
                    "title": "Call the supplier",
                    "status": "todo",
                    "due": "2020-01-01",
                }
            ]
        }
    )
    check = checkup.run({}, NO_RESULT, execution, 0, set(), today="2026-12-19")[1]
    assert check["status"] == "watch" and "Call the supplier" in check["next"]
