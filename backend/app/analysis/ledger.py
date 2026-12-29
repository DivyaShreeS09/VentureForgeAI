"""A money question as a ledger: every figure is one labelled entry, and code does the sums.

The caller (a model or a form) says only what each figure is: an income or a cost, how many of
them, and how often. Totals, what is left, break-even, runway and payback are worked out here.
Nothing is assumed silently: what is missing is listed, and what was left out is said.
"""

import math
from typing import Literal

from pydantic import BaseModel, Field

from app.analysis import financial_model
from app.analysis.financial_model import MAX_AMOUNT, rupees_text

Period = Literal["day", "week", "month", "two_months", "quarter", "half_year", "year"]
# How many of each longer period there are in a month.
_LONGER = {
    "month": 1,
    "two_months": 1 / 2,
    "quarter": 1 / 3,
    "half_year": 1 / 6,
    "year": 1 / 12,
}
Asked = Literal[
    "left_over",
    "revenue",
    "total_cost",
    "break_even",
    "units_for_target",
    "enough_money",
    "payback",
    "full_plan",
    "advice",
]
WEEKS_A_MONTH = 52 / 12
_EACH = {"two_months": "every two months", "half_year": "every six months"}


class Entry(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["income", "cost", "money_in_hand", "target_profit"]
    # For one sale, one person or one item; never a total the caller worked out.
    amount: float = Field(ge=0, le=MAX_AMOUNT)
    per: Period | Literal["sale", "once", "percent_of_income"]
    count: float | None = Field(default=None, ge=0, le=MAX_AMOUNT)
    # How often `count` sales happen, when `per` is "sale".
    count_per: Period | None = None
    # Pieces in each of `count` (60 cookies a batch), when the price is for one piece.
    pieces: float | None = Field(default=None, gt=0, le=MAX_AMOUNT)
    # Of `count`, how much is really sold: 60 for rooms that are 60% full.
    percent_sold: float | None = Field(default=None, gt=0, le=100)
    # Which product a sale or its cost belongs to, when there are several.
    item: str | None = Field(default=None, max_length=80)


class Unused(BaseModel):
    figure: float
    why: str = Field(max_length=120)


class Ledger(BaseModel):
    entries: list[Entry] = Field(min_length=1, max_length=40)
    open_days_per_month: float | None = Field(default=None, gt=0, le=31)
    open_days_per_week: float | None = Field(default=None, gt=0, le=7)
    # Set when the question is about a stretch of time ("over six months").
    months: float | None = Field(default=None, gt=0, le=120)
    asked: Asked = "left_over"
    not_used: list[Unused] = Field(default_factory=list, max_length=40)
    # Set when separate readings of the same message came to different totals.
    disputed: bool = False


class Unclear(ValueError):
    """The entries cannot be added up without guessing; the text says what to ask."""


def _a_month(ledger: Ledger, period: str) -> float | None:
    """How many of `period` there are in a month; None when opening days are not known."""
    if period == "day":
        if ledger.open_days_per_month:
            return ledger.open_days_per_month
        if ledger.open_days_per_week:
            return ledger.open_days_per_week * WEEKS_A_MONTH
        return None
    return {"week": WEEKS_A_MONTH, **_LONGER}[period]


def _counts_days(ledger: Ledger, entry: Entry) -> bool:
    return (
        entry.per == "day"
        and entry.count is not None
        and (entry.count_per == "month" or entry.count == ledger.open_days_per_month)
    )


def _is_priced(entry: Entry) -> bool:
    """An income with a price and buyers: per sale, or a fee paid by a number of people."""
    return entry.kind == "income" and (
        entry.per == "sale" or (entry.per in ("week", *_LONGER) and entry.count)
    )


def _sold(ledger: Ledger, entry: Entry) -> float | None:
    """Sales a month of a priced income (for a fee: how many people pay it)."""
    if entry.count is None:
        return None
    count = entry.count * (entry.pieces or 1) * (entry.percent_sold or 100) / 100
    if entry.per != "sale":
        return count
    factor = _a_month(ledger, entry.count_per or "month")
    return None if factor is None else count * factor


def _sale_of(cost: Entry, priced: list[Entry]) -> Entry:
    """The income a per-sale cost belongs to."""
    if len(priced) == 1:
        return priced[0]
    wanted = (cost.item or cost.name).lower()
    found = [
        p
        for p in priced
        if (name := (p.item or p.name).lower()) and (name in wanted or wanted in name)
    ]
    if len(found) != 1:
        raise Unclear(
            f"I can't tell which product {cost.name} ({rupees_text(cost.amount)} each) "
            "belongs to."
        )
    return found[0]


def _for_one(cost: Entry, priced: list[Entry]) -> bool:
    """Whether a cost's count is what one sale uses ("3 metres of lining"), not how many
    are sold: nobody has said how many are sold."""
    return (
        cost.count_per is None
        and len(priced) == 1
        and priced[0].per == "sale"
        and priced[0].count is None
    )


def _one_sale(ledger: Ledger, priced: list[Entry], share: float) -> dict | None:
    """What one sale leaves, when only its price and its own costs were given."""
    costs = [e for e in ledger.entries if e.kind == "cost"]
    each = [e for e in costs if e.per == "sale" and _for_one(e, priced)]
    if not each or any(e.per not in ("sale", "percent_of_income") for e in costs):
        return None
    price = priced[0].amount
    less = [(e.name, e.amount * (e.count or 1)) for e in each]
    if share:
        less.append(("fees", price * share))
    return {"price": price, "less": less, "left": price - sum(a for _, a in less)}


def _number(value: float) -> str:
    return f"{value:,.0f}" if value == int(value) else f"{value:,.1f}"


def _working(entry: Entry, times: float | None, unit: str = "") -> str:
    """How a line was reached: "22 x ₹1,800"."""
    each = rupees_text(entry.amount)
    return f"{_number(times)}{unit} × {each}" if times not in (None, 1) else each


def statement(ledger: Ledger) -> dict:
    """Every total the entries support. A total that depends on something missing is None and
    the missing item is listed. Raises `Unclear` instead of leaving an entry out."""
    priced = [e for e in ledger.entries if _is_priced(e)]
    if not priced:
        # "I would clear 58,000 a month": with nothing to sell more of, it is the income.
        ledger = ledger.model_copy(
            update={
                "entries": [
                    e.model_copy(update={"kind": "income"})
                    if e.kind == "target_profit"
                    else e
                    for e in ledger.entries
                ]
            }
        )
    lines: list[dict] = []
    missing: list[str] = []

    def line(entry: Entry, when: str, amount: float, working: str) -> None:
        lines.append(
            {
                "name": entry.name,
                "kind": entry.kind,
                "when": when,
                "amount": round(amount, 2),
                "working": working,
            }
        )

    def need(what: str) -> None:
        if what not in missing:
            missing.append(what)

    income = costs = share = 0.0
    income_known = costs_known = True
    for e in ledger.entries:
        times = e.count if e.count is not None else 1
        if e.percent_sold:
            times *= e.percent_sold / 100
        if e.per == "percent_of_income":
            if e.kind != "cost":
                raise Unclear(
                    f"I can't tell what {e.amount:.10g}% of income ({e.name}) is."
                )
            share += e.amount / 100
        elif e.kind == "money_in_hand" or e.per == "once":
            line(e, "once", e.amount * times, _working(e, e.count))
        elif e.kind == "target_profit":
            factor = _a_month(ledger, e.per if e.per != "sale" else "month")
            if factor is None:
                need("days open a month")
            else:
                line(e, "month", e.amount * factor, _working(e, None))
        elif e.per == "sale":
            source = e if e.kind == "income" or e.count else None
            if e.kind == "cost" and _for_one(e, priced):
                source = None
            if source is None:
                if not priced:
                    need("the selling price and sales a month")
                    costs_known = False
                    continue
                source = _sale_of(e, priced)
            sold = _sold(ledger, source)
            if sold is None:
                need("sales a month" if source.count is None else "days open a month")
                income_known = income_known and e.kind != "income"
                costs_known = costs_known and e.kind != "cost"
                continue
            total = e.amount * sold
            line(e, "month", total, _working(e, sold))
            if e.kind == "income":
                income += total
            else:
                costs += total
        else:
            factor = _a_month(ledger, e.per)
            if _counts_days(ledger, e):
                factor = 1  # "500 a day for 25 days": the count is already the month
            if factor is None:
                need("days open a month")
                income_known = income_known and e.kind != "income"
                costs_known = costs_known and e.kind != "cost"
                continue
            total = e.amount * times * factor
            working = _working(e, times)
            if e.per != "month":
                working += f" {_EACH.get(e.per, f'a {e.per}')}"
            line(e, "month", total, working)
            if e.kind == "income":
                income += total
            else:
                costs += total
    if share:
        for e in ledger.entries:
            if e.per == "percent_of_income":
                line(e, "month", income * e.amount / 100, f"{e.amount:.10g}% of income")
        costs += income * share
        costs_known = costs_known and income_known

    def once(kind: str) -> float:
        return sum(
            x["amount"] for x in lines if x["when"] == "once" and x["kind"] == kind
        )

    has_income = any(e.kind == "income" and e.per != "once" for e in ledger.entries)
    has_costs = any(e.kind == "cost" and e.per != "once" for e in ledger.entries)
    in_hand, setup = once("money_in_hand") + once("income"), once("cost")
    result = {
        "asked": ledger.asked,
        "lines": lines,
        "missing": missing,
        "monthly_income": round(income, 2) if has_income and income_known else None,
        "monthly_costs": round(costs, 2) if has_costs and costs_known else None,
        "money_in_hand": round(in_hand, 2) if in_hand else None,
        "one_time_costs": round(setup, 2) if setup else None,
        "left_in_hand": round(in_hand - setup, 2) if in_hand and setup else None,
        "not_used": [u.model_dump() for u in ledger.not_used],
    }
    left = None
    if has_income and income_known and costs_known:
        left = round(income - costs, 2)
    result["left_a_month"] = left
    result["one_sale"] = _one_sale(ledger, priced, share)
    result["break_even"] = _break_even(ledger, priced, share, 0)
    target = next((e for e in ledger.entries if e.kind == "target_profit"), None)
    if target:
        wanted = next(x["amount"] for x in lines if x["kind"] == "target_profit")
        result["target_profit"] = wanted
        result["for_target"] = _break_even(ledger, priced, share, wanted)
    if left and left > 0 and setup:
        result["payback_months"] = math.ceil(setup / left)
    cash = in_hand - setup
    drain = -left if left is not None else (costs if has_costs and costs_known else 0)
    if in_hand and cash >= 0 and drain > 0:
        result["months_covered"] = math.floor(cash / drain + 1e-9)
    if ledger.months:
        flow = left if left is not None else (-costs if costs_known else None)
        if flow is not None and (has_income or has_costs):
            result["over_months"] = {
                "months": ledger.months,
                "income": round(income * ledger.months, 2),
                "costs": round(costs * ledger.months, 2),
                "left": round(cash + flow * ledger.months, 2),
            }
    if ledger.asked == "full_plan":
        result["plan"] = financial_model.plan(
            _plan_inputs(ledger, result, priced, share)
        )
    return result


def _break_even(
    ledger: Ledger, priced: list[Entry], share: float, profit: float
) -> dict | None:
    """Sales a month that cover the fixed costs and leave `profit`; only for one price."""
    if len(priced) != 1:
        return None
    price, fixed, each = priced[0], profit, 0.0
    per_month = 1 if price.per == "sale" else _a_month(ledger, price.per)
    has_fixed = profit > 0
    for e in ledger.entries:
        if e.kind != "cost" or e.per in ("once", "percent_of_income"):
            continue
        if e.per == "sale":
            each += e.amount * (e.count or 1 if _for_one(e, priced) else 1)
            continue
        factor = 1 if _counts_days(ledger, e) else _a_month(ledger, e.per)
        if factor is None:
            return None
        fixed += e.amount * (e.count if e.count is not None else 1) * factor
        has_fixed = True
    if not has_fixed or not price.amount:
        return None
    return financial_model.break_even(
        fixed, price.amount * per_month, each, min(share, 1)
    )


def _monthly_price(ledger: Ledger, priced: Entry) -> float:
    """What one sale brings in; a fee paid every week or quarter is brought to a month."""
    if priced.per == "sale":
        return priced.amount
    return round(priced.amount * (_a_month(ledger, priced.per) or 1), 2)


def _plan_inputs(
    ledger: Ledger, result: dict, priced: list[Entry], share: float
) -> financial_model.FinanceInputs:
    def cost_lines(when: str) -> list[dict]:
        per_sale = {
            e.name for e in ledger.entries if e.per in ("sale", "percent_of_income")
        }
        return [
            {"name": x["name"], "amount": x["amount"]}
            for x in result["lines"]
            if x["kind"] == "cost" and x["when"] == when and x["name"] not in per_sale
        ]

    one = priced[0] if len(priced) == 1 else None
    return financial_model.FinanceInputs(
        one_time_costs=cost_lines("once"),
        monthly_fixed_costs=cost_lines("month"),
        price_per_unit=_monthly_price(ledger, one) if one and one.amount else None,
        units_per_month=_sold(ledger, one) if one else None,
        variable_cost_per_unit=sum(
            e.amount for e in ledger.entries if e.kind == "cost" and e.per == "sale"
        ),
        other_variable_share=min(share, 0.9),
        opening_cash=result["money_in_hand"] or 0,
        opening_cash_confirmed=result["money_in_hand"] is not None,
    )


# --- in words -----------------------------------------------------------------------------


def _money(amount: float) -> str:
    """An amount in words; paise only matter for the price of one thing."""
    return rupees_text(round(amount) if abs(amount) >= 1000 else amount)


def left_text(left: float) -> str:
    word = "keep" if left >= 0 else "lose"
    return f"you {word} {_money(abs(left))} a month"


def _sentences(r: dict) -> dict[str, tuple[str, float | None]]:
    """What can be said for each kind of question, with the figure it rests on."""
    say: dict[str, tuple[str, float | None]] = {}
    left, be, over = r["left_a_month"], r["break_even"], r.get("over_months")
    monthly = left is not None and r["monthly_costs"] is not None
    if over and left is None and r["monthly_costs"]:
        total = over["costs"] + (r["one_time_costs"] or 0)
        text = (
            f"Over {_number(over['months'])} months the costs come to {_money(total)}."
        )
        say["total_cost"] = (text, total)
        if r["money_in_hand"]:
            word = "left" if over["left"] >= 0 else "short"
            text = f"After {_number(over['months'])} months you are "
            text = (
                f"After {_number(over['months'])} months you have "
                f"{_money(over['left'])} left."
                if word == "left"
                else f"{text}{_money(-over['left'])} short."
            )
            say["left_over"] = (text, abs(over["left"]))
    elif over and monthly:
        say["left_over"] = (
            f"Over {_number(over['months'])} months that leaves {_money(over['left'])}"
            f" ({left_text(left)}).",
            abs(over["left"]),
        )
    elif monthly:
        say["left_over"] = (f"{left_text(left).capitalize()}.", abs(left))
    elif r["left_in_hand"] is not None:
        rest = r["left_in_hand"]
        say["left_over"] = (
            f"You have {_money(rest)} left."
            if rest >= 0
            else f"You are {_money(-rest)} short.",
            abs(rest),
        )
    if (one := r.get("one_sale")) and "left_over" not in say:
        listed = ", ".join(f"{name} {_money(amount)}" for name, amount in one["less"])
        say["left_over"] = (
            f"You {'keep' if one['left'] >= 0 else 'lose'} {_money(abs(one['left']))} on "
            f"each sale: {_money(one['price'])} less {listed}. Rent, wages and other "
            "monthly costs still come out of that.",
            abs(one["left"]),
        )
    if r["monthly_income"] is not None:
        income = over["income"] if over else r["monthly_income"]
        when = f"over {_number(over['months'])} months" if over else "a month"
        say["revenue"] = (
            f"That brings in {_money(income)} {when}. If sales run a fifth lower or higher, "
            f"it is {_money(income * 0.8)} to {_money(income * 1.2)}.",
            income,
        )
    if "total_cost" not in say:
        parts = []
        if r["monthly_costs"] is not None:
            parts.append((f"{_money(r['monthly_costs'])} a month", r["monthly_costs"]))
        if r["one_time_costs"]:
            parts.append(
                (f"{_money(r['one_time_costs'])} to set up", r["one_time_costs"])
            )
        if parts:
            say["total_cost"] = (
                f"Your costs come to {' and '.join(p[0] for p in parts)}.",
                parts[0][1],
            )
    for key, found, what in (
        ("break_even", be, "to break even"),
        ("units_for_target", r.get("for_target"), "to reach that profit"),
    ):
        if found and found["available"]:
            say[key] = (
                f"You need {found['units_per_month']:,} "
                f"sale{'' if found['units_per_month'] == 1 else 's'} a month {what}: each one "
                f"adds {_money(found['contribution_per_unit'])} after its own cost.",
                found["units_per_month"],
            )
        elif found:
            say[key] = (f"There is no break-even: {found['reason']}", None)
    if r["money_in_hand"]:
        short = r["left_in_hand"] is not None and r["left_in_hand"] < 0
        months = r.get("months_covered")
        if short:
            gap = -r["left_in_hand"]
            say["enough_money"] = (
                f"No: you are {_money(gap)} short of the set-up costs.",
                gap,
            )
        elif months is not None:
            say["enough_money"] = (
                f"Your {_money(r['money_in_hand'])} covers "
                + ("the set-up costs and then " if r["one_time_costs"] else "")
                + f"about {months} month{'' if months == 1 else 's'}"
                + (
                    " of these costs with no sales at all."
                    if left is None and r["missing"]
                    else " at this rate."
                ),
                months,
            )
        elif r["left_in_hand"] is not None:
            say["enough_money"] = (
                "Yes for the costs you listed: "
                f"{_money(r['left_in_hand'])} would be left.",
                r["left_in_hand"],
            )
    if months := r.get("payback_months"):
        say["payback"] = (
            f"The {_money(r['one_time_costs'])} is earned back in about {months} "
            f"month{'' if months == 1 else 's'}, if you keep {_money(left)} every month.",
            months,
        )
    return say


_ALSO = {
    "revenue": ("left_over",),
    "break_even": ("left_over",),
    "units_for_target": ("break_even",),
    "enough_money": ("left_over",),
    "payback": ("left_over",),
    "full_plan": ("left_over", "break_even", "enough_money"),
    "advice": ("left_over", "break_even", "enough_money", "payback"),
    "left_over": ("enough_money",),
}
# What a question rests on, asked for when it was not given.
_NEEDED = {
    "break_even": ["the price of one sale", "what one costs you", "your monthly costs"],
    "units_for_target": ["the price of one sale", "the profit you want"],
    "payback": ["what you keep each month", "the one-time cost"],
    "enough_money": ["your set-up costs and monthly costs"],
}
_ANY = (
    "left_over",
    "break_even",
    "enough_money",
    "revenue",
    "total_cost",
    "payback",
)


def _flat_or_each(flat: float, each: float, own_cost: float) -> str:
    """A fixed monthly sum against a rate for each job, for the person being paid. What a job
    costs them is the same either way, so only the two payments decide where they meet."""
    even = math.floor(flat / each + 1e-9)
    cost = (
        f"Each job also costs you {_money(own_cost)} either way: above "
        f"{math.floor(flat / own_cost + 1e-9)} jobs the fixed sum no longer covers them."
        if own_cost
        else "Your own cost for each job is not in this: the fixed sum loses money once "
        "the jobs cost you more than it pays."
    )
    return (
        f"It depends on how many jobs there will be. Up to {even:,} a month, "
        f"{_money(flat)} fixed pays you at least as much; from {even + 1:,}, "
        f"{_money(each)} a job pays you more.\n\n"
        f"- {_money(flat)} ÷ {_money(each)} = {flat / each:.1f} jobs a month\n\n{cost}\n\n"
        "Ask how many jobs there were in each of the last three months. If you take the "
        "fixed sum, agree a limit, with a rate for each job above it."
    )


def _compared(options: list, lines: list, notes: list) -> tuple[str, float]:
    """Ways to earn beside each other, the higher first."""
    ranked = sorted(options, key=lambda o: o["monthly_income"], reverse=True)
    best, other = ranked[:2]
    ahead = best["monthly_income"] - other["monthly_income"]
    working = {x["name"]: x["working"] for x in lines if x["kind"] == "income"}
    each = "\n".join(
        f"- {o['name'][:1].upper()}{o['name'][1:]}: {_money(o['monthly_income'])} a month"
        f" ({working[o['name']]})"
        + (
            f", which leaves {_money(o['left_a_month'])} after the costs you gave"
            if o["left_a_month"] is not None
            else ""
        )
        for o in ranked
    )
    lead = (
        f"On these figures “{best['name']}” brings in {_money(ahead)} more a month."
        if ahead
        else "On these figures both bring in the same."
    )
    caution = (
        "This holds only if everyone counted pays. Ask a few of each to pay before you "
        "choose: how many agree, and how much work collecting is, can reverse it."
    )
    return "\n\n".join([lead, each, caution, *notes]), best["monthly_income"]


def render(r: dict) -> tuple[str, float | None]:
    """The result in words, the answer to what was asked first, and the figure it rests on."""
    if offer := r.get("flat_or_each"):
        return _flat_or_each(**offer), offer["flat"]
    if options := r.get("options"):
        return _compared(options, r["lines"], r["notes"])
    say = _sentences(r)
    asked = r["asked"]
    if asked == "enough_money" and not r["money_in_hand"]:
        asked = "total_cost"  # "how much do I need": nothing to compare it with
    if asked == "units_for_target" and not r.get("for_target"):
        asked = "break_even"
    order = [asked, *_ALSO.get(asked, ())]
    chosen = [k for k in order if k in say]
    if not chosen:
        chosen = [k for k in _ANY if k in say][:1]
    if len({say[k][1] for k in chosen[:2]}) == 1:
        del chosen[1:2]  # the same figure said twice
    texts = list(dict.fromkeys(say[k][0] for k in chosen))
    headline = say[chosen[0]][1] if chosen else None
    out = [" ".join(texts)] if texts else []
    needs = [] if asked in say else r["missing"] or _NEEDED.get(asked, [])
    if needs:
        out.insert(0, "I can't work that out fully yet.")
    if r["monthly_costs"] is None and asked == "left_over" and r["monthly_income"]:
        out.append("No monthly costs were given, so this is income, not profit.")
    if r["lines"]:
        out.append(
            "\n".join(
                f"- {x['name'][:1].upper()}{x['name'][1:]}: {_money(x['amount'])}"
                + (" a month" if x["when"] == "month" else "")
                + (" in hand" if x["kind"] == "money_in_hand" else "")
                + (f" ({x['working']})" if x["working"] != _money(x["amount"]) else "")
                for x in r["lines"]
            )
        )
    if plan := r.get("plan"):
        out.append(financial_model.summarize(plan))
    elif needs:
        out.append(f"To go further I need: {', '.join(needs)}.")
    elif r["missing"]:  # the question is answered; these would only add to it
        out.append(
            f"I can also work out more if you tell me: {', '.join(r['missing'])}."
        )
    out += r.get("notes") or []
    return "\n\n".join(out), headline
