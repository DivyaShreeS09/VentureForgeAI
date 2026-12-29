"""Where a venture stands, read from its own records: what the evidence shows about demand,
the money, the direction that follows, what is unresolved and the next thing to do.

One reading for the Overview, the Blueprint, the pitch deck and the assistant, so they cannot
disagree. It is fixed rules, never a score or a forecast. A saved file, a saved design or a
finished task is a record of work; only a recorded outcome says anything about customers."""

import math
import re
from datetime import date

from app.analysis import duties, execution
from app.analysis.execution import Execution, Experiment
from app.analysis.financial_model import rupees_text

# Tasks whose point is to learn something from customers, by what people call them.
_ASKS = re.compile(
    r"\b(interview|survey|ask|count|observe|measure|pilot|trial|stall|pop-?up|pre-?order"
    r"|demo|test (?:with|sale)|customer|visitor|waitlist|letter of intent)",
    re.IGNORECASE,
)
_ABOUT_DEMAND = ("problem", "interest", "payment")
_HIGH_RISK = 12


def _s(text: str, basis: str = "calculation", detail: str = "", link: str = "") -> dict:
    return {"text": text, "basis": basis, "detail": detail, "link": link}


# ---- demand --------------------------------------------------------------------------------


def _latest(plan: Execution) -> dict[str, Experiment]:
    """The most recent finished experiment on each question; it replaces earlier answers."""
    found: dict[str, Experiment] = {}
    done = [e for e in plan.experiments if e.status == "finished" and e.result.strip()]
    for e in sorted(done, key=lambda e: e.ended_on or ""):
        if e.tests:
            found[e.tests] = e
    return found


def _silent(plan: Execution) -> list:
    """Finished customer work whose outcome nobody wrote down."""
    told = {e.from_task for e in plan.experiments if e.result.strip()}
    return [
        t
        for t in plan.tasks
        if t.status == "done" and _ASKS.search(t.title) and t.id not in told
    ]


def _shown(e: Experiment) -> dict:
    return _s(e.result.strip(), "user", f"Tested: {e.hypothesis}", "launch")


def _demand(plan: Execution, needed: int | None, words: dict) -> dict:
    latest = _latest(plan)
    about = [latest[k] for k in ("payment", "interest", "problem") if k in latest]
    sold = [a for a in plan.actuals if a.revenue > 0]
    against = [e for e in about if e.learned == "against"]
    quotes = [
        _s(
            f"“{f.text}”",
            "user",
            " · ".join(x for x in (f.source, day(f.on)) if x),
            "launch",
        )
        for f in plan.feedback[-3:]
    ]
    pay = latest.get("payment")
    paid = bool(pay and pay.learned == "supports")
    if sold:
        total = sum(a.revenue for a in sold)
        return {
            "status": "paid",
            "title": f"Customers have paid: {rupees_text(total)} is recorded",
            "found": [_s(f"{len(sold)} month(s) of sales are recorded.", "user")]
            + [_shown(e) for e in about],
            "does_not_show": "Past sales do not show that the planned level will be reached.",
        }
    if against and not paid:
        return {
            "status": "against",
            "title": "The latest test went against the idea",
            "found": [_shown(e) for e in about],
            "does_not_show": "One result does not rule out another customer, price or offer.",
        }
    if paid:
        return {
            "status": "paid",
            "title": "A test supports that people will pay",
            "found": [_shown(e) for e in about],
            "does_not_show": f"It does not show that {needed:,} {words['volume']} will, "
            "which is what covers the costs."
            if needed
            else "It does not show how many will.",
        }
    supported = {e.tests for e in about if e.learned == "supports"}
    if supported == {"problem"}:
        return {
            "status": "heard",
            "title": "The problem is there; whether people want this answer to it is untested",
            "found": [_shown(e) for e in about],
            "does_not_show": "Having the problem does not show that people want this, or "
            "would pay for it.",
        }
    if supported:
        return {
            "status": "interest",
            "title": "People say they want this; nobody has committed money yet",
            "found": [_shown(e) for e in about],
            "does_not_show": "Saying yes costs nothing. It does not show anyone would pay.",
        }
    if about:
        return {
            "status": "unclear",
            "title": "The tests so far do not settle whether people want this",
            "found": [_shown(e) for e in about],
            "does_not_show": "A mixed result neither supports nor rules out the idea.",
        }
    silent = _silent(plan)
    if silent:
        return {
            "status": "activity",
            "title": "Customer work is done, but what it showed is not recorded",
            "found": [
                _s(f"“{t.title}” is marked done.", "user", t.evidence) for t in silent
            ]
            + quotes,
            "does_not_show": "A finished task shows that work was done, not what it found.",
        }
    if quotes:
        return {
            "status": "heard",
            "title": "A few remarks are recorded; nothing has been tested",
            "found": quotes,
            "does_not_show": "Remarks from a few people do not show that others agree, or "
            "that anyone would pay.",
        }
    return {
        "status": "untested",
        "title": "Nothing recorded shows that people want this",
        "found": [],
        "does_not_show": "Until a test is recorded, demand is an assumption.",
    }


# ---- money ---------------------------------------------------------------------------------


def _money(finance: dict | None) -> dict:
    if not finance:
        return {
            "status": "unknown",
            "text": "No price or costs are saved, so nothing can be said about money yet.",
            "provisional": True,
        }
    capital, missing = finance["capital"], finance["missing_inputs"]
    provisional = capital["provisional"]
    total = rupees_text(capital["total"])
    if any("cost" in m for m in missing) and not capital["one_time_costs"]:
        text = f"{total} is needed so far. Set-up costs are not entered, so the real amount is higher."
        if capital["available"] is None:
            return {"status": "unconfirmed", "text": text, "provisional": True}
        return {"status": "incomplete", "text": text, "provisional": True}
    if capital["available"] is None:
        return {
            "status": "unconfirmed",
            "text": f"{total} is needed. How much money you have is not confirmed.",
            "provisional": provisional,
        }
    have, gap = rupees_text(capital["available"]), capital["surplus_or_shortfall"]
    if missing:
        return {
            "status": "incomplete",
            "text": f"{total} is needed so far and {have} is available. Some figures are missing.",
            "provisional": True,
        }
    if gap < 0:
        return {
            "status": "short",
            "text": f"{total} is needed and {have} is available: {rupees_text(-gap)} short.",
            "provisional": provisional,
        }
    return {
        "status": "covered",
        "text": f"{have} covers the {total} needed, if the cost figures hold.",
        "provisional": provisional,
    }


def _estimated(finance: dict | None) -> tuple[int, int, dict | None]:
    """(set-up money resting on guesses, all set-up money, the largest guess)."""
    lines = (finance or {}).get("cost_lines", {}).get("one_time", [])
    guesses = [x for x in lines if x["source"] != "quote"]
    return (
        sum(x["amount"] for x in guesses),
        sum(x["amount"] for x in lines),
        max(guesses, key=lambda x: x["amount"], default=None),
    )


def day(value: str) -> str:
    return f"{date.fromisoformat(value[:10]):%d %b %Y}".lstrip("0") if value else ""


# ---- what follows --------------------------------------------------------------------------


# What can be carried to a stall and sold there. A class, a treatment or a stay cannot.
_GOODS = re.compile(
    r"\b(food|caf[eé]s?|restaurants?|baker\w*|snacks?|juices?|coffee|tea|sweets|meals?"
    r"|shops?|stores?|boutiques?|retail|groc\w*|cloth\w*|jewell?ery|gifts?|books?|toys?"
    r"|plants?|craft\w*|kiosks?|stalls?)\b",
    re.IGNORECASE,
)


def _next_test(
    finance: dict | None, needs: dict, status: str, about: str
) -> tuple[str, str]:
    """(what to do, when it is done) to learn whether people will pay."""
    price = ((finance or {}).get("unit_economics") or {}).get("price_per_unit")
    at = f"at {rupees_text(price)}" if price else "at the price you have in mind"
    many = "Write down how many were asked and how many paid or signed."
    if status in ("untested", "heard") and not price:
        return (
            "Ask ten possible customers how they handle this today and what it costs them",
            "Write down how many described the problem without being prompted.",
        )
    model = ((finance or {}).get("words") or {}).get("model")
    if needs.get("software") or model == "subscription":
        return (f"Ask five possible customers to pay for one month {at}", many)
    if needs.get("product"):
        return (f"Ask three possible buyers for a deposit or written order {at}", many)
    if needs.get("space") and not _GOODS.search(about):
        return (
            f"Ask five possible customers to book and pay in advance {at}, for a first "
            "session in a borrowed or hired space",
            many,
        )
    if needs.get("space"):
        return (
            f"Sell {at} from a stall or borrowed space for one weekend",
            "Write down how many people passed, how many stopped and how many paid.",
        )
    return (f"Offer it {at} to five possible customers and ask for payment", many)


def _open_test(plan: Execution) -> execution.Task | None:
    held = {x["id"] for x in execution.stuck(plan)}
    return next(
        (
            t
            for t in execution.in_order(plan.tasks)
            if t.status in ("todo", "doing")
            and t.id not in held
            and _ASKS.search(t.title)
        ),
        None,
    )


def _act(title: str, why: str, done: str, tab: str, record_from: str | None = None):
    return {
        "title": title,
        "why": why,
        "done_when": done,
        "tab": tab,
        "record_from": record_from,
    }


def _next(plan, finance, needs, demand, money, direction, about) -> dict:
    if silent := _silent(plan):
        t = silent[0]
        return _act(
            f"Write down what “{t.title}” showed",
            "The work is done. Its result decides what to test next.",
            "The result says how many people, what they said and whether it supports the idea.",
            "launch",
            t.id,
        )
    if direction == "describe":
        return _act(
            "Enter a price and your main costs",
            "They show how many customers the idea needs, which is what to test.",
            "Finance shows a break-even.",
            "finance",
        )
    if direction == "rethink":
        return _act(
            "Decide what to change: the customer, the price or the offer",
            "The latest result went against the plan as it is.",
            "The decision and its reason are recorded, with a new test.",
            "launch",
        )
    if direction == "test":
        title, done = _next_test(finance, needs, demand["status"], about)
        if demand["status"] != "interest" and (t := _open_test(plan)):
            return _act(
                f"Finish “{t.title}”" if t.status == "doing" else f"Do “{t.title}”",
                "It is the next planned step that can show whether people want this.",
                "Its result is recorded, not only that it was done.",
                "launch",
            )
        if demand["status"] == "unclear":  # the same test again would teach nothing new
            return _act(
                "Ask those who did not say yes what stopped them, then test one change",
                f"The last test did not settle it: “{demand['found'][0]['text']}”",
                "The main reason is written down, and a test with the price, the offer or "
                "the customer changed has a result.",
                "launch",
            )
        return _act(
            title, "Nothing recorded yet shows that anyone would pay.", done, "launch"
        )
    if direction == "fund":
        first = (finance["fit_to_budget"].get("reduce_first") or [None])[0]
        if first:
            return _act(
                f"Find a cheaper way to get “{first['name']}”",
                f"At {rupees_text(first['amount'])} it is the largest set-up cost, and the "
                f"plan is {rupees_text(finance['fit_to_budget']['short_by'])} short.",
                "Procurement holds a used, rented or smaller option with its price.",
                "procurement" if first["from_procurement"] else "finance",
            )
        return _act(
            "Choose how to close the gap",
            money["text"],
            "Finance shows no gap.",
            "finance",
        )
    held = {x["id"] for x in execution.stuck(plan)}
    for t in execution.in_order(plan.tasks):
        if t.status in ("todo", "doing") and t.id not in held:
            return _act(
                f"Finish “{t.title}”" if t.status == "doing" else f"Do “{t.title}”",
                "It is the next step in your plan and nothing holds it up.",
                "Its result is recorded.",
                "launch",
            )
    return _act(
        "Plan the next milestone",
        "Demand and money support going on, and no open task is ready to start.",
        "The Launch plan has a dated next step.",
        "launch",
    )


def _direction(plan, finance, demand, money) -> dict:
    needed = ((finance or {}).get("break_even") or {}).get("units_per_month")
    planned = (finance or {}).get("planned_units")
    words = (finance or {}).get("words") or {}
    setup = (finance or {}).get("capital", {}).get("one_time_costs") or 0
    reasons = [
        _s(demand["title"] + ".", "calculation", demand["does_not_show"], "launch")
    ]
    if finance:
        reasons.append(_s(money["text"], "calculation", "", "finance"))
    if needed and planned is not None:
        reasons.append(
            _s(
                f"The plan counts on {planned:,.0f} {words['volume']}; {needed:,} cover the costs.",
                "calculation",
                "The planned number is yours and has not been observed.",
                "finance",
            )
        )
    even = (finance or {}).get("break_even") or {}
    loses = bool(finance) and even.get("contribution_per_unit", 1) <= 0
    if demand["status"] == "against" or loses:
        if loses:
            reasons.insert(0, _s(even["reason"], "calculation", "", "finance"))
        return {
            "key": "rethink",
            "title": "Change the price or the costs before going further"
            if loses
            else "Change the plan before spending more",
            "reasons": reasons,
            "changes_if": "A new test with a different customer, price or offer succeeds.",
        }
    if not finance and demand["status"] in ("untested", "heard", "activity"):
        return {
            "key": "describe",
            "title": "Put a price and costs to the idea, then test it",
            "reasons": reasons,
            "changes_if": "Once figures are saved, this turns to whether people will pay.",
        }
    if demand["status"] != "paid":
        return {
            "key": "test",
            "title": f"Test whether people will pay before committing the {rupees_text(setup)} set-up cost"
            if setup
            else "Test whether people will pay before building more",
            "reasons": reasons,
            "changes_if": "A recorded test where people pay or sign at your price would "
            "support going ahead; one where they refuse would mean changing the plan.",
        }
    if money["status"] == "short":
        gap = -finance["capital"]["surplus_or_shortfall"]
        return {
            "key": "fund",
            "title": f"Start smaller, or close the {rupees_text(gap)} gap, before committing",
            "reasons": reasons,
            "changes_if": "Quotes below your estimates, or confirmed funds, would close it.",
        }
    stage = next(
        (m for m in execution.milestone_progress(plan) if m["percent"] != 100), None
    )
    return {
        "key": "proceed",
        "title": f"Go on to “{stage['title']}”, in small steps"
        if stage
        else "Go on with the plan, in small steps",
        "reasons": reasons,
        "changes_if": "Sales well under the planned number, or quotes above your "
        "estimates, would be reasons to stop and check.",
    }


def _unresolved(r: dict, plan, finance, demand, money) -> list[dict]:
    found = []

    def add(key: str, text: str, detail: str, tab: str, critical: bool = False):
        found.append(
            {
                "key": key,
                "text": text,
                "detail": detail,
                "tab": tab,
                "critical": critical,
            }
        )

    if demand["status"] != "paid":
        add("demand", demand["title"] + ".", demand["does_not_show"], "launch", True)
    if money["status"] in ("short", "incomplete", "unconfirmed", "unknown"):
        add("money", money["text"], "", "finance", money["status"] == "short")
    for c in r["conflicts"]:
        add("conflict", c["text"], "One of the two is out of date.", c["tab"], True)
    guess, all_setup, largest = _estimated(finance)
    if largest and guess > all_setup / 2:
        add(
            "estimates",
            (
                f"The whole {rupees_text(all_setup)} set-up cost is an estimate, not a quote."
                if guess == all_setup
                else f"{rupees_text(guess)} of the {rupees_text(all_setup)} set-up cost is "
                "an estimate, not a quote."
            ),
            f"The largest is “{largest['name']}” at {rupees_text(largest['amount'])}.",
            "procurement" if largest["from_procurement"] else "finance",
        )
    for s in r["sources"]:
        if s.get("stance") == "against":
            add(
                "source",
                f"A source you kept counts against the plan: “{s['title']}”.",
                s["note"] or "Write down what it means for your plan.",
                "research",
            )
    for gap in r["design_gaps"]:
        add("design", gap["text"], gap["detail"], gap["tab"])
    for b in execution.summary(plan)["blocked"]:
        add(
            "blocked",
            f"“{b['title']}” is blocked.",
            "Find what would unblock it.",
            "launch",
        )
    for live, late in duties.too_early(plan.tasks):
        add(
            "order",
            f"“{late[0].title}” has to be done before “{live.title}”, and the plan does "
            "not say so.",
            "Safety, privacy and permission work comes before real people take part.",
            "launch",
            True,
        )
    for gap in duties.uncovered(plan.tasks, r.get("description", ""), r["needs"] or {}):
        add("duty", gap["text"], gap["detail"], "launch", True)
    today = r["today"]
    late = [
        t
        for t in execution.in_order(plan.tasks)
        if t.status != "done" and t.due and t.due < today
    ]
    if late:
        add(
            "late",
            f"{len(late)} task(s) are past their date, first “{late[0].title}”.",
            "",
            "launch",
        )
    for x in execution.risk_order(plan)[:1]:
        if x["rating"] >= _HIGH_RISK:
            add(
                "risk",
                f"You rated “{x['description']}” {x['rating']} of 25.",
                f"Your plan for it: {x['mitigation']}"
                if x["mitigation"]
                else "It has no plan yet.",
                "launch",
            )
    # Critical first; within that, the order above.
    return sorted(found, key=lambda x: not x["critical"])


def _kept(names: list[str], needs: dict) -> str:
    """What a smaller start shows, what it must still pay for, and what can be shown first."""
    if not names:
        return "You learn about demand, but not whether the full version works."
    listed = " and ".join(f"“{n}”" for n in names[:2])
    if needs.get("product"):
        return (
            "You learn about demand, but not whether the full version works. "
            f"Do not put off {listed}: only a model that does not run can be shown "
            "before it is done."
        )
    if needs.get("software") and not needs.get("space"):
        return (
            "You learn about demand, but not whether the full version works. "
            f"Do not put off {listed}: until it is done, show the app with made-up "
            "records only."
        )
    if len(names) > 1:
        return (
            "You learn about demand, but not whether the full version works. "
            f"Do not put off {listed}: they have to be done before you serve anyone."
        )
    return (
        "You learn about demand, but not whether the full version works. "
        f"Do not put off {listed}: it has to be done before you serve anyone."
    )


def _alternatives(
    finance: dict | None, needs: dict, demand: dict, about: str
) -> list[dict]:
    lines = (finance or {}).get("cost_lines") or {}
    top = lambda name: max(  # noqa: E731
        (x for x in lines.get(name, []) if not duties.is_duty(x["name"])),
        key=lambda x: x["amount"],
        default=None,
    )
    kept = [x["name"] for x in lines.get("one_time", []) if duties.is_duty(x["name"])]
    setup, monthly = top("one_time"), top("monthly")
    found = []
    if demand["status"] != "paid" and (setup or monthly):
        smaller = (
            # A maker's workshop is a space too, but the thing made is what gets tested.
            "Make and place one unit first"
            if needs.get("product")
            else "Trade from a stall or a shared space first"
            if needs.get("space") and _GOODS.search(about)
            else "Start in a borrowed or hired space first"
            if needs.get("space")
            else "Run it by hand for two or three customers first"
        )
        waits = " and ".join(
            f"“{x['name']}” ({rupees_text(x['amount'])}{each})"
            for x, each in ((setup, ""), (monthly, " a month"))
            if x
        )
        found.append(
            _s(
                f"{smaller}. It puts off {waits} until people have paid.",
                "suggestion",
                _kept(kept, needs),
                "launch",
            )
        )
    fit = (finance or {}).get("fit_to_budget") or {}
    if fit and not fit["short_by"] <= 0 and fit["reduce_first"]:
        x = fit["reduce_first"][0]
        found.append(
            _s(
                f"Cut the cost of “{x['name']}” ({rupees_text(x['amount'])}) by renting, buying "
                f"used or doing less. The plan is {rupees_text(fit['short_by'])} short.",
                "suggestion",
                "Ask for a price first; no saving is assumed here.",
                "procurement" if x["from_procurement"] else "finance",
            )
        )
    if (
        finance
        and (unit := finance.get("unit_economics"))
        and finance.get("planned_units")
    ):
        fixed = finance["capital"]["monthly_fixed_costs"]
        higher = unit["price_per_unit"] * 1.1
        higher = round(higher) if higher >= 20 else higher  # nobody charges ₹218.90
        left = higher * (1 - unit["fee_share"]) - unit["variable_cost_per_unit"]
        now = finance["break_even"].get("units_per_month")
        if now and left > 0 and (then := math.ceil(round(fixed / left, 9))) < now:
            found.append(
                _s(
                    f"Charge {rupees_text(higher)} instead of {rupees_text(unit['price_per_unit'])}: "
                    f"{then:,} {finance['words']['volume']} would cover the costs instead of {now:,}.",
                    "calculation",
                    "Some customers may refuse the higher price; test both.",
                    "finance",
                )
            )
    return found


def _stages(r: dict, plan: Execution, finance, demand, money) -> list[dict]:
    """The five parts of building a venture and where each one stands. `state` is "done" only
    for what the records can show: the idea is described, people paid, the money adds up."""
    designed = [d["studio"] for d in r.get("designs", [])]
    wanted = [
        s for s in ("product", "space", "software") if r["needs"] and r["needs"].get(s)
    ]
    studio = next((s for s in wanted if s not in designed), None) or next(
        iter(designed or wanted), "space"
    )
    started = bool(plan.tasks or plan.milestones)
    sold = any(a.revenue > 0 for a in plan.actuals)
    rows = [
        ("understand", "done" if r.get("answers") else "started", "answers"),
        (
            "validate",
            {"paid": "done", "untested": "open"}.get(demand["status"], "started"),
            "launch",
        ),
        ("design", "started" if designed else "open", f"design&studio={studio}"),
        (
            "money",
            {"covered": "done", "unknown": "open"}.get(money["status"], "started"),
            "finance",
        ),
        ("launch", "done" if sold else "started" if started else "open", "launch"),
    ]
    return [
        {"key": key, "state": state, "tab": tab}
        for key, state, tab in rows
        if key != "design" or wanted or designed or not r["needs"]
    ]


def read(records: dict, today: str | None = None) -> dict:
    """`records` is what the Blueprint gathers. Nothing here is stored."""
    r = {**records, "today": today or date.today().isoformat()}
    plan: Execution = r["plan"]
    finance, needs = r["finance"], r["needs"] or {}
    about = r.get("description", "")
    words = (finance or {}).get("words") or {}
    needed = ((finance or {}).get("break_even") or {}).get("units_per_month")
    demand = _demand(plan, needed, words)
    money = _money(finance)
    direction = _direction(plan, finance, demand, money)
    step = _next(plan, finance, needs, demand, money, direction["key"], about)
    after = [
        _act(f"“{t['title']}”", "", "", "launch")
        for t in execution.this_week(plan, date.fromisoformat(r["today"]))
        if t["title"] not in step["title"]
    ]
    stages = execution.milestone_progress(plan)
    return {
        "direction": direction,
        "demand": demand,
        "money": money,
        "next": step,
        "then": after[:2],
        "stages": _stages(r, plan, finance, demand, money),
        "unresolved": _unresolved(r, plan, finance, demand, money),
        "alternatives": _alternatives(finance, needs, demand, about),
        "progress": {
            "tasks_done": sum(t.status == "done" for t in plan.tasks),
            "tasks": len(plan.tasks),
            "outcomes": sum(bool(e.result.strip()) for e in plan.experiments),
            "milestones_done": sum(m["percent"] == 100 for m in stages),
            "milestones": len(stages),
        },
        "evidence": {
            "tests": len(_latest(plan)),
            "remarks": len(plan.feedback),
            "files": len(r["files"]),
            "sources": len(r["sources"]),
            "areas": sum(len(s["snapshot"]["areas"]) for s in r["searches"]),
        },
    }
