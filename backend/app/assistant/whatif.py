"""Reads "what if rent went up to 32000?" as one change to the saved finance plan.

Code finds the figures in the message ("half" and "doubled" too) and the model says what each
one belongs to. Code then works out the new value and recalculates the plan, so the answer
never rests on the model's arithmetic."""

import json
import re

from app.assistant import intent, money, orchestrator
from app.assistant.llm import ChatModel

TOOL = "what_if"
UPDATE = "update_finance"
# "Update my plan", "change the rent in my finance to 30000": an order to change what is saved.
_ORDER = re.compile(
    r"\b(?:update|change|correct|adjust|revise|edit|set|fix)\b[^.?!]{0,60}?"
    r"\b(?:plan|financ\w*|figures?|numbers)\b",
    re.I,
)
# In "24 lakh, not 20 lakh" and "from 20 to 24 lakh" the old value changes nothing.
_OLD = re.compile(
    r"\b(?:not|instead of|rather than|from|no longer)\s*(?:₹|rs\.?\s*)?$", re.I
)

_FIELDS = {
    "price of one sale": "price_per_unit",
    "number of sales": "units_per_month",
    "cost of making one sale": "variable_cost_per_unit",
    "money available": "opening_cash",
}
_NEW = {
    "a new monthly cost": "extra_monthly_cost",
    "a new one-time cost": "extra_one_time_cost",
}
_OTHER = "something else"
_COUNT = "how many of them"
_CHANGES = {
    "becomes": lambda now, x: x,
    "up_by": lambda now, x: now + x,
    "down_by": lambda now, x: now - x,
    "stops": lambda now, x: 0,
    "up_percent": lambda now, x: now * (1 + x / 100),
    "down_percent": lambda now, x: now * (1 - x / 100),
}
_AMOUNT_WAYS = ["becomes", "up_by", "down_by", "stops"]
_PERCENT_WAYS = ["up_percent", "down_percent"]
_PERCENT = re.compile(r"\s*(?:%|per ?cent\b)", re.I)
_PROMPT = (
    "The user imagines a change to their saved finance plan. For each listed figure, in "
    "order, copy the words around it, then say what it belongs to and how it changes.\n"
    "how: becomes (the new value), up_by or down_by (an amount more or less than now), stops "
    "(a cost no longer paid), up_percent, down_percent.\n"
    "A cost the plan does not have, such as a new worker or a machine, is a new cost: "
    f"monthly if it is paid every month. '{_COUNT}' is how many are hired or bought. "
    f"'{_OTHER}' is a figure that changes nothing in the plan.\n"
    "Examples, for a plan with Office and Salaries:\n"
    "- 'twice as many customers' -> number of sales, up_percent\n"
    "- 'half the cash' -> money available, down_percent\n"
    "- 'charge 20 less' -> price of one sale, down_by\n"
    "- 'the office went to 18000' -> Office, becomes\n"
    "- 'salaries fall by a quarter' -> Salaries, down_percent\n"
    "- 'take on 4 guards at 11000' -> 4: how many of them, becomes; 11000: a new monthly "
    "cost, becomes\n"
    "- 'buy a press for 90000' -> a new one-time cost, becomes\n"
    "- 'a competitor with 6 branches' -> something else, becomes"
)
NOT_READ = (
    "The effect of this imagined change on the finance plan was not worked out. Do not say "
    "what any amount would become; discuss it in words, or ask which figure changes and to "
    "what."
)


_FRACTIONS = re.compile(
    r"\b([23]|a|1)[ -](third|quarter)(?:s\b|(?= (?:of|off|more|less|fewer)\b|[^\w ]|$))",
    re.I,
)


def _plain(text: str) -> str:
    """Number words as digits, and "two thirds" or "by a third" as an exact percentage."""

    def percent(m: re.Match) -> str:
        parts = int(m[1]) if m[1].isdigit() else 1
        return f"{100 * parts / (3 if m[2].lower() == 'third' else 4):.10g}%"

    return _FRACTIONS.sub(percent, money.digits(text))


def applies(capabilities: list[str], text: str, plan_saved: bool) -> bool:
    return (
        plan_saved
        and "finance" in capabilities
        and intent.is_scenario(text)
        and bool(_figures(_plain(text)))
    )


def updates_plan(text: str) -> bool:
    return (
        bool(_ORDER.search(text))
        and not intent.is_scenario(text)
        and bool(_figures(_plain(text)))
    )


def _figures(text: str) -> list[tuple[str, float, list[str]]]:
    """Each figure as written, its value and the ways it could change something."""
    found = [
        (m.group(0).strip(), value, _PERCENT_WAYS)
        if _PERCENT.match(text, m.end())
        else (m.group(0).strip(), value, _AMOUNT_WAYS)
        for m, value, _ in orchestrator.read_figures(text)
        if not _OLD.search(text[: m.start()])
    ]
    for words, percent in orchestrator.SHARES.items():
        if m := re.search(rf"{words}\w*", text, re.I):
            # "Doubled" can only be more; "half as many" and "a third" may be either.
            ways = _PERCENT_WAYS[:1] if percent >= 100 else _PERCENT_WAYS
            found.append((m.group(0), percent, ways))
    return found


async def read(model: ChatModel, text: str, inputs: dict) -> dict:
    """The what-if tool's arguments, or {} when the change is not one the plan can show."""
    text = _plain(text)
    figures = _figures(text)
    if any(money.is_someone_elses(value, text) for _, value, _ in figures):
        return {}
    costs = {c["name"]: c["amount"] for c in inputs["monthly_fixed_costs"]}
    what = [*_FIELDS, *costs, *_NEW, _COUNT, _OTHER]
    raw = await model.complete_json(
        [
            {"role": "system", "content": _PROMPT},
            {
                "role": "user",
                "content": f"The plan has: {', '.join([*_FIELDS, *costs])}\n"
                f"Message: {text}\nFigures: {', '.join(f[0] for f in figures)}",
            },
        ],
        {
            "type": "object",
            "properties": {
                f"figure_{n}": {
                    "type": "object",
                    "properties": {
                        "words": {"type": "string"},
                        "what": {"enum": what},
                        "how": {"enum": ways},
                    },
                    "required": ["words", "what", "how"],
                }
                for n, (_, _, ways) in enumerate(figures)
            },
            "required": [f"figure_{n}" for n in range(len(figures))],
        },
    )
    try:
        labels = json.loads(raw)
        rows = [labels[f"figure_{n}"] for n in range(len(figures))]
        labelled = [
            (row["what"], row["how"], figure[1])
            for row, figure in zip(rows, figures, strict=True)
        ]
        return _arguments(labelled, inputs, costs)
    except (ValueError, KeyError, TypeError):
        return {}


def _arguments(labelled: list[tuple], inputs: dict, costs: dict) -> dict:
    out: dict = {}
    counts = [value for what, _, value in labelled if what == _COUNT]
    new = [what for what, _, _ in labelled if what in _NEW]
    if len(counts) > 1 or (counts and len(new) != 1):
        return {}
    for what, how, value in labelled:
        if what == _COUNT:
            continue
        if what in _NEW:
            if how not in ("becomes", "up_by"):
                return {}
            key = _NEW[what]
            out[key] = out.get(key, 0) + value * (counts or [1])[0]
        elif what in costs:
            if "monthly_cost_name" in out:
                return {}  # shortcut: one named cost at a time, until someone asks for two
            changed = round(_CHANGES[how](costs[what], value), 2)
            out |= {"monthly_cost_name": what, "monthly_cost_amount": changed}
        elif what in _FIELDS and _FIELDS[what] not in out:
            now = inputs.get(_FIELDS[what])
            if now is None and how != "becomes":
                return {}
            out[_FIELDS[what]] = round(_CHANGES[how](now, value), 2)
        else:
            return {}
    return out
