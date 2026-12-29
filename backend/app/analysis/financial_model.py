"""Startup finances from the numbers a person supplies: capital needed, margins, break-even,
a monthly cash flow in three scenarios, sensitivity and ways to fit a smaller budget.

Everything here is deterministic arithmetic on the inputs (rupees, months). Nothing is looked
up or guessed: a price or cost the person has not given is missing, not estimated, and each
cost line says where its figure came from. The scenarios are planning ranges, not forecasts.

Definitions used throughout:
- Capital needed = one-time costs + working capital + emergency reserve.
- Working capital = `working_capital_months` of (fixed costs + variable costs at the
  conservative sales volume).
- Emergency reserve = `emergency_reserve_months` of fixed costs.
- Tax is `tax_rate` of each month's positive operating profit; losses are not carried forward.
"""

import math
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.analysis import duties

MAX_AMOUNT = (
    10_000_000_000  # a hundred crore: past this an input is almost certainly a typo
)

CostSource = Literal["user_entered", "quote", "estimate"]
SCENARIOS = ("conservative", "expected", "optimistic")


class CostLine(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    amount: float = Field(ge=0, le=MAX_AMOUNT)
    # A line that is not essential is the first to go when the budget is short.
    essential: bool = True
    # "quote" is a supplier's figure the person entered; "estimate" is their own guess.
    source: CostSource = "user_entered"
    from_procurement: bool = False


class FinanceInputs(BaseModel):
    # What one unit is: something sold once, a customer paying every month, or a job done.
    revenue_model: Literal["sale", "subscription", "service"] = "sale"
    # What is counted, in the plural: "benches", "clinics". Blank uses a general word.
    sold_as: str = Field(default="", max_length=40)
    one_time_costs: list[CostLine] = Field(default_factory=list, max_length=100)
    monthly_fixed_costs: list[CostLine] = Field(default_factory=list, max_length=100)
    price_per_unit: float | None = Field(default=None, gt=0, le=MAX_AMOUNT)
    variable_cost_per_unit: float = Field(default=0, ge=0, le=MAX_AMOUNT)
    # Payment fees, commissions and similar costs that scale with revenue (0.02 = 2%).
    other_variable_share: float = Field(default=0, ge=0, le=0.9)
    # Units sold per month once the business is running steadily.
    units_per_month: float | None = Field(default=None, ge=0, le=MAX_AMOUNT)
    ramp_months: int = Field(default=3, ge=0, le=24)
    start_fraction: float = Field(default=0.4, ge=0, le=1)
    monthly_growth: float = Field(default=0, ge=-0.5, le=0.5)
    conservative_factor: float = Field(default=0.7, gt=0, le=1)
    optimistic_factor: float = Field(default=1.3, ge=1, le=3)
    opening_cash: float = Field(default=0, ge=0, le=MAX_AMOUNT)
    # A zero counts as money only when the founder says so; an untouched 0 means unknown.
    opening_cash_confirmed: bool = False
    working_capital_months: float = Field(default=2, ge=0, le=12)
    emergency_reserve_months: float = Field(default=1, ge=0, le=12)
    tax_rate: float = Field(default=0, ge=0, le=0.5)
    horizon_months: int = Field(default=12, ge=1, le=60)

    @model_validator(mode="after")
    def _price_covers_fees(self) -> "FinanceInputs":
        if self.price_per_unit is not None and self.other_variable_share >= 1:
            raise ValueError("other_variable_share must be below 100%")
        return self


_VOLUME = {
    "sale": ("sales", "{} a month", "Each sale leaves"),
    "subscription": (
        "customers",
        "paying {}",
        "Each paying customer leaves, every month,",
    ),
    "service": ("jobs", "{} a month", "Each job leaves"),
}


def volume_words(inputs: FinanceInputs) -> dict:
    """How to speak of the numbers sold: a subscription counts who is paying, not sales."""
    usual, volume, each = _VOLUME[inputs.revenue_model]
    return {
        "model": inputs.revenue_model,
        "volume": volume.format(inputs.sold_as.strip() or usual),
        "each": each,
    }


def rupees(amount: float) -> int:
    """Whole rupees, halves rounded up (Python's round() rounds halves to even)."""
    return int(math.floor(amount + 0.5))


def rupees_text(amount: float) -> str:
    """An amount as the interface writes it, with Indian digit groups: ₹9,21,920.
    Paise are kept only when there are any."""
    whole, paise = divmod(round(abs(amount) * 100), 100)
    head, tail = divmod(whole, 1000)
    groups = f"{tail:03d}" if head else str(tail)
    while head:
        head, pair = divmod(head, 100)
        groups = f"{pair:02d},{groups}" if head else f"{pair},{groups}"
    sign = "-" if amount < 0 else ""
    return f"{sign}₹{groups}" + (f".{paise:02d}" if paise else "")


def _total(lines: list[CostLine]) -> float:
    return sum(line.amount for line in lines)


def contribution_per_unit(
    price: float, variable_cost: float, other_share: float
) -> float:
    return price * (1 - other_share) - variable_cost


def break_even(
    fixed_monthly_costs: float,
    price_per_unit: float,
    variable_cost_per_unit: float,
    other_variable_share: float = 0,
) -> dict:
    """Units and revenue per month that cover the fixed costs, or why there is no such point."""
    if price_per_unit <= 0 or fixed_monthly_costs < 0 or variable_cost_per_unit < 0:
        return {
            "available": False,
            "reason": "Price must be above zero and costs not negative.",
        }
    contribution = contribution_per_unit(
        price_per_unit, variable_cost_per_unit, other_variable_share
    )
    if contribution <= 0:
        return {
            "available": False,
            "reason": "Each sale loses money: the price does not cover the variable costs.",
            "contribution_per_unit": round(contribution, 2),
        }
    if fixed_monthly_costs == 0:
        return {
            "available": False,
            "reason": "Add your monthly costs to see how many sales cover them.",
            "contribution_per_unit": round(contribution, 2),
        }
    # Rounded first: 5.000000001 from binary fractions is 5 sales, not 6.
    units = math.ceil(round(fixed_monthly_costs / contribution, 9))
    return {
        "available": True,
        "contribution_per_unit": round(contribution, 2),
        "contribution_margin": round(contribution / price_per_unit, 4),
        "units_per_month": units,
        "revenue_per_month": rupees(units * price_per_unit),
        "formula": "fixed monthly costs / (price x (1 - fee share) - variable cost per unit)",
    }


def _scenario_units(inputs: FinanceInputs, factor: float, month: int) -> float:
    """Units sold in `month` (1 is the first month open)."""
    assert inputs.units_per_month is not None
    steady = inputs.units_per_month * factor
    if inputs.ramp_months > 0 and month <= inputs.ramp_months:
        share = inputs.start_fraction + (1 - inputs.start_fraction) * (
            (month - 1) / inputs.ramp_months
        )
        return steady * share
    grown_for = max(0, month - (inputs.ramp_months + 1))
    return steady * (1 + inputs.monthly_growth) ** grown_for


def _cash_flow(inputs: FinanceInputs, factor: float) -> dict:
    assert inputs.price_per_unit is not None and inputs.units_per_month is not None
    fixed = _total(inputs.monthly_fixed_costs)
    cash = inputs.opening_cash - _total(inputs.one_time_costs)
    months, lowest, lowest_month = [], cash, 0
    recovers = None
    # Month 0 is setting up: the money can be gone before the first sale.
    runs_out = 0 if rupees(cash) < 0 else None
    for month in range(1, inputs.horizon_months + 1):
        units = _scenario_units(inputs, factor, month)
        revenue = units * inputs.price_per_unit
        variable = (
            units * inputs.variable_cost_per_unit
            + revenue * inputs.other_variable_share
        )
        operating = revenue - variable - fixed
        tax = max(0.0, operating) * inputs.tax_rate
        cash += operating - tax
        if cash < lowest:
            lowest, lowest_month = cash, month
        if runs_out is None and rupees(cash) < 0:
            runs_out = month
        if recovers is None and cash >= inputs.opening_cash:
            recovers = month
        months.append(
            {
                "month": month,
                "units": round(units, 1),
                "revenue": rupees(revenue),
                "variable_costs": rupees(variable),
                "fixed_costs": rupees(fixed),
                "operating_profit": rupees(revenue) - rupees(variable) - rupees(fixed),
                "tax": rupees(tax),
                "cash_at_end": rupees(cash),
            }
        )
    return {
        "factor": factor,
        "months": months,
        "lowest_cash": rupees(lowest),
        "lowest_cash_month": lowest_month,
        "cash_runs_out_in_month": runs_out,
        "setup_cost_recovered_in_month": recovers,
        "cash_at_end_of_horizon": months[-1]["cash_at_end"],
    }


def capital_needed(inputs: FinanceInputs) -> dict:
    fixed = _total(inputs.monthly_fixed_costs)
    one_time = _total(inputs.one_time_costs)
    variable = 0.0
    if inputs.price_per_unit is not None and inputs.units_per_month is not None:
        units = inputs.units_per_month * inputs.conservative_factor
        variable = (
            units * inputs.variable_cost_per_unit
            + units * inputs.price_per_unit * inputs.other_variable_share
        )
    working = inputs.working_capital_months * (fixed + variable)
    reserve = inputs.emergency_reserve_months * fixed
    # The total is the sum of the rounded parts, so what is shown always adds up.
    parts = {
        "one_time_costs": rupees(one_time),
        "working_capital": rupees(working),
        "emergency_reserve": rupees(reserve),
    }
    total = sum(parts.values())
    known = inputs.opening_cash > 0 or inputs.opening_cash_confirmed
    available = rupees(inputs.opening_cash) if known else None
    return {
        **parts,
        "total": total,
        # Without set-up costs the total is only part of what is needed.
        "provisional": not inputs.one_time_costs or not inputs.monthly_fixed_costs,
        # None: funding not yet confirmed, so there is no gap or surplus to state.
        "available": available,
        # Positive: money left over; negative: how much more is needed.
        "surplus_or_shortfall": None if available is None else available - total,
        "monthly_fixed_costs": rupees(fixed),
    }


def sensitivity(inputs: FinanceInputs) -> list[dict]:
    """How the expected scenario moves when one input changes at a time."""
    base = _cash_flow(inputs, 1.0)["cash_at_end_of_horizon"]
    rows = []

    def row(parameter: str, change: float, changed: FinanceInputs) -> dict:
        be = break_even(
            _total(changed.monthly_fixed_costs),
            changed.price_per_unit or 0,
            changed.variable_cost_per_unit,
            changed.other_variable_share,
        )
        cash = _cash_flow(changed, 1.0)["cash_at_end_of_horizon"]
        return {
            "parameter": parameter,
            "change": change,
            "break_even_units": be.get("units_per_month"),
            "cash_at_end_of_horizon": cash,
            "difference_from_expected": cash - base,
        }

    for change in (-0.2, -0.1, 0.1, 0.2):
        assert inputs.price_per_unit is not None and inputs.units_per_month is not None
        rows.append(
            row(
                "price",
                change,
                inputs.model_copy(
                    update={"price_per_unit": inputs.price_per_unit * (1 + change)}
                ),
            )
        )
        rows.append(
            row(
                "sales volume",
                change,
                inputs.model_copy(
                    update={"units_per_month": inputs.units_per_month * (1 + change)}
                ),
            )
        )
        rows.append(
            row(
                "variable cost per unit",
                change,
                inputs.model_copy(
                    update={
                        "variable_cost_per_unit": inputs.variable_cost_per_unit
                        * (1 + change)
                    }
                ),
            )
        )
        scaled = [
            line.model_copy(update={"amount": line.amount * (1 + change)})
            for line in inputs.monthly_fixed_costs
        ]
        rows.append(
            row(
                "monthly fixed costs",
                change,
                inputs.model_copy(update={"monthly_fixed_costs": scaled}),
            )
        )
    return rows


def fit_to_budget(inputs: FinanceInputs, budget: float) -> dict:
    """Ways to bring the capital needed down to `budget`, cheapest sacrifice first.

    `reduce_first` names the largest set-up costs, where a smaller scope, a rented or a used
    option should be priced before any cushion is spent. Step 1 drops optional one-time
    items, largest first. Step 2 shortens the working-capital and reserve cushions, which
    saves money but makes a bad month riskier; those steps are marked so the person can
    refuse them."""
    steps: list[dict] = []
    working = inputs
    needed = capital_needed(working)["total"]
    fits = needed <= budget
    for line in sorted(
        (
            l
            for l in inputs.one_time_costs
            if not l.essential and not duties.is_duty(l.name)
        ),
        key=lambda l: -l.amount,
    ):
        if fits:
            break
        working = working.model_copy(
            update={
                "one_time_costs": [l for l in working.one_time_costs if l is not line]
            }
        )
        needed = capital_needed(working)["total"]
        fits = needed <= budget
        steps.append(
            {
                "action": f"Postpone or skip '{line.name}'",
                "saves": rupees(line.amount),
                "needed_after": needed,
                "reduces_safety_margin": False,
            }
        )
    for field, floor, label in (
        ("working_capital_months", 1.0, "Hold only 1 month of working capital"),
        ("emergency_reserve_months", 0.0, "Hold no emergency reserve"),
    ):
        current = getattr(working, field)
        if fits or current <= floor:
            continue
        working = working.model_copy(update={field: floor})
        new_needed = capital_needed(working)["total"]
        steps.append(
            {
                "action": label,
                "saves": needed - new_needed,
                "needed_after": new_needed,
                "reduces_safety_margin": True,
            }
        )
        needed = new_needed
        fits = needed <= budget
    before = capital_needed(inputs)["total"]
    return {
        "budget": rupees(budget),
        "needed_before": before,
        "short_by": max(0, before - rupees(budget)),
        # Where a smaller or cheaper version helps most. No saving is assumed.
        "reduce_first": [
            {
                "name": l.name,
                "amount": rupees(l.amount),
                "from_procurement": l.from_procurement,
            }
            # A deposit is fixed by whoever asks for it, and safety, privacy and compliance
            # work is never where to save.
            for l in sorted(
                (
                    l
                    for l in inputs.one_time_costs
                    if "deposit" not in l.name.lower()
                    and not duties.is_duty(l.name)
                    # Saving on a ₹200 part does nothing for a gap of a lakh.
                    and l.amount >= 0.05 * (before - budget)
                ),
                key=lambda l: -l.amount,
            )[:3]
        ]
        if before > budget
        else [],
        "steps": steps,
        "needed_after": needed,
        "fits": fits,
        "still_short_by": 0 if fits else rupees(needed - budget),
    }


def steady_month(inputs: FinanceInputs) -> dict:
    """One ordinary month once sales have settled: what comes in, goes out and is left."""
    assert inputs.price_per_unit is not None and inputs.units_per_month is not None
    revenue = inputs.units_per_month * inputs.price_per_unit
    variable = (
        inputs.units_per_month * inputs.variable_cost_per_unit
        + revenue * inputs.other_variable_share
    )
    fixed = _total(inputs.monthly_fixed_costs)
    return {
        "revenue": rupees(revenue),
        "variable_costs": rupees(variable),
        "fixed_costs": rupees(fixed),
        "left": rupees(revenue) - rupees(variable) - rupees(fixed),
    }


def missing_inputs(inputs: FinanceInputs) -> list[str]:
    missing = []
    if inputs.price_per_unit is None:
        missing.append("price per unit")
    if inputs.units_per_month is None:
        missing.append("expected units sold per month")
    if not inputs.monthly_fixed_costs:
        missing.append("monthly fixed costs (rent, wages, utilities)")
    if not inputs.one_time_costs:
        missing.append("one-time setup costs")
    return missing


def plan(inputs: FinanceInputs) -> dict:
    """The full picture for a set of inputs; sections that need a missing input are left out
    and the missing inputs are listed."""
    result: dict = {
        "missing_inputs": missing_inputs(inputs),
        "capital": capital_needed(inputs),
        "assumptions": {
            "working_capital_months": inputs.working_capital_months,
            "emergency_reserve_months": inputs.emergency_reserve_months,
            "tax_rate": inputs.tax_rate,
            "ramp_months": inputs.ramp_months,
            "start_fraction": inputs.start_fraction,
            "monthly_growth": inputs.monthly_growth,
            "scenario_factors": {
                "conservative": inputs.conservative_factor,
                "expected": 1.0,
                "optimistic": inputs.optimistic_factor,
            },
            "note": "Planning ranges from the figures entered, not forecasts or guarantees.",
        },
        "cost_sources": _sources(inputs),
        "cost_lines": {
            "one_time": [l.model_dump() for l in inputs.one_time_costs],
            "monthly": [l.model_dump() for l in inputs.monthly_fixed_costs],
        },
        "words": volume_words(inputs),
        "planned_units": inputs.units_per_month,
    }
    fixed = _total(inputs.monthly_fixed_costs)
    if inputs.price_per_unit is not None:
        be = break_even(
            fixed,
            inputs.price_per_unit,
            inputs.variable_cost_per_unit,
            inputs.other_variable_share,
        )
        left = contribution_per_unit(
            inputs.price_per_unit,
            inputs.variable_cost_per_unit,
            inputs.other_variable_share,
        )
        result["unit_economics"] = {
            "price_per_unit": inputs.price_per_unit,
            "variable_cost_per_unit": inputs.variable_cost_per_unit,
            "fee_share": inputs.other_variable_share,
            "fee_per_unit": round(
                inputs.price_per_unit * inputs.other_variable_share, 2
            ),
            "gross_margin": round(
                (inputs.price_per_unit - inputs.variable_cost_per_unit)
                / inputs.price_per_unit,
                4,
            ),
            "contribution_per_unit": round(left, 2),
            "contribution_margin": round(left / inputs.price_per_unit, 4),
        }
        result["break_even"] = be
        if inputs.units_per_month is not None:
            factors = {
                "conservative": inputs.conservative_factor,
                "expected": 1.0,
                "optimistic": inputs.optimistic_factor,
            }
            result["cash_flow"] = {
                name: _cash_flow(inputs, factor) for name, factor in factors.items()
            }
            result["sensitivity"] = sensitivity(inputs)
            result["steady_month"] = steady_month(inputs)
    if result["capital"]["available"] is not None:
        result["fit_to_budget"] = fit_to_budget(inputs, inputs.opening_cash)
    return result


def _sources(inputs: FinanceInputs) -> dict:
    counts = {"user_entered": 0, "quote": 0, "estimate": 0}
    for line in [*inputs.one_time_costs, *inputs.monthly_fixed_costs]:
        counts[line.source] += 1
    return {
        **counts,
        "note": "quote = a supplier figure you entered; estimate = your own guess. "
        "None of these figures is a verified market price.",
    }


def summarize(result: dict) -> str:
    """A short plain-text reading of `plan()` for the assistant and the page."""
    cap = result["capital"]
    parts = [
        f"Capital needed: {rupees_text(cap['total'])} (setup {rupees_text(cap['one_time_costs'])}, "
        f"working capital {rupees_text(cap['working_capital'])}, reserve {rupees_text(cap['emergency_reserve'])})."
    ]
    if cap["available"] is None:
        parts.append("Funding not yet confirmed.")
    else:
        gap = cap["surplus_or_shortfall"]
        parts.append(
            f"You have {rupees_text(cap['available'])}: "
            + (
                f"{rupees_text(gap)} to spare."
                if gap >= 0
                else f"{rupees_text(-gap)} short."
            )
        )
    if unit := result.get("unit_economics"):
        fee = (
            f", less {unit['fee_share'] * 100:g}% payment and other fees "
            f"({rupees_text(unit['fee_per_unit'])})"
            if unit["fee_share"]
            else ""
        )
        parts.append(
            f"{result['words']['each']} {rupees_text(unit['contribution_per_unit'])}: "
            f"price {rupees_text(unit['price_per_unit'])}, less its own cost "
            f"{rupees_text(unit['variable_cost_per_unit'])}{fee}."
        )
    if month := result.get("steady_month"):
        parts.append(
            f"A settled month: {rupees_text(month['revenue'])} in, "
            f"{rupees_text(month['variable_costs'] + month['fixed_costs'])} out, "
            f"{rupees_text(month['left'])} left before tax."
        )
    be = result.get("break_even")
    if be and be["available"]:
        parts.append(
            f"Break-even: {be['units_per_month']:,} {result['words']['volume']} (about "
            f"{rupees_text(be['revenue_per_month'])} revenue)."
        )
    elif be:
        parts.append(f"No break-even: {be['reason']}")
    flow = result.get("cash_flow")
    if flow:
        horizon = len(flow["expected"]["months"])
        for name in SCENARIOS:
            f = flow[name]
            out, end = f["cash_runs_out_in_month"], f["cash_at_end_of_horizon"]
            if cap["available"] is None:
                parts.append(
                    f"{name.capitalize()}: after {horizon} months, set-up costs included, "
                    f"{rupees_text(abs(end))} {'less' if end < 0 else 'more'} than you "
                    "start with."
                )
                continue
            parts.append(
                f"{name.capitalize()}: cash after {horizon} months {rupees_text(end)}"
                + (
                    ""
                    if out is None
                    else f", runs out in month {out}"
                    if out
                    else ", runs out while setting up"
                )
                + "."
            )
    if result["missing_inputs"]:
        parts.append("Still needed: " + "; ".join(result["missing_inputs"]) + ".")
    return " ".join(parts)
