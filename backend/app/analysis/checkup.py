"""A venture checkup: plain rules read over the venture's own saved records.

This is decision support, not a prediction. No score and no probability of success is made:
each check states what it read, what it found and what to do next, and a venture with no
record for an area is "not started", never "failing". A saved file, design or list is
"recorded": work exists, and nothing about its quality has been checked."""

from datetime import date

from app.analysis import discovery
from app.analysis.execution import Execution
from app.analysis.financial_model import rupees_text
from app.schemas.discovery import Budget

# Below this, the planned volume has little room over the volume needed to break even.
THIN_MARGIN_OF_SAFETY = 1.2
LOW_CONTRIBUTION_MARGIN = 0.2


# Why each area matters and which saved record it reads, shown beside every finding.
_REASON = {
    "Demand": (
        "Money and designs cannot make up for customers who do not want this.",
        "Recorded experiments, feedback and actual sales in the Launch plan.",
    ),
    "Finance": ("The other checks need these numbers.", "Your saved finance inputs."),
    "Funding": (
        "A venture that cannot pay its opening costs stalls before it earns.",
        "Opening cash and startup costs in Finance.",
    ),
    "Break-even": (
        "Below break-even, a month ends with a loss.",
        "Planned units, price and costs in Finance.",
    ),
    "Cash in the cautious case": (
        "Running out of cash ends a venture even if it would later be profitable.",
        "Month-by-month cash of the cautious scenario in Finance.",
    ),
    "Margin per sale": (
        "A thin margin leaves little room for a bad month.",
        "Price and variable cost per sale in Finance.",
    ),
    "Budget": (
        "A plan that costs more than you mean to spend needs a decision first.",
        "Capital needed in Finance and your budget answer.",
    ),
    "Execution": (
        "A plan only moves when its tasks have dates.",
        "Tasks and due dates in the Launch plan.",
    ),
    "Evidence": (
        "An assumption without a source is a guess a reader cannot check.",
        "Files attached to this venture.",
    ),
    "Procurement": (
        "What has to be bought decides much of the starting cost.",
        "The saved procurement record.",
    ),
    "Design": (
        "The design decides what has to be bought and built.",
        "The saved design record.",
    ),
}


def _check(area: str, status: str, found: str, next_step: str, tab: str) -> dict:
    why, based_on = _REASON[area]
    return {
        "area": area,
        "status": status,
        "found": found,
        "why": why,
        "based_on": based_on,
        "next": next_step,
        "tab": tab,
    }


def _volume(result: dict) -> str:
    return (result.get("words") or {}).get("volume", "sales a month")


def _finance_checks(inputs: dict, result: dict) -> list[dict]:
    if result["missing_inputs"]:
        return [
            _check(
                "Finance",
                "not_started",
                "Missing: " + "; ".join(result["missing_inputs"]),
                "Enter these in Finance so the figures can be checked.",
                "finance",
            )
        ]
    checks = []
    capital = result["capital"]
    if capital["available"] is None:
        checks.append(
            _check(
                "Funding",
                "not_started",
                f"Funding not yet confirmed. {rupees_text(capital['total'])} is needed.",
                "Enter the money you have in Finance, even if it is nothing yet.",
                "finance",
            )
        )
    elif capital["surplus_or_shortfall"] < 0:
        checks.append(
            _check(
                "Funding",
                "gap",
                f"{rupees_text(capital['total'])} is needed and {rupees_text(capital['available'])} is "
                f"available: short by {rupees_text(-capital['surplus_or_shortfall'])}.",
                "Start smaller or price cheaper options before cutting your reserves.",
                "finance",
            )
        )
    else:
        checks.append(
            _check(
                "Funding",
                "ok",
                f"{rupees_text(capital['available'])} covers the {rupees_text(capital['total'])} needed, "
                "if your cost figures hold.",
                "Replace estimates with quotes. Enough money does not show there is demand.",
                "finance",
            )
        )
    needed = result["break_even"].get("units_per_month")
    planned = inputs.get("units_per_month")
    if needed and planned is not None:
        ratio = planned / needed
        status = (
            "gap" if ratio < 1 else "watch" if ratio < THIN_MARGIN_OF_SAFETY else "ok"
        )
        checks.append(
            _check(
                "Break-even",
                status,
                f"You plan {planned:,.0f} {_volume(result)}; {needed:,.0f} cover the costs. "
                "The planned number has not been observed.",
                "Test the planned volume with real customers before spending on it.",
                "finance",
            )
        )
    cautious = result["cash_flow"]["conservative"]
    out = cautious["cash_runs_out_in_month"]
    if capital["available"] is None:
        # Nothing is known about the money, so a month when it runs out cannot be.
        cash = (
            "watch",
            f"At least {rupees_text(-cautious['lowest_cash'])} is needed to stay above "
            "zero in this case.",
            "Enter the money you have in Finance, even if it is nothing yet.",
        )
    elif out == 0:
        cash = (
            "gap",
            "The money you have does not cover the set-up costs.",
            "Cut or delay costs, or add funding before you commit to any.",
        )
    elif out:
        cash = (
            "gap",
            f"Cash falls below zero in month {out}.",
            "Cut or delay costs, or add funding before that month.",
        )
    else:
        cash = (
            "ok",
            "Cash stays above zero in the conservative scenario.",
            "Recheck after any new cost.",
        )
    checks.append(_check("Cash in the cautious case", *cash, "finance"))
    margin = result["unit_economics"]["contribution_margin"]
    if margin < LOW_CONTRIBUTION_MARGIN:
        checks.append(
            _check(
                "Margin per sale",
                "watch" if margin > 0 else "gap",
                f"Each sale leaves {margin:.0%} after variable costs.",
                "Look at price and per-unit cost.",
                "finance",
            )
        )
    return checks


def _budget_check(result: dict, budget: Budget | None) -> list[dict]:
    """The plan's cost beside the budget given in discovery. Only rupees can be compared."""
    if (
        result["missing_inputs"]
        or not budget
        or budget.currency != "INR"
        or budget.maximum is None
    ):
        return []
    needed = result["capital"]["total"]
    over = needed > budget.maximum
    return [
        _check(
            "Budget",
            "watch" if over else "ok",
            f"The plan needs {rupees_text(needed)}; you gave a budget of "
            f"{discovery.budget_text(budget)}.",
            "Cut or rent one large item, or raise the budget in your answers."
            if over
            else "Keep new costs inside it.",
            "finance",
        )
    ]


def _execution_check(execution: Execution, today: str) -> dict:
    if not execution.tasks:
        return _check(
            "Execution",
            "not_started",
            "No tasks are recorded.",
            "Turn the plan into dated tasks.",
            "execution",
        )
    open_tasks = [t for t in execution.tasks if t.status != "done"]
    late = [t for t in open_tasks if t.due and t.due < today]
    found = (
        f"{len(execution.tasks) - len(open_tasks)} of {len(execution.tasks)} tasks done"
    )
    if late:
        return _check(
            "Execution",
            "watch",
            f"{found}; {len(late)} overdue.",
            f"Start with: {late[0].title}.",
            "execution",
        )
    return _check(
        "Execution",
        "recorded",
        f"{found}. None is overdue.",
        "Record what each finished task showed, not only that it is done.",
        "execution",
    )


def run(
    finance_inputs: dict,
    finance_result: dict,
    execution: Execution,
    evidence_files: int,
    saved: set[str],
    today: str | None = None,
    needs: dict | None = None,
    budget: Budget | None = None,
    demand: dict | None = None,
) -> list[dict]:
    """`saved` names the areas that have a saved record (design, procurement and so on).
    An area the venture does not need is left out unless something is saved there."""
    checks = _finance_checks(finance_inputs, finance_result)
    if demand:
        checks.append(
            _check(
                "Demand",
                {"paid": "ok", "against": "gap", "untested": "gap"}.get(
                    demand["status"], "watch"
                ),
                demand["title"] + ".",
                demand["does_not_show"],
                "launch",
            )
        )
    checks += _budget_check(finance_result, budget)
    checks.append(_execution_check(execution, today or date.today().isoformat()))
    checks.append(
        _check(
            "Evidence",
            "recorded" if evidence_files else "gap",
            f"{evidence_files} file{'s' if evidence_files != 1 else ''} attached. Nobody has "
            "checked what they show."
            if evidence_files
            else "No file is attached to support what the plan assumes.",
            "Attach quotes, interviews or test results to the record they support.",
            "evidence",
        )
    )
    for area, kind, tab in (
        ("Procurement", "procurement", "procurement"),
        ("Design", "design", "design"),
    ):
        has = any(s.startswith(kind) for s in saved)
        studios = ("space", "product", "software") if kind == "design" else (kind,)
        if not has and needs and not any(needs[s] for s in studios):
            continue
        checks.append(
            _check(
                area,
                "recorded" if has else "not_started",
                "A list is saved. Its prices are the ones you entered."
                if has and area == "Procurement"
                else "A concept is saved. That does not show it can be built or approved."
                if has
                else f"No {area.lower()} record is saved.",
                f"Start it in {area}."
                if not has
                else "Check its costs against quotes."
                if area == "Procurement"
                else "Show it to someone who would use it or build it.",
                tab,
            )
        )
    return checks
