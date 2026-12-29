"""What a venture has to obtain, and what each way of obtaining it costs.

There is no price catalogue here. Every price is one the person entered (their own estimate or
a supplier's quotation), and every option keeps that source. An item with no priced option is
reported as needing a quote; it is never given a made-up price. The totals feed the finance
engine as one-time and monthly cost lines.
"""

import math
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.analysis.financial_model import (
    MAX_AMOUNT,
    CostLine,
    CostSource,
    FinanceInputs,
    rupees,
    rupees_text,
)

OptionKind = Literal["new", "used", "rent"]


class Option(BaseModel):
    kind: OptionKind
    # Price of one unit to buy, or one unit's monthly rent when kind is "rent".
    unit_price: float = Field(ge=0, le=MAX_AMOUNT)
    # Rent only: paid once at the start.
    deposit: float = Field(default=0, ge=0, le=MAX_AMOUNT)
    # One-time delivery or installation for the whole quantity.
    delivery: float = Field(default=0, ge=0, le=MAX_AMOUNT)
    # A name the person typed in; nothing here checks that a supplier exists.
    supplier: str = Field(default="", max_length=120)
    source: CostSource = "estimate"
    lead_time_days: int | None = Field(default=None, ge=0, le=730)
    note: str = Field(default="", max_length=300)


class Item(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    quantity: float = Field(default=1, gt=0, le=100_000)
    specification: str = Field(default="", max_length=300)
    essential: bool = True
    options: list[Option] = Field(default_factory=list, max_length=6)
    # The option kind the person picked; without one the cheapest over the horizon is used.
    chosen: OptionKind | None = None


def _priced(option: Option) -> bool:
    """A price of zero is a form nobody has filled in yet, not something free. Only a rent
    with a deposit can really cost nothing a month."""
    return option.unit_price > 0 or option.deposit > 0


def _deposit(option: Option) -> float:
    return option.deposit if option.kind == "rent" else 0.0


def _costs(item: Item, option: Option, months: int) -> dict:
    """Money out for one option: at the start, every month, and in total over `months`."""
    if option.kind == "rent":
        upfront = option.deposit + option.delivery
        monthly = item.quantity * option.unit_price
    else:
        upfront = item.quantity * option.unit_price + option.delivery
        monthly = 0.0
    return {
        "kind": option.kind,
        "supplier": option.supplier,
        "source": option.source,
        "lead_time_days": option.lead_time_days,
        "note": option.note,
        "upfront": rupees(upfront),
        # What the up-front figure is made of, so that a total never hides a charge.
        "goods": rupees(upfront - option.delivery - _deposit(option)),
        "delivery": rupees(option.delivery),
        "deposit": rupees(_deposit(option)),
        "monthly": rupees(monthly),
        "total_over_horizon": rupees(upfront + monthly * months),
    }


def rent_cheaper_for_months(
    buy_upfront: float, rent_upfront: float, rent_monthly: float
):
    """Whole months for which renting has cost less than buying so far, or None if never."""
    if buy_upfront <= rent_upfront:
        return None
    if rent_monthly == 0:
        return math.inf
    return math.ceil((buy_upfront - rent_upfront) / rent_monthly) - 1


def _reading(months: float | None) -> str:
    if months is None:
        return "Buying costs no more than renting from the start."
    if math.isinf(months):
        return "Renting costs less than buying for as long as it is rented."
    if months < 1:
        return "Buying costs less than renting after the first month."
    return (
        f"Renting costs less than buying for the first {int(months)} months; "
        "after that buying costs less."
    )


def _rent_vs_buy(costed: list[dict]) -> dict | None:
    buys = [c for c in costed if c["kind"] != "rent"]
    rents = [c for c in costed if c["kind"] == "rent"]
    if not buys or not rents:
        return None
    buy = min(buys, key=lambda c: c["upfront"])
    rent = min(rents, key=lambda c: (c["monthly"], c["upfront"]))
    months = rent_cheaper_for_months(buy["upfront"], rent["upfront"], rent["monthly"])
    return {
        "buy": buy["kind"],
        "rent_cheaper_for_months": (
            None if months is None or math.isinf(months) else int(months)
        ),
        "reading": _reading(months),
    }


def _item(item: Item, months: int) -> dict:
    costed = [_costs(item, o, months) for o in item.options if _priced(o)]
    # Two quotes can share a kind ("new"): the cheaper one stands for it. A kind the person
    # picked but has not priced stays open rather than quietly becoming another kind.
    wanted = [c for c in costed if item.chosen in (None, c["kind"])]
    chosen = min(wanted, key=lambda c: c["total_over_horizon"], default=None)
    return {
        "name": item.name,
        "quantity": item.quantity,
        "specification": item.specification,
        "essential": item.essential,
        "options": costed,
        "chosen": chosen,
        "chosen_by": None
        if chosen is None
        else "the person"
        if item.chosen == chosen["kind"]
        else "lowest total cost",
        "rent_vs_buy": _rent_vs_buy(costed),
        "price_range": (
            {
                "low": min(c["total_over_horizon"] for c in costed),
                "high": max(c["total_over_horizon"] for c in costed),
            }
            if costed
            else None
        ),
    }


def plan(items: list[Item], horizon_months: int = 12) -> dict:
    """Costs by item, the chosen option for each, totals and the items still needing a price."""
    rows = [_item(i, horizon_months) for i in items]
    priced = [r for r in rows if r["chosen"]]
    totals = {
        "one_time": 0,
        "monthly": 0,
        "essential_one_time": 0,
        "optional_one_time": 0,
        "goods": 0,
        "delivery": 0,
        "deposit": 0,
    }
    for r in priced:
        c = r["chosen"]
        totals["one_time"] += c["upfront"]
        totals["monthly"] += c["monthly"]
        for part in ("goods", "delivery", "deposit"):
            totals[part] += c[part]
        totals["essential_one_time" if r["essential"] else "optional_one_time"] += c[
            "upfront"
        ]
    return {
        "horizon_months": horizon_months,
        "items": rows,
        "totals": totals,
        "needs_a_quote": [r["name"] for r in rows if not r["chosen"]],
        "note": (
            "Prices are the ones entered (estimates or quotations); none is a verified "
            "market price, and availability and delivery times are not checked."
        ),
    }


def finance_lines(result: dict) -> tuple[list[CostLine], list[CostLine]]:
    """The chosen options as (one-time, monthly) cost lines for the finance engine."""
    one_time, monthly = [], []
    for row in result["items"]:
        c = row["chosen"]
        if not c:
            continue
        if c["upfront"]:
            one_time.append(
                CostLine(
                    name=row["name"],
                    amount=c["upfront"],
                    essential=row["essential"],
                    source=c["source"],
                    from_procurement=True,
                )
            )
        if c["monthly"]:
            monthly.append(
                CostLine(
                    name=f"{row['name']} (rent)",
                    amount=c["monthly"],
                    essential=row["essential"],
                    source=c["source"],
                    from_procurement=True,
                )
            )
    return one_time, monthly


def summarize(result: dict) -> str:
    t = result["totals"]
    text = (
        f"Chosen options cost {rupees_text(t['one_time'])} up front "
        f"({rupees_text(t['essential_one_time'])} essential, {rupees_text(t['optional_one_time'])} "
        f"optional)"
        + (
            f" and {rupees_text(t['monthly'])} a month to rent items"
            if t["monthly"]
            else ""
        )
        + "."
    )
    if result["needs_a_quote"]:
        text += " Needs a price: " + ", ".join(result["needs_a_quote"]) + "."
    return text


_FILLER = frozenset("a an and the for of new used rent buy cost costs with".split())


def _words(name: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[^\W\d_]+", name.casefold())} - _FILLER


def for_one_unit(specification: str) -> bool:
    """A part the product design listed: its quantity is what one product is made of."""
    return specification.endswith(", from the design") and " mm" in specification


def counted_twice(inputs: FinanceInputs, items: list[Item]) -> list[dict]:
    """Costs typed into Finance that look like an item Procurement already adds: every word of
    one name is in the other. A possible match for the person to judge; nothing is removed."""
    return [
        {"cost": line.name, "item": item.name}
        for line, rents in (
            *((x, False) for x in inputs.one_time_costs),
            *((x, True) for x in inputs.monthly_fixed_costs),
        )
        for item in items
        if (a := _words(line.name))
        and (b := _words(item.name))
        and (a <= b or b <= a)
        and any(_priced(o) and (o.kind == "rent" or not rents) for o in item.options)
    ]


def merged_inputs(inputs: FinanceInputs, result: dict) -> FinanceInputs:
    """The finance inputs with the chosen procurement options added as cost lines."""
    one_time, monthly = finance_lines(result)
    return inputs.model_copy(
        update={
            "one_time_costs": [*inputs.one_time_costs, *one_time],
            "monthly_fixed_costs": [*inputs.monthly_fixed_costs, *monthly],
        }
    )
