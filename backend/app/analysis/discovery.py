"""What the seven discovery answers mean for the rest of the platform.

Everything here is a fixed rule over the founder's own answers. An undecided answer stays
undecided: it is listed as open, never turned into a requirement or an amount."""

import re

from app.schemas.discovery import Budget, Discovery

TYPES = {
    "physical_business": "a physical business",
    "physical_product": "a physical product",
    "digital_product": "a digital product or software",
    "service": "a service-based business",
    "marketplace": "a marketplace or platform",
    "research": "a research or deep-tech venture",
}
STAGES = {
    "exploring": "exploring possible ideas",
    "idea": "has an idea",
    "validating": "validating the idea",
    "building": "building a prototype or first version",
    "launching": "preparing to launch",
    "operating": "already operating",
    "expanding": "expanding an existing business",
}
CUSTOMERS = {
    "consumers": "individual consumers",
    "businesses": "businesses and professionals",
    "education": "students and educational institutions",
    "government": "government or public institutions",
    "communities": "communities and nonprofit organizations",
    "multiple": "several customer groups",
}
OPERATING = {
    "online": "entirely online",
    "premises": "from physical premises",
    "mobile": "mobile or at the customer's site",
    "manufacturing": "by manufacturing or production",
    "hybrid": "both online and from a physical place",
    "partners": "through partners or distributors",
}
LOCATION_NEEDS = {
    "in_mind": "has a location in mind",
    "comparing": "is comparing several locations",
    "find": "wants help finding a suitable location",
    "flexible": "is flexible about the location",
}
COVERAGE = {
    "local": "local or regional",
    "nationwide": "nationwide",
    "international": "international",
}
RESOURCES = {
    "savings": "personal savings or committed funding",
    "team": "a team or co-founders",
    "equipment": "equipment or infrastructure",
    "technology": "existing technology or a prototype",
    "investors": "contact with investors or funding partners (no funding is secured by this)",
    "expertise": "industry knowledge or connections",
    "nothing": "nothing yet",
}
PRIORITIES = {
    "find_idea": "find or refine a viable idea",
    "understand_market": "understand customers and competitors",
    "evaluate_costs": "evaluate costs and feasibility",
    "design": "design a product or business space",
    "build": "build a prototype or software",
    "find_partners": "find suppliers, partners or funding",
    "launch": "prepare a launch strategy",
    "grow": "grow an existing venture",
}
GOALS = {
    "side_business": "a sustainable side business",
    "full_time": "an independent full-time business",
    "scalable": "a scalable startup",
    "research_led": "a research-led innovation",
    "impact": "social or environmental impact",
    "multi_market": "expansion into multiple markets",
    "explore": "explore opportunities before deciding",
}

# The codes the analysis pipeline already understands.
_LEGACY_TYPE = {
    "physical_business": "physical_local",
    "physical_product": "physical_product",
    "digital_product": "digital_product",
    "service": "service",
    "marketplace": "marketplace",
}
_LEGACY_STAGE = {
    "exploring": "Just an idea",
    "idea": "Just an idea",
    "validating": "Validating",
    "building": "Building",
    "launching": "Building",
    "operating": "Early customers",
    "expanding": "Growing",
}
_LEGACY_REACH = {
    "local": "My city",
    "nationwide": "Anywhere in India",
    "international": "Online / worldwide",
}
_LEGACY_CONSTRAINT = {
    "find_idea": "need_planning_help",
    "understand_market": "need_customers",
    "evaluate_costs": "limited_money",
    "launch": "dont_know_how_to_start",
    "grow": "improve_existing",
}


def _words(codes: list[str], names: dict[str, str], other: str) -> str:
    named = [names[c] for c in codes if c in names]
    if "other" in codes and other.strip():
        named.append(other.strip())
    return ", ".join(named)


def _money(amount: float, currency: str) -> str:
    if currency != "INR":
        return f"{currency} {amount:,.0f}"
    for unit, size in (("crore", 1e7), ("lakh", 1e5)):
        if amount >= size:
            return f"₹{amount / size:g} {unit}"
    return f"₹{amount:,.0f}"


def budget_text(budget: Budget | None) -> str:
    """The budget answer in words, or "" while it is undecided."""
    if budget is None or budget.kind == "unsure":
        return ""
    if budget.kind == "none":
        return "no initial budget; exploring free options"
    if budget.kind == "flexible":
        return "flexible, depending on what the plan turns out to need"
    if budget.kind == "amount":
        return _money(budget.minimum, budget.currency)
    if budget.maximum is None:
        return f"above {_money(budget.minimum, budget.currency)}"
    if not budget.minimum:
        return f"under {_money(budget.maximum, budget.currency)}"
    return " to ".join(
        _money(x, budget.currency) for x in (budget.minimum, budget.maximum)
    )


def stated_budget(market_evidence: dict | None) -> dict:
    """What the founder said about money: `text` in words and the `low` and `high` ends of the
    spending limit. `available` is money they said they have, which a budget answer never is."""
    found = market_evidence or {}
    nothing = {"text": None, "low": None, "high": None, "available": None}
    if (found.get("discovery") or {}).get("budget"):
        budget = Budget.model_validate(found["discovery"]["budget"])
        free = budget.kind == "none"
        return {
            **nothing,
            "text": budget_text(budget) or None,
            "low": 0.0 if free else budget.minimum,
            "high": 0.0 if free else budget.maximum,
        }
    amount = None if found.get("discovery") else found.get("available_capital_amount")
    if amount is None:
        return nothing
    text = _money(amount, found.get("available_capital_currency") or "INR")
    return {"text": text, "low": amount, "high": amount, "available": amount}


def place_in_words(geography: str | None) -> str | None:
    """The stored reach as it reads inside a sentence: "in your city", never "in My city"."""
    if not geography:
        return None
    return re.sub(r"^My (?=city|neighbourhood)", "your ", geography)


def venture_types(d: Discovery) -> list[str]:
    if d.venture_type == "combination":
        return list(d.venture_types)
    return [d.venture_type] if d.venture_type in TYPES else []


def _place(d: Discovery) -> str:
    return "; ".join(p.label for p in d.locations)


def _reach(d: Discovery) -> str:
    if d.coverage == "specific":
        return d.coverage_other.strip()
    return COVERAGE.get(d.coverage or "", "")


def answers(d: Discovery) -> list[dict]:
    """Each answer in words with its standing: `confirmed` is something the founder knows about
    themselves, `assumption` something about other people that still has to be tested,
    `preference` something they want, `open` something they have not decided."""
    kinds = [TYPES[t] for t in venture_types(d)] or [d.venture_type_other.strip()]
    rows = [
        ("What it is", ", ".join(k for k in kinds if k), "confirmed", True),
        ("Stage", STAGES.get(d.stage or "", ""), "confirmed", True),
        (
            "Customers",
            _words(d.customers, CUSTOMERS, d.customers_other),
            "confirmed" if d.stage in ("operating", "expanding") else "assumption",
            True,
        ),
        (
            "How it operates",
            _words(d.operating, OPERATING, d.operating_other),
            "confirmed",
            True,
        ),
        (
            "Location",
            _place(d) or LOCATION_NEEDS.get(d.location_need or "", ""),
            "confirmed" if d.location_need == "in_mind" else "preference",
            needs_place(d),
        ),
        (
            "Market reach",
            _reach(d),
            "preference",
            d.coverage is not None or "online" in d.operating,
        ),
        ("Startup budget", budget_text(d.budget), "preference", True),
        (
            "Resources",
            _words(d.resources, RESOURCES, d.resources_other),
            "confirmed",
            True,
        ),
        (
            "Priorities",
            _words(d.priorities, PRIORITIES, d.priorities_other),
            "preference",
            True,
        ),
        ("Aim", _words(d.goals, GOALS, d.goals_other), "preference", True),
    ]
    return [
        {
            "topic": topic,
            "value": value,
            "standing": standing if value else "open",
        }
        for topic, value, standing, asked in rows
        if asked
    ]


def needs_place(d: Discovery) -> bool:
    return bool({"premises", "hybrid", "manufacturing"} & set(d.operating)) or (
        d.location_need is not None
    )


def evidence(d: Discovery) -> dict:
    """The analysis pipeline's own fields, filled from the answers. Undecided ones stay None."""
    types = venture_types(d)
    place = _place(d) if d.location_need in ("in_mind", "comparing") else ""
    return {
        "founder_declared_business_type": _LEGACY_TYPE.get(types[0])
        if len(types) == 1
        else None,
        "startup_stage": _LEGACY_STAGE.get(d.stage or ""),
        "customer_type": _words(d.customers, CUSTOMERS, d.customers_other)[:200]
        or None,
        "geography": (place or _LEGACY_REACH.get(d.coverage or "") or _reach(d))[:200]
        or None,
        "location_status": LOCATION_NEEDS.get(d.location_need or ""),
        # A budget is what the founder means to spend, never proof of money in hand.
        "available_capital_amount": None,
        "available_capital_currency": d.budget.currency if d.budget else "INR",
        "key_constraint": next(
            (_LEGACY_CONSTRAINT[p] for p in d.priorities if p in _LEGACY_CONSTRAINT),
            None,
        ),
        "team_setup": "Small team" if "team" in d.resources else None,
    }


def facts(d: Discovery) -> dict[str, str]:
    """What the venture's memory should hold: only what the founder actually decided."""
    said = {a["topic"]: a["value"] for a in answers(d) if a["standing"] != "open"}
    found = {
        "business_type": said.get("What it is"),
        "stage": said.get("Stage"),
        "target_customers": said.get("Customers"),
        "operating_model": said.get("How it operates"),
        "location": d.locations[0].label
        if d.locations and d.location_need == "in_mind"
        else None,
        "market_reach": said.get("Market reach"),
        "resources": said.get("Resources"),
        "priorities": said.get("Priorities"),
        "objective": said.get("Aim"),
    }
    budget = d.budget
    if budget and budget.kind == "amount" and budget.currency == "INR":
        found["budget_inr"] = f"{budget.minimum:.0f}"
    elif said.get("Startup budget"):
        found["startup_budget"] = said["Startup budget"]
    return {key: value for key, value in found.items() if value}


def merge_needs(d: Discovery | None, read: dict | None) -> dict | None:
    """What the venture needs: the founder's answers added to what its description implies.

    The answers win. None means neither says anything, so nothing is recommended or left out."""
    types = set(venture_types(d)) if d else set()
    operating = set(d.operating) - {"unsure", "other"} if d else set()
    if read is None and not types and not operating:
        return None
    made = bool("physical_product" in types or "manufacturing" in operating)
    place = bool("physical_business" in types or {"premises", "hybrid"} & operating)
    said = {
        "location": place or bool({"mobile", "manufacturing"} & operating),
        "space": place or "manufacturing" in operating,
        "product": made,
        "software": bool({"digital_product", "marketplace"} & types),
        "procurement": made or place,
    }
    needs = {k: v or bool(read and read[k]) for k, v in said.items()}
    if "online" in operating:
        needs["space"] = "manufacturing" in operating
        needs["location"] = "manufacturing" in operating or "mobile" in operating
    if d and d.location_need in ("in_mind", "comparing", "find"):
        needs["location"] = True
    return needs
