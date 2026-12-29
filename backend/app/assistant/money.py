"""Reads the figures in a money question into a ledger and checks that none was lost.

The model only labels figures. Before anything is added up, every figure in the message must
have a place, no amount may be used twice, and none may come from nowhere. When that fails
repeatedly the person is asked, because a total with a cost missing is worse than no total.
"""

import json
import logging
import re
from collections import Counter
from dataclasses import dataclass, field

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.analysis import ledger
from app.analysis.financial_model import rupees_text
from app.assistant import intent, memory, orchestrator, policy
from app.assistant.llm import ChatModel
from app.models.assistant import MODEL_PROVENANCES
from app.services import planning

logger = logging.getLogger(__name__)

TOOL = "money_statement"

_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_WORDS = {w: n for n, w in enumerate(_ONES)} | {
    w: n * 10 for n, w in enumerate(_TENS, start=2)
}
_WORD_NUMBER = re.compile(
    rf"\b(?:({'|'.join(_TENS)})[- ]({'|'.join(_ONES[1:10])})|({'|'.join(_WORDS)}))"
    r"(?:( hundred)(?: and)?)?\b",
    re.I,
)
# "2.5L" is lakh in India; "2.5 L" and "2 l" may be litres and stay as they are.
_LAKH = re.compile(r"(?<=\d)L\b")
_GROUPED = re.compile(r"(?<=\d),(?=\d{2,3}\b)|(?<=\d),(?=\d{2},)")
# "Half full" changes a total as surely as a figure does.
_HALF = re.compile(r"\bhalf(?=[- ](?:full|empty|booked|occupied|of|the)\b)", re.I)
_AND_A_HALF = re.compile(r"\b(\d+) and a half\b", re.I)
_A_YEAR = re.compile(
    r"\b(?:for|over|after|in) (?:a|1|the first) (?:full )?year\b", re.I
)
_ALWAYS_MONTHLY = re.compile(r"\b(?:rent|salar(?:y|ies)|wages?|emi|bills?)\b", re.I)
_CARRIES_ON = re.compile(
    r"\s*(?:(?:and|but|so|ok(?:ay)?|then)\b|what (?:if|about)\b|if\b)", re.I
)
_HOW_MANY_COVER = re.compile(
    r"\bhow many\b[^.?!]{0,60}\b(?:break[- ]?even|cover|pay for)\b", re.I
)
# "Compare charging parents 60 with charging the school 6000": ways to earn, not two incomes.
_COMPARES = re.compile(
    r"\bcompar\w+\b|\bversus\b|\bvs\b|\binstead of\b|\bbetter\b", re.I
)
_EACH = re.compile(r"\b(?:each|every|per|an?|one|apiece|to make)\b", re.I)
_PAID_AHEAD = re.compile(r"\b(?:advance|deposit|first|upfront|months?)\b", re.I)
# "Rent went up from 18000 to 21000": the first figure no longer holds.
_REPLACED = re.compile(
    r"\b(?:up|down|ris\w+|rose|rais\w+|increas\w+|drop\w+|fell|fall\w*|cut|reduc\w+|"
    r"chang\w+|went|gone|goes|moved)\b[^.;?!]*?\bfrom\b(?P<old>[^.;?!]*?)\bto\b",
    re.I,
)
# "It is 49, not 99" rejects the second figure; "not 99 but 49" rejects the first.
_REJECTED = re.compile(
    r"\bnot\s+(?P<old>(?:rs\.?\s*|₹\s*|inr\s*)?\d[\d,.]*(?:\s*(?:lakhs?|crores?|k)\b)?)",
    re.I,
)
_EVERY = {
    "day": re.compile(r"\b(?:daily|(?:a|per|each|every) day)\b", re.I),
    "week": re.compile(r"\b(?:weekly|(?:a|per|each|every) week)\b", re.I),
    "month": re.compile(r"\b(?:monthly|(?:a|per|each|every) month)\b", re.I),
    "two_months": re.compile(r"\b(?:every_two_months|bi-?monthly)\b", re.I),
    "quarter": re.compile(
        r"\b(?:quarterly|(?:per|each|every) quarter|(?<=\d )a quarter(?! of))\b", re.I
    ),
    "half_year": re.compile(r"\bevery_half_year\b"),
    "year": re.compile(
        r"\b(?:yearly|annual(?:ly)?|(?<!for )(?<!over )(?<!in )(?<!after )"
        r"(?:a|per|each|every) year)\b",
        re.I,
    ),
}
_AHEAD = re.compile(r"\b(?:deposit|advance)\b", re.I)
_FROM_CUSTOMER = re.compile(
    r"\b(?:customers?|clients?|buyers?|orders?|bookings?|received|"
    r"(?:advance|deposit) from)\b",
    re.I,
)
_PACK_OF = re.compile(
    r"\b(?:batch|tray|box|pack|packet|carton|crate|case|bag|set)(?:es|s)? of (\d+)\b",
    re.I,
)
_DAYS_OPEN = re.compile(
    r"\b(\d{1,2}) (?:working )?days (?:a|per|each|every|in a|in the) (month|week)\b",
    re.I,
)
# A figure followed by one of these is a size, a time or a year, not money or a quantity.
_NOT_MONEY = re.compile(
    r"\s*(?:-|–)?\s*(?:sq\.?|square|km|kms|kilomet|met(?:er|re)|cm|mm|ft|feet|foot|inch|am\b|"
    r"pm\b|min|minutes?|hours? (?:drive|away)|years? old|st\b|nd\b|rd\b|th\b)",
    re.I,
)
_YEAR = re.compile(r"\b(?:in|by|since|from|until|of) (?:19|20)\d\d\b", re.I)
_PERIOD = re.compile(
    r"\b(?:every_|quarter|half-?year|bi-?month|month|week|day|year|annual|daily|weekly|yearly|pm|p\.m|p\.a|mahine|maasam|"
    r"masam)",
    re.I,
)
_A_COST = re.compile(
    r"rent|salar|wage|cost|expens|emi\b|loan|electric|utilit|fee|subscription|"
    r"maintenance|insurance|staff|marketing",
    re.I,
)


# "Every 3 months" is a period; read as one, its 3 is not taken for an amount or a count.
_EVERY_FEW_MONTHS = re.compile(
    r"\b(?:every|each|per|once in) (2|3|6|12) months\b|\bevery (?:other|alternate) month\b",
    re.I,
)
_HALF_YEARLY = re.compile(
    r"\b(?:half[ -]?yearly|(?:every|each|per) half[ -]?year)\b", re.I
)
_FEW = {
    "2": "every_two_months",
    "3": "every quarter",
    "6": "every_half_year",
    "12": "every year",
}


def digits(text: str) -> str:
    """The text with numbers in words and "2L" written as figures."""

    def figure(m: re.Match) -> str:
        n = _WORDS[(m[1] or m[3]).lower()] + (_WORDS[m[2].lower()] if m[2] else 0)
        return str(n * 100 if m[4] else n)

    text = _WORD_NUMBER.sub(figure, _GROUPED.sub("", _HALF.sub("50%", text)))
    text = _HALF_YEARLY.sub("every_half_year", text)
    text = _EVERY_FEW_MONTHS.sub(lambda m: _FEW[m[1] or "2"], text)
    return _LAKH.sub(" lakh", _AND_A_HALF.sub(r"\1.5", text))


def figures(text: str) -> list[float]:
    """The figures that must each have a place: money and quantities of ten or more."""
    text = _YEAR.sub(" ", text)
    found = []
    for m, value, money in orchestrator.read_figures(text):
        if money or (value >= 10 and not _NOT_MONEY.match(text, m.end())):
            found.append(value)
    return found


@dataclass
class Sources:
    """Where the figures of one answer may come from."""

    text: str
    earlier: list[str] = field(default_factory=list)
    # Costs already on record: (name, amount, where it is recorded).
    recorded: list[tuple[str, float, str]] = field(default_factory=list)
    known: list[str] = field(default_factory=list)

    @property
    def everything(self) -> str:
        return digits(
            "\n".join(
                [
                    self.text,
                    *self.earlier,
                    *self.known,
                    *(f"{name} {amount:.2f}" for name, amount, _ in self.recorded),
                ]
            )
        )


def sources(db: Session, startup_id, text: str, said: list[str]) -> Sources:
    view = planning.finance_view(db, startup_id)
    recorded, known = [], []
    if view.saved:
        inputs = view.document["inputs"]
        for cost in inputs["monthly_fixed_costs"]:
            recorded.append((cost["name"], cost["amount"], "saved finance plan"))
        for key in ("price_per_unit", "variable_cost_per_unit", "units_per_month"):
            if inputs.get(key):
                known.append(f"{key.replace('_', ' ')}: {inputs[key]:.10g}")
    for fact in memory.current_facts(db, startup_id):
        if fact.provenance in (*MODEL_PROVENANCES, "calculated"):
            continue
        if fact.quote and fact.quote.casefold() in text.casefold():
            continue  # saved from this very message: counting it again would double it
        value = digits(fact.value)
        amounts = figures(value)
        if _A_COST.search(fact.key) and len(amounts) == 1 and "%" not in value:
            recorded.append(
                (fact.key.replace("_", " "), amounts[0], "what you told me")
            )
        elif amounts:
            known.append(f"{fact.key.replace('_', ' ')}: {fact.value[:120]}")
    return Sources(
        digits(text),
        [digits(t) for t in said if t != text],
        list({r[1]: r for r in reversed(recorded)}.values()),
        known,
    )


def _amounts(book: ledger.Ledger) -> list[float]:
    return [e.amount for e in book.entries]


def _placed(book: ledger.Ledger) -> list[float]:
    others = [book.open_days_per_month, book.open_days_per_week, book.months]
    return [
        *_amounts(book),
        *(e.count for e in book.entries if e.count is not None),
        *(e.percent_sold for e in book.entries if e.percent_sold is not None),
        *(e.pieces for e in book.entries if e.pieces is not None),
        *(n for n in others if n is not None),
        *(u.figure for u in book.not_used),
    ]


def _key(value: float) -> float:
    return round(value, 2)


def _given(src: Sources) -> Counter:
    """How often each figure was given. A fact or saved cost repeats what was once said, so
    it does not count again on top of the messages."""

    def count(*texts: str) -> Counter:
        found = orchestrator.read_figures(digits("\n".join(texts)))
        return Counter(_key(value) for _, value, _ in found)

    recorded = (f"{name} {amount:.2f}" for name, amount, _ in src.recorded)
    return count(src.text, *src.earlier) | count(*src.known, *recorded)


def _without_guesses(book: ledger.Ledger, src: Sources) -> ledger.Ledger:
    """Periods and opening days nobody mentioned are dropped, not used; what then cannot be
    worked out is asked for. "Three months of rent" is a single payment."""
    said = _given(src)
    drop = {
        name: None
        for name in ("open_days_per_month", "open_days_per_week", "months")
        if (value := getattr(book, name)) is not None
        and _key(value) not in said
        and not (name == "months" and value == 12 and _A_YEAR.search(src.text))
    }
    entries = [
        e.model_copy(update={"per": "once"})
        if e.kind == "cost"
        and e.per == "month"
        and e.count
        and re.search(rf"\b{e.count:.10g} months?\b", src.text, re.I)
        else e.model_copy(update={"kind": "cost"})
        if e.kind == "money_in_hand"
        and _is_paid_out(f"{e.name} {_clause_of(src.text, e.amount)}")
        else e.model_copy(update={"per": stated})
        if (stated := _stated_period(e, src.text))
        else e
        for e in book.entries
        if not _is_subtotal(e, book, said)
    ]
    # "Membership is 400 a month. How many members to break even?" gives the price of one.
    income = [e for e in entries if e.kind == "income"]
    if (
        len(income) == 1
        and income[0].count is None
        and income[0].per == "month"
        and _HOW_MANY_COVER.search(_question_of(src))
    ):
        fee = income[0].model_copy(update={"per": "sale"})
        entries = [fee if e is income[0] else e for e in entries]
        drop["asked"] = "break_even"
    entries = [
        e.model_copy(update={"per": "sale", "count": None})
        if _is_cost_of_each(e, entries, src)
        else e
        for e in entries
    ]
    # Known, but no part of this business's sums.
    outside = [(e, why) for e in entries if (why := _why_outside(e, entries, src.text))]
    if outside and len(outside) < len(entries):
        drop["not_used"] = [
            *book.not_used,
            *(ledger.Unused(figure=e.amount, why=why) for e, why in outside),
        ]
        entries = [e for e in entries if all(e is not o for o, _ in outside)]
    return book.model_copy(update={**drop, "entries": entries})


def _is_cost_of_each(entry: ledger.Entry, entries: list, src: Sources) -> bool:
    """ "I charge 600 a visit and travel costs me 120; my monthly costs are 24,000": beside a
    stated monthly cost, a small cost with no period of its own is paid for each sale."""
    prices = [e.amount for e in entries if e.kind == "income" and e.per == "sale"]
    return (
        entry.kind == "cost"
        and entry.per in ("month", "once")
        and bool(_HOW_MANY_COVER.search(_question_of(src)))
        and len(prices) == 1
        and entry.amount < prices[0]
        and not _period_given(src.text, entry.amount)
        and any(
            e.kind == "cost" and e.per == "month" and _period_given(src.text, e.amount)
            for e in entries
            if e is not entry
        )
    )


def _stated_period(entry: ledger.Entry, text: str) -> str | None:
    """The interval the words beside an amount give, when the reader wrote another one."""
    if entry.kind not in ("income", "cost") or entry.per not in (*_EVERY, "once"):
        return None
    if entry.per == "once" and (entry.count or entry.kind == "income"):
        return None
    clause = _clause_of(text, entry.amount)
    said = [per for per, words in _EVERY.items() if words.search(clause)]
    return said[0] if len(said) == 1 and said[0] != entry.per else None


_WHICH = re.compile(
    r"\b(?:the|our|my|new|old|current|present|proposed|revised|higher|lower|monthly|asked)\b",
    re.I,
)


def _bare(name: str) -> str:
    return " ".join(_WHICH.sub(" ", name.lower()).split())


def _why_outside(
    entry: ledger.Entry, entries: list[ledger.Entry], text: str
) -> str | None:
    if is_someone_elses(entry.amount, text):
        return "someone else's"
    if any(
        _key(entry.amount) in _values(m["old"])
        and _key(entry.amount) not in _values(text.replace(m[0], ""))
        for m in (*_REPLACED.finditer(text), *_REJECTED.finditer(text))
    ):
        return "the old amount"
    # "Suppose the landlord asked for 21000": the rent given earlier no longer holds.
    if _key(entry.amount) not in _values(text) and any(
        e.kind == entry.kind
        and e.per == entry.per
        and _bare(e.name) == _bare(entry.name)
        and _key(e.amount) in _values(text)
        for e in entries
        if e is not entry
    ):
        return "the old amount"
    # What a customer pays ahead is part of the price, not money on top of it.
    paid_ahead = f"{entry.name} {_clause_of(text, entry.amount)}"
    if (
        _AHEAD.search(paid_ahead)
        and _FROM_CUSTOMER.search(paid_ahead)
        and any(e.kind == "income" and e.amount > entry.amount for e in entries)
    ):
        return "part of the price"
    return None


def _values(text: str) -> set[float]:
    return {_key(v) for _, v, _ in orchestrator.read_figures(text)}


def is_someone_elses(amount: float, text: str) -> bool:
    return any(
        policy.is_someone_elses(clause) and _key(amount) in _values(clause.text)
        for clause in intent.clauses(text)
    )


def _is_subtotal(entry: ledger.Entry, book: ledger.Ledger, said: Counter) -> bool:
    """A sum the reader worked out itself and added beside the entry it came from."""
    return _key(entry.amount) not in said and any(
        e is not entry and e.kind == entry.kind and e.count
        and _key(e.amount * e.count) == _key(entry.amount)
        for e in book.entries
    )  # fmt: skip


def _is_paid_out(name: str) -> bool:
    """A deposit or advance is money the business hands over, unless a customer paid it."""
    return bool(_AHEAD.search(name)) and not _FROM_CUSTOMER.search(name)


def _lost(book: ledger.Ledger, src: Sources) -> list[float]:
    placed = set(map(_key, _placed(book)))
    return [f for f in dict.fromkeys(figures(src.text)) if _key(f) not in placed]


def _question_of(src: Sources) -> str:
    """The message, with the one before it when it carries on from there ("And if rent goes
    up to 24000?")."""
    if src.earlier and _CARRIES_ON.match(src.text):
        return f"{src.earlier[-1]}\n{src.text}"
    return src.text


def _doubts(book: ledger.Ledger, src: Sources) -> list[str]:
    """What is worth reading a second time, though it may be right as it is."""
    out = []
    if (whole := _question_of(src)) != src.text:
        used = {_key(f) for f in _placed(book)}
        if left := [f for f in figures(whole) if _key(f) not in used]:
            out.append(
                f"The message before also gave {_listed(left)}. Each still counts unless "
                "this message replaces it: add an entry for every one that does."
            )
    if book.not_used:
        try:
            missing = ledger.statement(book)["missing"]
        except ledger.Unclear:
            missing = []
        if missing:
            unused = ", ".join(f"{u.figure:.10g}" for u in book.not_used)
            out.append(
                f"{unused} is in not_used, but this is still missing: {', '.join(missing)}. "
                "Is it that? How many are sold is the count of the sale's income entry."
            )
    given, used = (
        Counter(map(_key, figures(src.text))),
        Counter(map(_key, _placed(book))),
    )
    if twice := [f for f, n in given.items() if f >= 100 and used[f] < n]:
        out.append(
            f"{', '.join(f'{f:.10g}' for f in twice)} appears more than once in the message: "
            "is each mention a separate amount?"
        )
    unsold = [
        e
        for e in book.entries
        if e.kind == "income" and e.per == "sale" and not e.count
    ]
    for e in book.entries if unsold else []:
        if e.kind == "income" and e.per in ("day", "week", "month") and not e.count:
            out.append(
                f"'{unsold[0].name}' has a price but no count: if {e.amount:.10g} is how many "
                "are sold, it is the count of that entry and not an amount."
            )
    prices = [
        e.amount
        for e in book.entries
        if e.kind == "income" and (e.per == "sale" or e.count)
    ]
    unit_cost_known = any(e.kind == "cost" and e.per == "sale" for e in book.entries)
    for e in book.entries if prices and not unit_cost_known else []:
        if e.kind == "cost" and e.per == "month" and e.amount < min(prices):
            if _EVERY["month"].search(_clause_of(src.text, e.amount)):
                continue
            out.append(
                f"{e.amount:.10g} for '{e.name}' is less than one sale: is it the cost of "
                "making each one (per sale) rather than a cost a month?"
            )
    for e in book.entries:
        if e.kind == "income" and _A_COST.search(e.name) and "income" not in e.name:
            out.append(f"Is '{e.name}' really paid to the business, or by it?")
    return out


# "40 clinics", "500 paying users": a number of buyers, with no sign that it is money.
_NUMBER_OF = (
    r"(?<![\d.₹])(?<!rs )(?<!rs\. )(?<!inr )\b{figure}(?:\.0+)?\s+"
    r"(?:(?!(?:from|in|for|on|as|of|to|at|by|per|and|or|with|via|through|a|an|the|each|"
    r"every|rupees?|lakhs?|crores?|thousand)\b)[a-z-]+\s+)?"
    r"(?!(?:rupees|rs|lakhs|crores|thousands|savings|sales|fees|wages|earnings|takings|"
    r"comes|goes|is|was|has|as|plus|less|across|this|pays|covers|leaves|gets|costs|makes|"
    r"brings|stays|remains|days|weeks|months|years)\b)[a-z-]{{2,}}s\b"
)


def _buyers_as_money(book: ledger.Ledger, src: Sources) -> list[float]:
    """Amounts that are really how many people pay an income's price. Two readings can agree
    on this mistake, and the total is then wrong though every figure has a place."""
    uncounted = [e for e in book.entries if e.kind != "cost" and not e.count]
    if len(uncounted) < 2 or all(e.kind != "income" for e in uncounted):
        return []
    return [
        e.amount
        for e in uncounted
        if re.search(_NUMBER_OF.format(figure=f"{e.amount:.10g}"), src.text, re.I)
    ]


def problems(book: ledger.Ledger, src: Sources) -> list[str]:
    """Why the ledger cannot be trusted yet, worded so the reader can correct it."""
    out = []
    if lost := _lost(book, src):
        out.append(
            f"These figures are not in your answer: {', '.join(f'{f:.10g}' for f in lost)}. "
            "How many are sold is the count of the sale's income entry."
        )
    if buyers := _buyers_as_money(book, src):
        out.append(
            f"{', '.join(f'{f:.10g}' for f in buyers)} is how many buy or pay, not money: "
            "remove its entry and write it as the count of the income entry that has the "
            "price."
        )
    for days, period in _DAYS_OPEN.findall(src.text):
        if getattr(book, f"open_days_per_{period.lower()}") != float(days):
            out.append(
                f"{days} is open_days_per_{period.lower()}, not an amount or a count."
            )
    pieces = {_key(e.pieces) for e in book.entries if e.pieces}
    for held in _PACK_OF.findall(src.text):
        if _key(float(held)) not in pieces:
            out.append(
                f"{held} is how many pieces are in each batch: put it in pieces of the "
                "income, whose count is the number of batches."
            )
    said = _given(src)
    made_up = {
        _key(n)
        for n in [
            *_amounts(book),
            *(e.count for e in book.entries if (e.count or 0) >= 10),
        ]
        if _key(n) not in said
    }
    if made_up:
        out.append(
            f"Nobody gave these figures: {', '.join(f'{f:.10g}' for f in sorted(made_up))}. "
            "Copy figures exactly and never add or multiply them."
        )
    repeated = [
        f
        for f, times in Counter(map(_key, _amounts(book))).items()
        if times > max(said[f], 1) and f
    ]
    if repeated:
        out.append(
            f"These amounts are used more often than they were given: "
            f"{', '.join(f'{f:.10g}' for f in repeated)}."
        )
    return out


def check(book: ledger.Ledger, src: Sources) -> dict:
    """The finished statement, with notes on anything assumed or left out. Raises
    `ledger.Unclear` when a figure has no place, so a partial total is never shown."""
    book = _without_guesses(book, src)
    if book.disputed or problems(book, src):
        lost = _lost(book, src)
        raise ledger.Unclear(
            "I haven't given a total, because it could be wrong. "
            + (
                f"I'm not sure where {_listed(lost)} fits: is it income, a one-time cost "
                "or a monthly cost?"
                if lost
                else "Please list each amount with what it is for and whether it is once "
                "or every month."
            )
        )
    try:
        result = ledger.statement(book)
    except ledger.Unclear as exc:
        raise ledger.Unclear(f"I haven't given a total. {exc}") from exc
    result["notes"] = _notes(book, src, result)
    incomes = [e for e in book.entries if e.kind == "income"]
    if len(incomes) > 1 and _COMPARES.search(src.text):
        flat = [e for e in incomes if e.per == "month" and e.count is None]
        each = [e for e in incomes if e.per == "sale" and e.count is None]
        if len(incomes) == 2 and flat and each:
            own = [
                e.amount for e in book.entries if e.kind == "cost" and e.per == "sale"
            ]
            result["flat_or_each"] = {
                "flat": flat[0].amount,
                "each": each[0].amount,
                "own_cost": sum(own),
            }
            return result
        rest = [e for e in book.entries if e.kind != "income"]
        ways = [
            (e.name, ledger.statement(book.model_copy(update={"entries": [e, *rest]})))
            for e in incomes
        ]
        if all(way["monthly_income"] is not None for _, way in ways):
            result["options"] = [
                {
                    "name": name,
                    "monthly_income": way["monthly_income"],
                    "left_a_month": way["left_a_month"] if rest else None,
                }
                for name, way in ways
            ]
            # Added together they would describe a business nobody proposed.
            result["left_a_month"] = result["monthly_income"] = None
    return result


def _listed(values: list[float]) -> str:
    texts = [rupees_text(v) if v >= 100 else f"{v:.10g}" for v in values]
    return " and ".join([", ".join(texts[:-1]), texts[-1]] if texts[1:] else texts)


def _names(entries: list[ledger.Entry]) -> str:
    return ", ".join(e.name.lower() for e in entries)


def _is_monthly(name: str) -> bool:
    return bool(_ALWAYS_MONTHLY.search(name)) and not _PAID_AHEAD.search(name)


def _answer_if(book: ledger.Ledger, changed: list[ledger.Entry], per: str) -> str:
    """The first line of the statement if some costs were paid at another interval."""
    entries = [
        e.model_copy(update={"per": per}) if e in changed else e for e in book.entries
    ]
    other = ledger.statement(book.model_copy(update={"entries": entries}))
    return ledger.render({**other, "notes": []})[0].split("\n")[0]


def _notes(book: ledger.Ledger, src: Sources, result: dict) -> list[str]:
    notes = []
    unsaid = [
        e
        for e in book.entries
        if e.kind == "cost"
        and e.per in ("month", "once")
        and not _period_given(src.text, e.amount)
    ]
    monthly = [e for e in unsaid if e.per == "month"]
    # Among set-up spending, a cost with no period could belong to either.
    setting_up = any(e.kind == "cost" and e.per == "once" for e in book.entries)
    unsure = [e for e in monthly if setting_up and not _is_monthly(e.name)]
    once = [e for e in unsaid if e.per == "once"]
    if monthly:
        note = f"I read {_names(monthly)} as monthly"
        other = _answer_if(book, unsure, "once") if unsure else ""
        notes.append(
            f"{note}. If {_names(unsure)} {'is' if len(unsure) == 1 else 'are'} "
            f"paid once: {other}"
            if other
            and other != ledger.render({**result, "notes": []})[0].split("\n")[0]
            else f"{note}; tell me if that is wrong."
        )
    if once and result["left_a_month"] is not None:
        # Which it is changes the answer, so both answers are given.
        notes.append(
            f"I read {_names(once)} as paid once. If you pay "
            f"{'it' if len(once) == 1 else 'them'} every month: "
            f"{_answer_if(book, once, 'month')}"
        )
    if each := [
        e
        for e in book.entries
        if e.kind == "cost" and e.per == "sale" and not e.count
        and not _period_given(src.text, e.amount)
        and not _EACH.search(_clause_of(src.text, e.amount))
    ]:  # fmt: skip
        notes.append(f"I read {_names(each)} as paid for each sale.")
    left_out = [f"{u.figure:.10g} ({u.why})" for u in book.not_used if u.figure >= 10]
    if left_out:
        notes.append(f"Not part of the sum: {', '.join(left_out)}.")
    used = set(map(_key, _placed(book)))
    skipped = [
        f"{name} {rupees_text(amount)} ({where})"
        for name, amount, where in src.recorded
        if _key(amount) not in used
    ]
    if skipped and (result["left_a_month"] is not None or result["break_even"]):
        notes.append(f"On record but not counted here: {', '.join(skipped)}.")
    return notes


# --- the model's part: labels -------------------------------------------------------------

_NULLABLE_NUMBER = {"type": ["number", "null"]}
_SCHEMA = {
    "type": "object",
    "properties": {
        "entries": {
            "type": "array",
            "maxItems": 30,
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "kind": {
                        "enum": ["income", "cost", "money_in_hand", "target_profit"]
                    },
                    "amount": {"type": "number"},
                    "per": {
                        "enum": [
                            *ledger.Period.__args__, "sale", "once",
                            "percent_of_income",
                        ]
                    },
                    "count": _NULLABLE_NUMBER,
                    "count_per": {"enum": [*ledger.Period.__args__, None]},
                    "pieces": _NULLABLE_NUMBER,
                    "percent_sold": _NULLABLE_NUMBER,
                    "item": {"type": ["string", "null"]},
                },
                "required": [
                    "name", "kind", "amount", "per", "count", "count_per",
                    "pieces", "percent_sold", "item",
                ],
            },
        },
        "open_days_per_month": _NULLABLE_NUMBER,
        "open_days_per_week": _NULLABLE_NUMBER,
        "months": _NULLABLE_NUMBER,
        "asked": {"enum": list(ledger.Asked.__args__)},
        "not_used": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"figure": {"type": "number"}, "why": {"type": "string"}},
                "required": ["figure", "why"],
            },
        },
    },
    "required": [
        "entries", "open_days_per_month", "open_days_per_week", "months", "asked",
        "not_used",
    ],
}  # fmt: skip


def _line(
    name,
    kind,
    amount,
    per,
    count=None,
    count_per=None,
    item=None,
    percent_sold=None,
    pieces=None,
) -> dict:
    return {
        "name": name, "kind": kind, "amount": amount, "per": per,
        "count": count, "count_per": count_per, "percent_sold": percent_sold, "pieces": pieces, "item": item,
    }  # fmt: skip


def _example(message: str, entries: list[dict], asked: str, **more) -> str:
    book = {
        "entries": entries, "open_days_per_month": None, "open_days_per_week": None,
        "months": None, "asked": asked, "not_used": [], **more,
    }  # fmt: skip
    return f"{message}\n-> {json.dumps(book)}"


_RULES = "\n".join(
    [
        "You label the figures in a money question. You never calculate: code does the sums. "
        "Every figure in the new message must appear exactly once in your answer: as an "
        "amount, a count, opening days, months, or in not_used. Copy figures exactly; write "
        "lakh and thousand out in full (1.2 lakh = 120000).",
        "kind: income (what customers pay), cost (anything paid out), money_in_hand "
        "(savings, budget, loan or grant received), target_profit (what they want to earn).",
        "amount is for ONE sale, person or item; count is how many of them. If a total for "
        "several is given ('two staff cost 24000'), amount is that total and count is null.",
        "per: 'sale' for a price or cost of each item sold (count = how many are sold, "
        "count_per = how often); 'month', 'week', 'day', 'two_months', 'quarter', 'half_year' or 'year' for regular amounts, "
        "including a monthly fee paid by a number of members (count = members); 'once' for "
        "equipment, deposits, advances and other set-up spending; 'percent_of_income' for "
        "commissions and fees given in %. Rent, bills and pay for "
        "people who work there are 'month' unless another period is given. A cost of making each item has per 'sale' and count null.",
        "A rate per hour, night, visit or class is per 'sale' too: count = how many hours, "
        "nights, visits or classes, count_per = how often. percent_sold: only when not all "
        "of the count is sold ('60% occupied').",
        "pieces: only when sales are counted in batches or boxes but the price is for one "
        "piece: how many pieces are in each. A cost per batch is then per 'sale' with count = "
        "batches.",
        "Several months paid ahead ('three months of rent') is 'once' with count = months. "
        "An amount a day 'for 25 days' is per 'day', and 25 is open_days_per_month.",
        "item: the product, when several are sold, the same word for its price and its cost.",
        "open_days_per_month or open_days_per_week: only if the user says it. months: only "
        "if they ask about a stretch of time.",
        "asked: left_over (what is left, profit, what they keep, are they profitable), "
        "revenue (sales, turnover, what comes in), total_cost, break_even, units_for_target "
        "(how many to earn a stated profit), enough_money (is it enough, how long will it "
        "last), payback, full_plan (asks to plan the finances), advice (should I...).",
        "not_used: figures that are not an income or cost of this business, such as a "
        "competitor's price, an old price being replaced or a floor area, each with why.",
        "Figures given earlier are listed when there are any. Add an earlier figure as an "
        "entry when the question needs it and the new message does not replace it: a "
        "question about profit needs the price, the sales and every known cost.",
    ]
)
_EXAMPLES = [
    _example(
        "35 kids join at 1100 a month, the room is 9000 and two teachers get 7000 each. "
        "What do I make?",
        [
            _line("kids' fees", "income", 1100, "month", 35),
            _line("room", "cost", 9000, "month"),
            _line("teachers", "cost", 7000, "month", 2),
        ],
        "left_over",
    ),
    _example(
        "Got 1.8 lakh. Oven 70000, licence 12000, and 3 tables at 4000 each. How much "
        "remains?",
        [
            _line("savings", "money_in_hand", 180000, "once"),
            _line("oven", "cost", 70000, "once"),
            _line("licence", "cost", 12000, "once"),
            _line("tables", "cost", 4000, "once", 3),
        ],
        "left_over",
    ),
    _example(
        "I sell 45 parathas a day at 60, each costs 22, open 25 days a month. Rent 14000, "
        "gas 3000 a week, and the delivery app takes 18%. The stall next door charges 75. "
        "Profit?",
        [
            _line("parathas", "income", 60, "sale", 45, "day", "paratha"),
            _line("ingredients", "cost", 22, "sale", None, None, "paratha"),
            _line("rent", "cost", 14000, "month"),
            _line("gas", "cost", 3000, "week"),
            _line("delivery app commission", "cost", 18, "percent_of_income"),
        ],
        "left_over",
        open_days_per_month=25,
        not_used=[{"figure": 75, "why": "the neighbour's price"}],
    ),
    _example(
        "Soap costs 30 to make and sells for 85. How many do I need to sell to earn 20000 "
        "a month with 11000 of fixed costs?",
        [
            _line("soap", "income", 85, "sale", None, None, "soap"),
            _line("making cost", "cost", 30, "sale", None, None, "soap"),
            _line("fixed costs", "cost", 11000, "month"),
            _line("wanted profit", "target_profit", 20000, "month"),
        ],
        "units_for_target",
    ),
    _example(
        "Lassi 50, it costs me 20. We do 70 a day, 26 days. Two boys at 9000 each and "
        "2 lakh for a counter. Profit a month?",
        [
            _line("lassi", "income", 50, "sale", 70, "day", "lassi"),
            _line("making cost", "cost", 20, "sale", None, None, "lassi"),
            _line("two boys", "cost", 9000, "month", 2),
            _line("counter", "cost", 200000, "once"),
        ],
        "left_over",
        open_days_per_month=26,
    ),
    _example(
        "A tray of 24 buns costs 150 to bake, a bun sells at 15 and I sell 40 trays a "
        "month. Profit?",
        [
            _line("buns", "income", 15, "sale", 40, "month", "buns", pieces=24),
            _line("baking", "cost", 150, "sale", 40, "month", "buns"),
        ],
        "left_over",
    ),
    _example(
        "8 desks rented at 350 a day each, usually 75% taken, 24 days a month. Costs are "
        "31000 a month. What is left?",
        [
            _line("desks", "income", 350, "sale", 8, "day", percent_sold=75),
            _line("costs", "cost", 31000, "month"),
        ],
        "left_over",
        open_days_per_month=24,
    ),
    _example(
        "With 6 lakh saved and 48000 going out every month, how much is left after 5 "
        "months?",
        [
            _line("savings", "money_in_hand", 600000, "once"),
            _line("monthly spending", "cost", 48000, "month"),
        ],
        "left_over",
        months=5,
    ),
]
_PROMPTS = [
    "\n".join([_RULES, "Examples:", *examples, "Reply with JSON only."])
    for examples in (_EXAMPLES, _EXAMPLES[::-1], _EXAMPLES[4:] + _EXAMPLES[:4])
]


def applies(
    capabilities: list[str], text: str, said: list[str], plan_saved: bool
) -> bool:
    """Whether this message is a sum over figures the user gave, as opposed to a question the
    saved finance plan answers or one change tried out on it."""
    if "finance" not in capabilities or orchestrator.only_counts(text):
        return False
    here = len(figures(digits(text)))
    if plan_saved:
        return here >= 2 and not intent.is_scenario(text)
    return len(figures(digits("\n".join(said)))) >= 2 and (here > 0 or "?" in text)


def text_of(record: dict) -> str:
    """The statement as the user sees it, or the question asked instead of a total."""
    return record.get("summary") or record.get("error") or ""


def answers_alone(record: dict, capabilities: list[str], text: str) -> bool:
    """Whether the statement is the whole answer: a plain sum in English, or a question back.
    Advice, other languages and other kinds of help need the model's words around it."""
    asked = (record.get("data") or {}).get("asked")
    decided = "flat_or_each" in (record.get("data") or {})
    return (
        capabilities == ["finance"]
        and text.isascii()
        and (decided or asked != "advice")
    )


def is_stated(record: dict, reply: str) -> bool:
    """Whether a reply gives the statement's main figure (or the statement itself)."""
    headline = (record.get("data") or {}).get("headline")
    if headline is None:
        return text_of(record) in reply
    values = {round(v) for _, v, _ in orchestrator.read_figures(reply)}
    return round(headline) in values


def _totals(book: dict, src: Sources) -> tuple | None:
    """What a reading adds up to, for comparing two of them; None when it cannot be used.
    Costs whose period nobody stated count as paid once: that is settled later."""
    try:
        parsed = ledger.Ledger.model_validate(book)
        if problems(parsed, src):
            return None
        entries = [
            e.model_copy(update={"per": "once"})
            if e.kind == "cost"
            and e.per == "month"
            and not _period_given(src.text, e.amount)
            else e
            for e in parsed.entries
        ]
        r = ledger.statement(parsed.model_copy(update={"entries": entries}))
    except (ValueError, ValidationError):
        return None
    even = (r["break_even"] or {}).get("units_per_month")
    totals = ("monthly_income", "monthly_costs", "money_in_hand", "one_time_costs")
    return (*(r[k] for k in totals), even, r.get("target_profit"))


async def read(model: ChatModel, src: Sources) -> dict:
    """The ledger for a message as tool arguments, or {} when it could not be read.

    The small model now and then gives a figure the wrong label, which no check of the figures
    can see. Two readings, with the examples in a different order, must come to the same
    totals; a third decides between them. When none agree there is no answer to trust."""
    readings: list[tuple[tuple, dict]] = []
    first: dict = {}
    for prompt in _PROMPTS:
        book = await _read_once(model, src, prompt)
        if book and all(e["kind"] == "money_in_hand" for e in book["entries"]):
            return {}  # money and nothing to set against it: there is no sum here
        first = first or book
        totals = _totals(book, src)
        if totals is None:
            continue
        if any(totals == other for other, _ in readings):
            return await _with_periods(model, src, book)
        readings.append((totals, book))
    if len(readings) > 1:
        logger.info("assistant: readings of a money question disagree")
        return {**readings[0][1], "disputed": True}
    return await _with_periods(model, src, readings[0][1] if readings else first)


async def _read_once(model: ChatModel, src: Sources, prompt: str) -> dict:
    """One reading, corrected (at most twice) when a figure was lost, repeated or made up."""
    earlier = [
        *[f"- the user said: {t[:400]}" for t in src.earlier if figures(t)][-4:],
        *(
            f"- {name}: {amount:.10g} a month ({where})"
            for name, amount, where in src.recorded
        ),
        *(f"- {k}" for k in src.known),
    ]
    here = ", ".join(f"{f:.10g}" for f in figures(src.text)) or "none"
    content = (
        "Given earlier:\n" + "\n".join(earlier) + "\n\n" if earlier else ""
    ) + f"New message: {src.text}\nFigures in it: {here}"
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": content},
    ]
    best: dict = {}
    raised: set[str] = set()
    for _ in range(3):
        raw = await model.complete_json(messages, _SCHEMA)
        try:
            book = ledger.Ledger.model_validate(json.loads(raw))
            book = _without_guesses(book, src)
        except (ValueError, ValidationError):
            logger.info("assistant: a money question was not read in a usable form")
            wrong = ["The answer did not fit the format."]
        else:
            wrong = problems(book, src)
            if not wrong:
                # Each doubt is raised once; an answer that stands by itself is kept.
                wrong = [d for d in _doubts(book, src) if d not in raised]
                raised.update(wrong)
            if not best or not problems(book, src):
                best = book.model_dump()
        if not wrong:
            break
        messages += [
            {"role": "assistant", "content": raw},
            {
                "role": "user",
                "content": f"{' '.join(wrong)} Write the whole answer again.",
            },
        ]
    return best


# What a cost is decides how often it is paid, which the small model judges far better than
# "once or every month?" asked outright.
_PAID_PROMPT = (
    "A small business in India listed these costs. For each number answer monthly (it is "
    "paid again every month: wages of a worker, rent or use of a place, bills, services "
    "such as servers, instalments, supplies) or once (a thing that is bought and kept, a deposit or "
    "advance, a permit, building work)."
)


def _period_given(text: str, amount: float) -> bool:
    """Whether the words around an amount say how often it is paid."""
    clause = _clause_of(text, amount)
    # An earlier figure was read together with its own message.
    return not clause or bool(_PERIOD.search(clause))


def _clause_of(text: str, amount: float) -> str:
    """The words around an amount, or "" when it is not in the text."""
    clauses = re.split(r"[,;?!]|\.(?!\d)|\band\b|\bbut\b", text)
    return next((c for c in clauses if _key(amount) in _values(c)), "")


def _same_sentence(text: str, *amounts: float) -> bool:
    return any(
        {_key(a) for a in amounts} <= _values(sentence)
        for sentence in re.split(r"[;?!]|\.(?!\d)", text)
    )


async def _with_periods(model: ChatModel, src: Sources, book: dict) -> dict:
    """Costs in a running business whose period the person did not say ("the helper gets
    9000") are asked about on their own: once or every month changes the whole answer."""
    entries = book.get("entries") or []
    running = any(e["per"] not in ("once", "percent_of_income") for e in entries)
    unsaid = [
        e
        for e in entries
        if e["kind"] == "cost"
        and e["per"] in ("once", "month")
        and not _period_given(src.text, e["amount"])
    ]
    if not running or not unsaid:
        return book
    numbers = [str(n) for n in range(1, len(unsaid) + 1)]
    listed = "\n".join(
        f"{n}. {e['name']} {e['amount']:.10g}"
        for n, e in zip(numbers, unsaid, strict=True)
    )
    paid = {"type": "string", "enum": ["monthly", "once"]}
    raw = await model.complete_json(
        [
            {"role": "system", "content": _PAID_PROMPT},
            {"role": "user", "content": listed},
        ],
        {
            "type": "object",
            "properties": dict.fromkeys(numbers, paid),
            "required": numbers,
        },
    )
    try:
        found = json.loads(raw)
        periods = [{"monthly": "month", "once": "once"}[found[n]] for n in numbers]
    except (ValueError, KeyError, TypeError):
        return book
    torn = []
    for entry, period in zip(unsaid, periods, strict=True):
        if _is_monthly(entry["name"]):
            entry["per"] = "month"
        elif entry["per"] != period:
            torn.append(entry)
    for entry in torn:
        # The rest of the list it was named in decides; alone, it is counted every month.
        listed_with = [
            e["per"]
            for e in unsaid
            if e not in torn and _same_sentence(src.text, e["amount"], entry["amount"])
        ]
        entry["per"] = "once" if set(listed_with) == {"once"} else "month"
    return book
