"""The Venture Blueprint: one document put together from what the venture has saved.

Each statement carries where it comes from (`basis`), using the same seven words everywhere in
the product. Nothing is written here that no record says: a block without records says what would
fill it. The model's suggestions appear as suggestions, and an idea about customers stays an
assumption until the founder records something that supports it."""

from datetime import date
from typing import Literal

from app.analysis import execution
from app.analysis.financial_model import rupees_text
from app.analysis.procurement import for_one_unit

Basis = Literal[
    "calculation",  # worked out by fixed arithmetic from saved figures
    "source",  # read from a named outside source
    "user",  # the founder said it or entered it
    "unverified",  # claimed, with nothing attached that supports it
    "assumption",  # believed about other people or the future; still to be tested
    "suggestion",  # written by the assistant or a planning rule
    "unknown",  # nothing recorded
]

# How a fact in the venture's memory was learned, in the same words.
FROM_MEMORY: dict[str, Basis] = {
    "confirmed": "user",
    "user_provided": "user",
    "retrieved": "source",
    "calculated": "calculation",
    "ai_suggestion": "suggestion",
    "assumption": "assumption",
}
_FROM_STANDING: dict[str, Basis] = {
    "confirmed": "user",
    "preference": "user",
    "assumption": "assumption",
    "open": "unknown",
}


def say(text: str, basis: Basis, detail: str = "", link: str = "") -> dict:
    return {"text": text, "basis": basis, "detail": detail, "link": link}


def _block(
    title: str, statements: list[dict], empty: str, tab: str, optional: bool = False
) -> dict | None:
    """`empty` says what would fill the block. An optional one is left out while empty."""
    if optional and not statements:
        return None
    return {"title": title, "statements": statements, "empty": empty, "tab": tab}


def _section(key: str, title: str, blocks: list[dict | None]) -> dict:
    return {"id": key, "title": title, "blocks": [b for b in blocks if b]}


def _day(value: str) -> str:
    return f"{date.fromisoformat(value[:10]):%d %b %Y}".lstrip("0")


# ---- the parts ----------------------------------------------------------------------------


def _have(r: dict) -> float | None:
    """The money available that Finance holds, once it is entered."""
    return r["finance"]["capital"]["available"] if r["finance"] else None


def _suggested(written: str | None, rows: list[dict]) -> list[dict]:
    """The model's words, each dated when the records they were written from have changed,
    so advice about an earlier design is not read as advice about this one."""
    if written:
        day = _day(written)
        for row in rows:
            detail = row["detail"].rstrip(". ")
            row["detail"] = (
                f"{detail}. Suggested on {day}, before your latest changes."
                if detail
                else f"Suggested on {day}, before your latest changes."
            )
    return rows


def _written_for_it(r: dict) -> bool:
    return r["assessment"].get("venture_reasoning_source") == "llm"


def _building(r: dict) -> dict:
    have = _have(r)
    direction = [
        say(
            f"Money you have: {rupees_text(have)}",
            "user",
            f"From Finance. Your first answer was: {a['value'] or 'not decided yet'}.",
        )
        if a["topic"] == "Startup budget" and have is not None
        else say(
            f"{a['topic']}: {a['value'] or 'not decided yet'}",
            _FROM_STANDING[a["standing"]],
        )
        for a in r["answers"]
        if a["topic"] != "Customers"
    ]
    customers = [
        say(a["value"][:1].upper() + a["value"][1:], _FROM_STANDING[a["standing"]])
        for a in r["answers"]
        if a["topic"] == "Customers" and a["value"]
    ]
    # Without the model these are sentences any venture of the kind would get.
    plan = (r["assessment"].get("blueprint") or {}) if _written_for_it(r) else {}
    if plan.get("where_to_find_customers"):
        customers += _suggested(
            r.get("assessed"),
            [
                say(
                    f"Where to reach them: {plan['where_to_find_customers']}",
                    "suggestion",
                )
            ],
        )
    model = [
        say(text[:1].upper() + text[1:], "suggestion")
        for text in (plan.get("recommended_starting_model"), plan.get("sales_channel"))
        if text
    ]
    return _section(
        "building",
        "What you are building",
        [
            _block("The idea", [say(r["description"], "user")], "", ""),
            _block(
                "Who it is for", customers, "Say who would pay for this.", "answers"
            ),
            _block(
                "Your direction",
                direction,
                "Answer the seven questions to set it.",
                "answers",
            ),
            _block("How it could start", model, "", "", optional=True),
            _block(
                "Designs",
                [
                    say(
                        d["text"],
                        "calculation",
                        d["detail"],
                        f"design&studio={d['studio']}",
                    )
                    for d in r["designs"]
                ],
                "",
                "design",
                optional=True,
            ),
            _block(
                "Also recorded",
                [
                    say(f"{f['name']}: {f['value']}", FROM_MEMORY[f["provenance"]])
                    for f in r["facts"]
                ],
                "",
                "assistant",
                optional=True,
            ),
        ],
    )


def _worth(r: dict) -> dict:
    reasons = _suggested(
        r.get("assessed"),
        [
            say(x["advantage"], "suggestion")
            for x in r["assessment"].get("why_this_could_work") or []
            if _written_for_it(r)
        ],
    )
    money = []
    finance = r["finance"]
    if finance and not finance["missing_inputs"]:
        unit, words = finance["unit_economics"], finance["words"]
        fee = (
            f" − {rupees_text(unit['fee_per_unit'])} payment and other fees "
            f"({unit['fee_share'] * 100:g}% of the price)"
            if unit["fee_share"]
            else ""
        )
        money.append(
            say(
                f"{words['each']} {rupees_text(unit['contribution_per_unit'])} "
                f"({unit['contribution_margin']:.0%} of the price).",
                "calculation",
                f"{rupees_text(unit['price_per_unit'])} price − "
                f"{rupees_text(unit['variable_cost_per_unit'])} own cost{fee}.",
            )
        )
        even, planned = (
            finance["break_even"].get("units_per_month"),
            r["units_per_month"],
        )
        if even and planned is not None:
            money.append(
                say(
                    f"You plan {planned:,.0f} {words['volume']}; {even:,} cover the costs.",
                    "calculation",
                    "The planned number is yours and still has to be tested.",
                )
            )
    liked = [f for f in r["plan"].feedback if f.sentiment == "positive"]
    heard = [
        say(f"“{f.text}”", "user", " · ".join(x for x in (f.source, _day(f.on)) if x))
        for f in liked[:3]
    ]
    return _section(
        "worth",
        "Why it may be worth pursuing",
        [
            _block(
                "Possible advantages",
                reasons,
                "Write down why a customer would choose this over what they use today, "
                "and test it."
                if r["assessment"]
                else "Run the first assessment.",
                "launch" if r["assessment"] else "assessment",
            ),
            _block(
                "What a sale leaves",
                money,
                "Enter a price and costs in Finance.",
                "finance",
            ),
            _block(
                "Where it could grow",
                [
                    say(x["opportunity"], "suggestion", x.get("reason", ""))
                    # Ways to grow are advice for a venture people already pay for.
                    for x in r.get("growth", [])[:3]
                    if r["position"]["demand"]["status"] == "paid"
                ],
                "",
                "",
                optional=True,
            ),
            _block(
                "Ways to improve it",
                _suggested(
                    r["ideas"].get("written"),
                    [
                        say(
                            x["idea"],
                            "suggestion",
                            f"{x['why'].rstrip('. ')}. Check: {x['test']}",
                        )
                        for x in r["ideas"]["improvements"]
                    ],
                ),
                "",
                "",
                optional=True,
            ),
            _block(
                "What customers liked",
                heard,
                "Record what customers tell you.",
                "launch",
            ),
        ],
    )


_BEARS_ON = {
    "demand": "whether people want it",
    "price": "the price",
    "design": "the design",
    "rules": "rules and permits",
    "competition": "the competition",
}


def _bearing(source: dict) -> str:
    """What the founder says a kept source means for the plan."""
    about = _BEARS_ON.get(source.get("bears_on", ""))
    if not about:
        return ""
    how = {"supports": "You read it as supporting", "against": "You read it as against"}
    return f"{how.get(source.get('stance', ''), 'About')} {about}"


def _map_block(searches: list[dict]) -> list[dict]:
    found = []
    for s in searches:
        for area in s["snapshot"]["areas"]:
            counts = area["profile"]["roles"]
            seen = [
                f"{info['count']} {words}"
                + (
                    f" ({info['to_check']} to check)"
                    if role == "competitors" and info.get("to_check")
                    else ""
                )
                for role, words in (
                    ("competitors", "competitors"),
                    ("substitutes", "indirect competitors"),
                    ("complements", "complementary businesses"),
                    ("demand", "customer sources"),
                    ("suppliers", "suppliers"),
                )
                if (info := counts.get(role))
            ]
            nearest = [c["name"] for c in area["competitors"][:3]]
            detail = (
                f"{s['snapshot']['attribution']}, searched {s['saved_at']:%d %b %Y}."
            )
            if s["outdated"]:
                detail += " Old enough to search again."
            found.append(
                say(
                    f"{area['label']}, within {area['profile']['radius_m']:.0f} m: "
                    f"{', '.join(seen)} on the map."
                    + (
                        f" Nearest competitors: {', '.join(nearest)}."
                        if nearest
                        else ""
                    ),
                    "source",
                    f"{detail} Counts are not demand or footfall.",
                    "location",
                )
            )
    return found


def _support(r: dict) -> dict:
    tested = [
        say(
            f"{e.hypothesis}",
            "user",
            (f"Result: {e.result.rstrip('. ')}." if e.result else "")
            + (f" You judged that this {_LEARNED[e.learned]}." if e.learned else "")
            + (f" Decision: {e.decision}." if e.decision else ""),
        )
        for e in r["plan"].experiments
        if e.status == "finished" and e.result.strip()
    ]
    told = {e.from_task for e in r["plan"].experiments if e.result.strip()}
    worked = [
        say(t.title, "user", t.evidence)
        for t in r["plan"].tasks
        if t.status == "done" and t.id not in told
    ]
    files = [
        say(
            f["description"] or f["filename"],
            "user",
            " · ".join(
                x
                for x in (f["filename"] if f["description"] else "", f["source"])
                if x and x != f["description"]
            ),
            "evidence",
        )
        for f in r["files"]
    ]
    sources = [
        say(
            s["title"],
            "source",
            " · ".join(
                str(x) for x in (s["origin"], s["year"], _bearing(s), s["note"]) if x
            ),
            s["url"],
        )
        for s in r["sources"]
    ]
    level = r["readiness"]
    ready = (
        [
            say(
                f"Evidence supports technology readiness level {level['supported_level']}"
                + (
                    f"; level {level['claimed_level']} is claimed."
                    if level["claimed_level"] > level["supported_level"]
                    else "."
                ),
                "unverified"
                if level["claimed_level"] > level["supported_level"]
                else "user",
                "",
                "readiness",
            )
        ]
        if level and level["claimed_level"]
        else []
    )
    return _section(
        "support",
        "What the evidence says",
        [
            _block(
                "What you have tested",
                tested,
                "No result is recorded yet. Finish a test and write down what it showed.",
                "launch",
            ),
            _block(
                "Work done, result not recorded", worked, "", "launch", optional=True
            ),
            _block(
                "Around your location",
                _map_block(r["searches"]),
                "Search an area and save it to see it here.",
                "location",
                optional=not r["needs_place"],
            ),
            _block(
                "Published sources",
                sources,
                "Keep a publication or patent from Research to list it here.",
                "research",
            ),
            _block("Technology readiness", ready, "", "readiness", optional=True),
            _block(
                "Your files",
                files,
                "Attach quotes, interview notes or test results.",
                "evidence",
            ),
        ],
    )


_LEARNED = {
    "supports": "supports the idea",
    "mixed": "does not settle it",
    "against": "goes against the idea",
}

_SETBACKS = {
    ("price", -0.1): "the price has to be 10% lower",
    ("sales volume", -0.1): "you sell 10% fewer",
    ("variable cost per unit", 0.1): "each sale costs you 10% more",
    ("monthly fixed costs", 0.1): "monthly costs are 10% higher",
}


def _setbacks(finance: dict | None) -> list[dict]:
    """What would hurt the plan most: one figure moved the wrong way at a time."""
    rows = [
        x
        for x in (finance or {}).get("sensitivity") or []
        if (x["parameter"], x["change"]) in _SETBACKS
        and x["difference_from_expected"] < 0
    ]
    found = []
    today = ((finance or {}).get("break_even") or {}).get("units_per_month")
    volume = ((finance or {}).get("words") or {}).get("volume", "sales a month")
    for x in sorted(rows, key=lambda x: x["difference_from_expected"]):
        even = x["break_even_units"]
        found.append(
            say(
                f"If {_SETBACKS[x['parameter'], x['change']]}, you would have "
                f"{rupees_text(-x['difference_from_expected'])} less cash by the end "
                "of the forecast.",
                "calculation",
                f"Covering costs would then take {even:,} {volume}."
                if even and even != today
                else "",
                "finance",
            )
        )
    return found


def _uncertain(r: dict) -> dict:
    untested = [
        say(f"{a['topic']}: {a['value']}", "assumption")
        for a in r["answers"]
        if a["standing"] == "assumption"
    ]
    # The first is written about this venture; the rest are the same for every venture of
    # its kind, and the position below reads the records instead.
    if _written_for_it(r):
        untested += _suggested(
            r.get("assessed"),
            [
                say(text, "suggestion")
                for text in (r["assessment"].get("what_to_check") or [])[:1]
            ],
        )
    risks = [
        say(
            x["description"],
            "user",
            f"Rated {x['rating']} of 25 by you."
            + (f" Plan: {x['mitigation']}" if x["mitigation"] else ""),
        )
        for x in execution.risk_order(r["plan"])
    ]
    return _section(
        "uncertain",
        "What is still uncertain",
        [
            _block(
                "Records that disagree",
                [say(c["text"], "calculation", "", c["tab"]) for c in r["conflicts"]],
                "",
                "",
                optional=True,
            ),
            _block(
                "Needs attention",
                [
                    say(x["text"], "calculation", x["detail"], x["tab"])
                    for x in r["position"]["unresolved"]
                    if x["key"] not in ("conflict", "risk")
                ],
                "",
                "",
                optional=True,
            ),
            _block("Still to be tested", untested, "Nothing is listed.", "launch"),
            _block(
                "What would hurt most",
                _setbacks(r["finance"]),
                "",
                "finance",
                optional=True,
            ),
            _block("Risks", risks, "No risk is recorded.", "launch"),
        ],
    )


_WAYS = {"new": "buying new", "used": "buying used", "rent": "renting"}


def _other_ways(bought: dict | None) -> list[dict]:
    """Priced options that need less money at the start than the chosen one."""
    found = []
    for row in bought["items"] if bought else []:
        chosen = row["chosen"]
        for o in row["options"] if chosen else []:
            if o["kind"] == chosen["kind"] or o["upfront"] >= chosen["upfront"]:
                continue
            monthly = (
                f", then {rupees_text(o['monthly'])} a month" if o["monthly"] else ""
            )
            found.append(
                say(
                    f"{row['name']}: {_WAYS.get(o['kind'], o['kind'])} needs "
                    f"{rupees_text(o['upfront'])} at the start instead of "
                    f"{rupees_text(chosen['upfront'])}{monthly}.",
                    "calculation",
                    f"Over {bought['horizon_months']} months: "
                    f"{rupees_text(o['total_over_horizon'])} against "
                    f"{rupees_text(chosen['total_over_horizon'])}.",
                    "procurement",
                )
            )
    return found


def _fit(finance: dict | None) -> list[dict]:
    fit = (finance or {}).get("fit_to_budget")
    if not fit or not fit["short_by"]:
        return []
    found = [
        say(
            f"Make “{x['name']}” ({rupees_text(x['amount'])}) smaller, used or rented.",
            "suggestion",
            "One of the largest set-up costs. Get a price first; no saving is assumed.",
            "procurement" if x["from_procurement"] else "finance",
        )
        for x in fit["reduce_first"]
    ]
    found += [
        say(
            f"{x['action']}: saves {rupees_text(x['saves'])}.",
            "calculation",
            "Last resort: this leaves less room for a bad month."
            if x["reduces_safety_margin"]
            else "",
            "finance",
        )
        for x in fit["steps"]
    ]
    if fit["still_short_by"]:
        found.append(
            say(
                f"After all of these, {rupees_text(fit['still_short_by'])} is still "
                "missing.",
                "calculation",
                "",
                "finance",
            )
        )
    return found


def _takes(r: dict) -> dict:
    finance, bought = r["finance"], r["procurement"]
    money = []
    if finance:
        c = finance["capital"]
        money.append(
            say(
                f"{rupees_text(c['total'])} is needed"
                + (" so far" if c["provisional"] else "")
                + f": {rupees_text(c['one_time_costs'])} to "
                f"set up, {rupees_text(c['working_capital'])} working capital and "
                f"{rupees_text(c['emergency_reserve'])} kept in reserve.",
                "calculation",
                "Provisional: some costs are not entered, so the real amount is higher."
                if c["provisional"]
                else "",
            )
        )
        gap = c["surplus_or_shortfall"]
        money.append(
            say(f"{rupees_text(c['available'])} is available.", "user")
            if c["available"] is not None
            else say("Funding not yet confirmed.", "unknown")
        )
        if c["available"] is not None:
            money.append(
                say(
                    f"{rupees_text(-gap)} still has to be found."
                    if gap < 0
                    else f"{rupees_text(gap)} is left over.",
                    "calculation",
                )
            )
        if finance["missing_inputs"]:
            money.append(
                say(
                    f"Still missing: {', '.join(finance['missing_inputs'])}.", "unknown"
                )
            )
    budget = [
        say(f"Spending limit you set: {a['value']}.", "user")
        for a in r["answers"]
        if a["topic"] == "Startup budget" and a["value"] and _have(r) is None
    ]
    buying = []
    for row in bought["items"] if bought else []:
        chosen = row["chosen"]
        name = f"{row['name']} × {row['quantity']:g}"
        if not chosen:
            buying.append(say(f"{name}: no price yet", "unknown"))
            continue
        price = " and ".join(
            x
            for x in (
                rupees_text(chosen["upfront"]) if chosen["upfront"] else "",
                f"{rupees_text(chosen['monthly'])} a month"
                if chosen["monthly"]
                else "",
            )
            if x
        )
        quoted = chosen["source"] == "quote"
        buying.append(
            say(
                f"{name}: {price or rupees_text(0)}",
                "user",
                " · ".join(
                    x
                    for x in (
                        "Supplier quote" if quoted else "Your estimate",
                        chosen["supplier"],
                        "" if row["essential"] else "optional",
                        "for one product, as designed"
                        if for_one_unit(row["specification"])
                        else "",
                    )
                    if x
                ),
            )
        )
    return _section(
        "takes",
        "What it takes",
        [
            _block("Money", money + budget, "No finance plan is saved yet.", "finance"),
            _block(
                "Things to buy or rent",
                buying,
                "Nothing is listed yet.",
                "procurement",
                optional=not r["needs_buying"],
            ),
            _block("If money is short", _fit(finance), "", "finance", optional=True),
            _block(
                "Cheaper at the start",
                _other_ways(bought),
                "",
                "procurement",
                optional=True,
            ),
        ],
    )


def _next(r: dict) -> dict:
    plan, summary = r["plan"], r["summary"]
    now = r["position"]["next"]
    steps = [
        say(
            now["title"],
            "suggestion",
            f"{now['why']} Done when: {now['done_when']}",
            now["tab"],
        )
    ]
    steps += [
        say(
            t["title"],
            "user",
            f"Due {_day(t['due'])}" if t["due"] else "Started",
            "launch",
        )
        for t in summary["this_week"][:5]
        if t["title"] not in now["title"]
    ]
    held = [
        say(x["title"], "user", x["reason"].capitalize() + ".", "launch")
        for x in [*summary["blocked"], *summary["waiting"]]
    ]
    decided = [
        say(d.decision, "user", " ".join(x for x in (f"{_day(d.on)}.", d.reason) if x))
        for d in sorted(plan.decisions, key=lambda d: d.on, reverse=True)
    ]
    return _section(
        "next",
        "What happens next",
        [
            _block("Do next", steps, "No dated task is due this week.", "launch"),
            _block(
                "What to learn",
                _suggested(
                    r["ideas"].get("written"),
                    [
                        say(
                            x["topic"],
                            "suggestion",
                            f"{x['why'].rstrip('. ')}. How: {x['how']}",
                        )
                        for x in r["ideas"]["to_learn"]
                    ],
                ),
                "",
                "",
                optional=True,
            ),
            _block("Held up", held, "", "launch", optional=True),
            _block(
                "Other ways to go about it",
                r["position"]["alternatives"],
                "",
                "",
                optional=True,
            ),
            _block("Decisions made", decided, "", "launch", optional=True),
        ],
    )


def _roadmap(plan) -> list[dict]:
    """Tasks under their milestone, in date order, each with what it waits for."""
    titles = {t.id: t.title for t in plan.tasks}
    rank = {"high": 0, "medium": 1, "low": 2}

    def tasks(milestone: str | None) -> list[dict]:
        found = [t for t in plan.tasks if t.milestone == milestone]
        found.sort(key=lambda t: (str(t.due or "9999"), rank.get(t.priority, 1)))
        return [
            {
                "title": t.title,
                "priority": t.priority,
                "status": t.status,
                "due": str(t.due) if t.due else "",
                "after": [titles[d] for d in t.depends_on if d in titles],
            }
            for t in found
        ]

    stages = [
        {"title": m.title, "due": str(m.due) if m.due else "", "tasks": tasks(m.id)}
        for m in sorted(plan.milestones, key=lambda m: str(m.due or "9999"))
    ]
    if loose := tasks(None):
        stages.append({"title": "", "due": "", "tasks": loose})
    return stages


# Each slide: title, the founder's own pitch section, and the blocks its other lines come from.
_SLIDES = (
    ("The problem", "problem", ("What customers liked",)),
    ("The solution", "solution", ("Designs",)),
    ("Who it is for", "target_market", ("Who it is for",)),
    ("Why choose it", "differentiation", ("Possible advantages",)),
    ("How it makes money", "business_model", ("What a sale leaves",)),
    ("What the evidence shows", "evidence", ()),
    ("Progress so far", "progress", ("Decisions made",)),
    ("Risks and what we do about them", "", ()),
    ("What it costs", "financial_assumptions", ("Money",)),
    ("What happens next", "", ()),
    ("Team", "team", ()),
)


def _deck(sections: list[dict], r: dict) -> list[dict]:
    """Slides made from the document's own statements, so the two cannot disagree. What
    the founder wrote in the Launch plan's pitch leads its slide."""
    blocks = {b["title"]: b["statements"] for s in sections for b in s["blocks"]}
    where, plan = r["position"], r["plan"]
    demand = where["demand"]
    own = {
        "What the evidence shows": [
            say(demand["title"] + ".", "calculation"),
            *demand["found"][:2],
            say(demand["does_not_show"], "calculation"),
        ],
        "Risks and what we do about them": [
            say(
                x["description"],
                "user",
                x["mitigation"] or "No plan for this is recorded yet.",
            )
            for x in execution.risk_order(plan)[:4]
        ],
        "What happens next": [
            say(
                where["next"]["title"],
                "calculation",
                f"Done when: {where['next']['done_when']}",
            )
        ],
    }
    slides = []
    for title, key, sources in _SLIDES:
        written = (plan.pitch.get(key) or "").strip()
        lines = [say(written, "user")] if written else []
        lines += own.get(title, [])
        # A pitch is about the venture as it is now: older advice stays in the Blueprint.
        lines += [
            x
            for name in sources
            for x in blocks.get(name, [])[:2]
            if "before your latest changes" not in x["detail"]
        ]
        said = {x["text"].strip().lower(): x for x in reversed(lines)}
        lines = [x for x in lines if said[x["text"].strip().lower()] is x]
        slides.append({"title": title, "lines": lines, "written": bool(written)})
    # The money needed is not a request. Only the founder can say they are asking for some.
    if ask := (plan.pitch.get("funding_ask") or "").strip():
        slides.append(
            {
                "title": "What we are asking for",
                "lines": [say(ask, "user")],
                "written": True,
            }
        )
    return slides


def assemble(records: dict) -> dict:
    """The whole document. `records` is what app.services.blueprint gathered."""
    finance, plan = records["finance"], records["plan"]
    done = sum(t.status == "done" for t in plan.tasks)
    figures = None
    if finance:
        even = finance.get("break_even") or {}
        figures = {
            **finance["capital"],
            "break_even_units": even.get("units_per_month"),
            "volume": finance["words"]["volume"],
        }
    sections = [
        _building(records),
        _worth(records),
        _support(records),
        _uncertain(records),
        _takes(records),
        _next(records),
    ]
    return {
        "name": records["name"],
        "description": records["description"],
        "kind": records["kind"],
        "stage": next(
            (a["value"] for a in records["answers"] if a["topic"] == "Stage"), ""
        ),
        "figures": figures,
        "tasks": {"done": done, "total": len(plan.tasks)},
        "milestones": records["summary"]["milestones"],
        "sections": sections,
        "roadmap": _roadmap(plan),
        "deck": _deck(sections, records),
        "position": records["position"],
        "studios": [d["studio"] for d in records["designs"]],
    }


def tally(document: dict) -> dict[str, int]:
    """How many statements rest on each basis, so a reader sees how much is still assumed."""
    counts: dict[str, int] = {}
    for section in document["sections"]:
        for block in section["blocks"]:
            for s in block["statements"]:
                counts[s["basis"]] = counts.get(s["basis"], 0) + 1
    return counts


__all__ = ["Basis", "assemble", "say", "tally"]
