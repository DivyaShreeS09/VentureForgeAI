"""Compose a founder business plan from existing evidence and calculated outputs."""

from __future__ import annotations

import re

from app.analysis.discovery import place_in_words, stated_budget
from app.analysis.finance import (
    build_revenue_formula,
)
from app.analysis.founder_stage import (
    founder_stage_label,
    founder_stage_next_label,
    is_established_stage,
    normalize_founder_stage,
)

# v2 (2026-12): budget splits, equipment lists, checklists and roadmaps are no longer generated
# from fixed tables. Money figures come from the person's own Finance and Procurement documents
# (applied when the analysis is read, see services/planning.apply_documents); steps come from what
# they said they need and from gaps in those documents. v1 analyses are stored as they were made.
BUSINESS_PLAN_VERSION = "v2"

_ALLOCATION_PENDING = (
    "No budget breakdown yet. This plan does not guess how a budget splits for a kind of "
    "business: add your costs in the Finance workspace and your equipment and quotes in "
    "the tab beside it, and the figures here are built from those."
)
_FEASIBILITY_PENDING = (
    "Whether the money you have is enough depends on your own costs, which this plan does not "
    "guess. Add them in the Finance workspace to see what you need against what you have."
)
_BREAK_EVEN_PENDING = (
    "Break-even needs your price, your cost per sale and your fixed monthly costs. Enter them "
    "in the Finance workspace; it is calculated from those figures only."
)
_COMPLIANCE_NOTE = (
    "Licences, registrations and taxes depend on your business, location and structure. "
    "Confirm them with the official body or a professional; none are listed here because none "
    "were looked up."
)


_PRODUCT_SUBTYPE_KEYWORDS: dict[str, frozenset[str]] = {
    "juice": frozenset(
        {
            "juice",
            "smoothie",
            "shake",
            "fresh juice",
            "juice bar",
            "juice shop",
            "juice stall",
            "juice corner",
            "juice center",
        }
    ),
    "bakery": frozenset(
        {"bakery", "baking", "cake", "pastry", "bread", "cookies", "baked goods"}
    ),
    "salon": frozenset(
        {
            "salon",
            "haircut",
            "hairdressing",
            "grooming",
            "spa",
            "barber",
            "beauty parlour",
            "beauty parlor",
            "nail",
        }
    ),
    "cafe": frozenset({"cafe", "café", "coffee", "tea stall", "chai", "coffee shop"}),
    # These two were previously only reachable via the generic
    # "Tools / equipment" / "The specific tools/equipment your service requires" placeholder text
    # on the `service` track — exactly the "keyword replacement masquerading as personalization"
    # pattern this pass targets. Checked after the food subtypes above so a compound description
    # ("juice and tutoring") still resolves to the food subtype first.
    "tutoring": frozenset(
        {
            "tutoring",
            "tuition",
            "tutor",
            "coaching classes",
            "exam prep",
            "test prep",
            "home tuition",
        }
    ),
    "repair": frozenset(
        {
            "repair",
            "handyman",
            "repairs",
            "appliance repair",
            "phone repair",
            "maintenance service",
        }
    ),
}


def _detect_product_subtype(description: str | None) -> str | None:
    if not description:
        return None
    text = description.lower()
    for subtype, keywords in _PRODUCT_SUBTYPE_KEYWORDS.items():
        if any(re.search(rf"\b{re.escape(k)}s?\b", text) for k in keywords):
            return subtype
    return None


_ESTABLISHED_STAGES = ("revenue", "seed", "series_a")


# "Early customers" has its own bucket: such a founder is short of new customers, not of
# repeat ones, and must not get the "growing" advice about referrals and churn.
def _stage_bucket(stage_key: str | None, is_established: bool) -> str:
    if stage_key == "early_customers":
        return "early_customers"
    if stage_key == "building":
        return "building"
    return "established" if is_established else "new"


_RISK_CATEGORIES_EXCLUDED_ALWAYS = {"execution_team"}
_RISK_CATEGORIES_DIGITAL_ONLY = {"technical"}
_SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}


def _build_risks(risk_assessment: list[dict], track: str) -> list[dict]:
    applicable = [
        r
        for r in risk_assessment
        if r.get("category") not in _RISK_CATEGORIES_EXCLUDED_ALWAYS
        and (
            track == "digital" or r.get("category") not in _RISK_CATEGORIES_DIGITAL_ONLY
        )
    ]
    # Real bug found live: a dimension the founder has strongly confirmed (severity "low", see
    # app.analysis.planning.risks) was still surfacing as the #1 risk for an established, revenue-
    # generating business whenever nothing else reached "high" — the old high-vs-everything-else
    # split fell back to definition order, not actual evidence order. Rank by real severity instead,
    # and only fall back to an already-resolved ("low") item when literally nothing else is left.
    non_resolved = [r for r in applicable if r.get("severity") != "low"]
    source = sorted(
        non_resolved or applicable,
        key=lambda r: _SEVERITY_RANK.get(r.get("severity"), 1),
    )
    return [
        {
            "risk": r.get("title", ""),
            "why_it_matters": (r.get("evidence_basis") or [""])[0],
            "what_you_can_do_now": r.get("mitigation", ""),
        }
        for r in source[:4]
    ]


def _build_evidence_summary(risk_assessment: list[dict], track: str) -> dict:
    """Build evidence summary."""
    applicable = [
        r
        for r in risk_assessment
        if r.get("category") not in _RISK_CATEGORIES_EXCLUDED_ALWAYS
        and (
            track == "digital" or r.get("category") not in _RISK_CATEGORIES_DIGITAL_ONLY
        )
    ]
    confirmed = [r for r in applicable if r.get("severity") == "low"]
    non_resolved = [r for r in applicable if r.get("severity") != "low"]
    assumed = sorted(
        non_resolved, key=lambda r: _SEVERITY_RANK.get(r.get("severity"), 1)
    )[:1]
    return {
        # `evidence_basis[0]` (not `title`) for confirmed items: `title` is always phrased as the
        # risk itself ("You haven't confirmed this problem is real yet"), which reads exactly
        # backwards under a "what's already confirmed" heading even when severity is "low" — the
        # positive framing already exists in `evidence_basis[0]` for a resolved dimension (see
        # app.analysis.planning.risks' `resolved` branch).
        "confirmed_facts": [
            (r.get("evidence_basis") or [""])[0] for r in confirmed[:3]
        ],
        "key_assumptions": [r.get("title", "") for r in assumed[:3]],
    }


_STRATEGIC_QUESTION_BY_TRACK: dict[str, dict[str, str]] = {
    "physical_local": {
        "new": "Will enough people actually pay for this at this location, at a price that covers your real daily costs — before you commit to a full build-out?",
        "established": "What's actually limiting repeat visits, average spend, or capacity right now — and which one, if fixed first, unlocks the most growth?",
        "early_customers": "You have some real customers now — what's actually stopping you from repeatably winning new ones, and what's the fastest way to find out?",
        "building": "You've already set this up — will a small real trial group actually pay and come back, before you open to everyone?",
    },
    "ecommerce": {
        "new": "Will real strangers pay your target price for this catalog — proven with real orders, not likes — before you commit to deeper inventory?",
        "established": "Which channel or product is actually driving profitable repeat orders right now, and what's the cheapest way to get more of exactly that?",
        "early_customers": "You have some real orders now — what's actually stopping you from repeatably winning new customers (not just repeat ones), and what's the fastest way to find out?",
        "building": "You've already got a listing/store set up — will real test orders actually go through cleanly and would those customers order again?",
    },
    "service": {
        "new": "Will a real client pay your target rate for this service, delivered end-to-end — proven once, not assumed?",
        "established": "What's actually limiting referrals, repeat engagements, or your effective rate right now — and which one matters most to fix first?",
        "early_customers": "You have some real clients now — what's actually stopping you from repeatably winning new ones, and what's the fastest way to find out?",
        "building": "You've already delivered this once — does it hold up across a few more real clients, and would they book you again at your real rate?",
    },
    "digital": {
        "new": "Will real users adopt and keep using the smallest working version of this — proven by actual repeat usage, not stated interest?",
        "established": "What's actually limiting retention or paid conversion right now, and what's the fastest way to learn which lever moves it?",
        "early_customers": "You have some real users now — what's actually stopping you from repeatably winning new ones, and what's the fastest way to find out?",
        "building": "You've already built a first version — does it actually work well enough that real users would come back to it on their own?",
    },
    "general": {
        "new": "Will real people actually pay for this, proven with a small real test, before you commit more time or money?",
        "established": "What's actually limiting growth or repeat business right now, and which fix would matter most?",
        "early_customers": "You have some real customers now — what's actually stopping you from repeatably winning new ones, and what's the fastest way to find out?",
        "building": "You've already built a first version of this — does it actually work well enough for real people to want to use or buy it again?",
    },
}


def _build_strategic_question(track: str, bucket: str) -> str:
    by_track = _STRATEGIC_QUESTION_BY_TRACK.get(
        track, _STRATEGIC_QUESTION_BY_TRACK["general"]
    )
    return by_track.get(bucket, by_track["established"])


_BOTTLENECK_LABELS: dict[str, str] = {
    "demand": "Proving enough people actually want this (demand)",
    "product": "Making the first version actually work well (product)",
    "acquisition": "Finding and winning new customers repeatably (acquisition)",
    "retention": "Getting customers to come back (retention)",
    "capacity": "Serving more demand than you currently can (capacity)",
    "operations": "Running what you already have more efficiently (operations)",
    "unit_economics": "Making sure each sale actually makes money (unit economics)",
    "capital": "Having enough cash to take on more volume (capital)",
    "differentiation": "Giving customers a clear reason to choose you (differentiation)",
    "regulatory": "Meeting the licenses/rules this business needs to legally operate (regulatory)",
}

_GROWING_BOTTLENECK_BY_ARCHETYPE: dict[str, str] = {
    "restaurant_food_beverage": "capacity",
    "healthcare_service": "capacity",
    "logistics_delivery": "operations",
    "manufacturing_hardware": "unit_economics",
    "retail_ecommerce": "retention",
    "software_saas": "retention",
    "marketplace": "retention",
    "education": "retention",
    "professional_service": "acquisition",
}

_GROWING_BOTTLENECK_BY_TRACK: dict[str, str] = {
    "physical_local": "capacity",
    "ecommerce": "retention",
    "service": "acquisition",
    "digital": "retention",
    "general": "operations",
}


def _build_strategic_bottleneck(
    track: str, archetype_name: str | None, stage_key: str | None
) -> dict:
    if stage_key in ("idea", "validating", None):
        key = "demand"
    elif stage_key == "building":
        key = "product"
    elif stage_key == "early_customers":
        key = "acquisition"
    else:  # "growing" or any other established-sounding value
        key = _GROWING_BOTTLENECK_BY_ARCHETYPE.get(
            archetype_name or ""
        ) or _GROWING_BOTTLENECK_BY_TRACK.get(track, "operations")
    return {"key": key, "label": _BOTTLENECK_LABELS[key]}


def strategic_question_for(
    business_archetype: dict | None, market_evidence: dict | None
) -> str:
    """Public wrapper so app.analysis.mentor_reviewer (which runs earlier in the graph than
    `business_plan_node` — see orchestrator.py's edge order — and so cannot read `state["business_plan"]`
    yet) can send the model the exact same strategic question the founder-facing plan will show,
    computed from the same track+stage signals, rather than duplicating the derivation table."""
    market_evidence = market_evidence or {}
    track = (business_archetype or {}).get("question_track") or "general"
    stage_key = normalize_founder_stage(market_evidence.get("startup_stage"))
    is_established = is_established_stage(market_evidence.get("startup_stage"))
    return _build_strategic_question(track, _stage_bucket(stage_key, is_established))


# The founder's answer to "what do you need help with most?" in plain English. Every AI
# prompt and the deterministic plan read it from here, so their priorities cannot
# disagree.
_KEY_CONSTRAINT_LABELS: dict[str, str] = {
    "need_customers": "Finding new customers",
    "limited_money": "Managing with a limited budget",
    "dont_know_how_to_start": "Knowing how to start",
    "need_planning_help": "Understanding whether the idea can work at all",
    "improve_existing": "Growing what's already working",
}


def founder_priority_label(key_constraint: str | None) -> str | None:
    """Returns a plain-English label for the founder's stated main goal, or `None` when they
    didn't answer (or said "I'm not sure") — never guessed."""
    if not key_constraint:
        return None
    return _KEY_CONSTRAINT_LABELS.get(key_constraint)


_WHY_THIS_COULD_WORK_BY_TRACK: dict[str, list[str]] = {
    "physical_local": [
        "A location with steady passing traffic can provide a built-in, recurring pool of potential customers.",
        "A physical business can often be tested at small scale — a pop-up, a short let, or a limited offering — before committing to a full build-out.",
        "What people use regularly tends to bring them back if location, pricing, and quality line up.",
    ],
    "ecommerce": [
        "Online sales let you reach customers beyond a single physical location from day one.",
        "A small initial product run can validate demand before you commit to larger inventory.",
        "Good products with clear photos and honest pricing can build repeat buyers without a physical storefront.",
    ],
    "service": [
        "Service businesses can typically start with very low upfront cost — your time and skill are the main inputs.",
        "One well-delivered engagement can lead directly to referrals, which are often the cheapest way to grow.",
        "You can usually test and price a service with a single real client before committing to it broadly.",
    ],
    "digital": [
        "Software can reach and serve many users without the physical constraints a local business has.",
        "A minimum version can be tested with real users cheaply before investing heavily in development.",
        "If the problem is real and specific, even a small, focused product can build a loyal early user base.",
    ],
    "general": [
        "Starting small and testing with real customers is usually the lowest-risk way to learn if this works.",
        "A clear, specific offering is easier to test and improve than a broad, unfocused one.",
        "Early feedback from real people is worth more at this stage than a polished plan.",
    ],
}

_WHAT_TO_CHECK_BY_TRACK: dict[str, list[str]] = {
    "physical_local": [
        "Customer flow — check how many people actually pass your intended location during your planned operating hours.",
        "Budget fit — work out whether your available budget covers the smallest viable setup, not the full version.",
        "Pricing and margin — check whether your planned selling price actually covers your materials and daily running costs.",
        "Time management — decide whether you can realistically run this yourself at your available hours, or need help.",
    ],
    "ecommerce": [
        "Demand — confirm real people will actually order at your target price before buying inventory.",
        "Sourcing reliability — check that your supplier can deliver consistent quality and lead times at your expected volume.",
        "Shipping and packaging cost — these often get underestimated and eat directly into your margin.",
        "Budget fit — work out whether your available budget covers a first real inventory run plus marketing.",
    ],
    "service": [
        "Willingness to pay — confirm a real prospective client will pay your target rate, not just express interest.",
        "Time capacity — decide how many clients you can realistically serve at your available hours.",
        "Licensing or certification — check whether your specific service has any local requirement you haven't looked into yet.",
        "Budget fit — work out whether your available budget covers your tools/certifications plus enough runway to find clients.",
    ],
    "digital": [
        "Technical feasibility — confirm you (or someone you can access) can actually build the first version within budget.",
        "Real user demand — confirm this solves a problem people already try to solve some other way today.",
        "Time and budget limits — be honest about whether your available time/budget covers building and testing a first version.",
        "Willingness to pay — if you plan to charge, check that target users would actually pay, not just use it for free.",
    ],
    "general": [
        "Demand — confirm real people want this before committing significant time or money.",
        "Budget fit — work out whether your available budget covers a small, real first test.",
        "Time capacity — decide how much time you can realistically commit given your other constraints.",
        "Competition — check who else is already solving this, and what would make someone choose you.",
    ],
}

_WHAT_TO_CHECK_ESTABLISHED_BY_TRACK: dict[str, list[str]] = {
    "physical_local": [
        "Repeat-visit rate — check how many of your customers are actually returning, not just new walk-ins.",
        "Peak-hour capacity — check whether your busiest periods are turning customers away or slowing service.",
        "Margin per item — check whether your best-selling item is also your most profitable one.",
        "Why customers pick you (differentiation) — check what makes a customer choose you over the next-closest alternative.",
    ],
    "ecommerce": [
        "Repeat-purchase rate — check how many buyers order a second time, and why the rest don't.",
        "Best-performing product/channel — check which combination actually drives most of your revenue today.",
        "Return/refund rate — check whether returns are quietly eating into your real margin.",
        "Why customers pick you (differentiation) — check what makes a buyer choose you over the next-closest alternative.",
    ],
    "service": [
        "Referral rate — check how many new clients are coming from existing-client referrals versus cold outreach.",
        "Profitability by client type — check which kind of client is actually most worth your time.",
        "Repeat-engagement rate — check how many clients come back for further work.",
        "Why clients pick you (differentiation) — check what makes a client choose you over the next-closest alternative.",
    ],
    "digital": [
        "Customers coming back (retention) — check what fraction of users are still active after their first week/month, not just signups.",
        "Reaching the 'aha' moment (activation) — check whether new users actually reach the core value moment, not just create an account.",
        "Paid conversion — check what fraction of active users would actually pay, if you don't already charge.",
        "Why users pick you (differentiation) — check what makes a user choose you over the next-closest alternative.",
    ],
    "general": [
        "Repeat-business rate — check how many customers come back, and why the rest don't.",
        "Profitability — check which part of what you do is actually most worth your time.",
        "Capacity — check whether you can currently serve more demand than you're getting.",
        "Why customers pick you (differentiation) — check what makes a customer choose you over the next-closest alternative.",
    ],
}


def _build_why_this_could_work(track: str) -> list[dict]:
    items = _WHY_THIS_COULD_WORK_BY_TRACK.get(
        track, _WHY_THIS_COULD_WORK_BY_TRACK["general"]
    )
    return [
        {"advantage": text, "status": "Potential — needs testing"} for text in items[:3]
    ]


def _build_what_to_check(
    track: str, location: str | None = None, is_established: bool = False
) -> list[str]:
    if is_established:
        return list(
            _WHAT_TO_CHECK_ESTABLISHED_BY_TRACK.get(
                track, _WHAT_TO_CHECK_ESTABLISHED_BY_TRACK["general"]
            )[:4]
        )
    items = list(
        _WHAT_TO_CHECK_BY_TRACK.get(track, _WHAT_TO_CHECK_BY_TRACK["general"])[:4]
    )
    # A physical/location-dependent business is the one track where the founder's own stated
    # location is actually actionable context (not decorative) — swap the generic "your intended
    # location" phrasing for the real place name. Never invents footfall/rent/regulatory figures
    # for that location — only names it, framed as something the founder must still go check
    # themselves, never as verified local data this system doesn't have.
    if track == "physical_local" and location and items:
        items[0] = items[0].replace(
            "your intended location",
            f"your intended location in {location}",
        )
    return items


_STARTING_MODEL_BY_TRACK: dict[str, str] = {
    "physical_local": "a small, limited-scope pilot (a smaller or shared space, a limited offering, minimal upfront equipment) rather than a full build-out",
    "ecommerce": "a small initial product run tested with real orders before committing to a full inventory build-out",
    "service": "delivering the service end-to-end for one or two real clients before marketing broadly",
    "digital": "the smallest usable first version, tested with a handful of real users before building further",
    "general": "the smallest real version of this you can test before committing more resources",
}

_SALES_CHANNEL_BY_TRACK: dict[str, str] = {
    "physical_local": "In-person, at your chosen location",
    "ecommerce": "Online store / marketplace",
    "service": "Direct client outreach and referrals",
    "digital": "Direct sign-up / app or web platform",
    "general": "Direct to your target customer",
}


def _shorten_to_first_clause(sentence: str) -> str:
    # Only splits on a genuine clause boundary (em dash / colon) — a plain comma inside these
    # source sentences is frequently mid-phrase (e.g. "a built-in, recurring pool of potential
    # customers"), so splitting on it produced a grammatically broken half-sentence. Safer to keep
    # the full sentence than to truncate mid-idea.
    text = sentence.strip().rstrip(".")
    for sep in (" — ", ": "):
        if sep in text:
            return text.split(sep)[0]
    return text


# A natural-language descriptor for sentence 1 of the executive abstract ("X is a ___ for ___"),
# distinct from `business_type_label` (e.g. "Restaurant / Food & Beverage") which reads as a
# category tag, not a sentence a founder would actually say. `is_established`, per-archetype
# nuance, and location_setup are handled by the caller, not baked in here.
_BUSINESS_NATURAL_LABEL_BY_TRACK: dict[str, str] = {
    "physical_local": "local business",
    "ecommerce": "online store",
    "service": "service business",
    "digital": "software product",
    "general": "business",
}


def _business_natural_label(track: str, location_setup: str | None) -> str:
    label = _BUSINESS_NATURAL_LABEL_BY_TRACK.get(
        track, _BUSINESS_NATURAL_LABEL_BY_TRACK["general"]
    )
    if track == "physical_local" and location_setup == "Home-based":
        return f"home-based {label}"
    return label


_PRODUCT_SUBTYPE_STRENGTH: dict[str, str] = {
    "juice": "the ingredients are simple to source and the setup can start small",
    "bakery": "baked goods tend to build a loyal, repeat-buying customer base",
    "salon": "personal-care services tend to build strong repeat relationships with regulars",
    "cafe": "a cafe naturally encourages repeat, habitual visits",
    "tutoring": "personalized academic help tends to build trust and repeat bookings through referrals",
    "repair": "repair/handyman work tends to generate repeat calls once a customer trusts the quality",
}


def _build_short_verdict(
    *,
    startup_name: str | None,
    track: str,
    location_setup: str | None,
    target_customer: str,
    is_established: bool,
    why_this_could_work: list[dict],
    bottleneck: dict,
    do_this_first: list[dict],
    startup_description: str | None = None,
) -> dict:
    """Build short verdict."""
    name = (startup_name or "").strip() or "This venture"
    natural_label = _business_natural_label(track, location_setup)
    has_target = (
        bool(target_customer)
        and target_customer != "Not yet specified — add who this is for."
    )
    identity_sentence = (
        f"{name} is a {natural_label} for {target_customer}."
        if has_target
        else f"{name} is a {natural_label}."
    )

    subtype = (
        _detect_product_subtype(startup_description)
        if track in ("physical_local", "service")
        else None
    )
    subtype_strength = _PRODUCT_SUBTYPE_STRENGTH.get(subtype or "")
    if subtype_strength:
        positive = subtype_strength
    else:
        positive = (
            _shorten_to_first_clause(why_this_could_work[0]["advantage"])
            if why_this_could_work
            else "This is a testable business idea"
        )
        positive = positive[0].lower() + positive[1:] if positive else positive
    uncertainty = bottleneck["label"].split(" (")[0].strip().rstrip(".")
    uncertainty = (
        uncertainty[0].lower() + uncertainty[1:]
        if uncertainty
        else "the next open question"
    )
    action = do_this_first[0]["action"].rstrip(".") if do_this_first else None

    if is_established:
        assessment_sentence = f"{positive[0].upper()}{positive[1:]}, and right now {uncertainty} is the main thing holding back further growth."
    else:
        assessment_sentence = (
            f"{positive[0].upper()}{positive[1:]}, but {uncertainty} is still unproven."
        )

    return {
        "headline": f"{identity_sentence} {assessment_sentence}",
        "action": f"{action}." if action else None,
    }


_TRACK_CUSTOMER_CHANNEL_HINT: dict[str, str] = {
    "physical_local": "foot traffic, signage, or a local listing near your location",
    "ecommerce": "a marketplace listing or a small social/paid ad test",
    "service": "referrals, a listing, or direct outreach to prospects",
    "digital": "direct outreach to your target users or a simple landing page",
    "general": "word of mouth or a simple public listing",
}

_TRACK_PRICING_BASIS: dict[str, str] = {
    "physical_local": "your material cost plus your daily running expenses",
    "ecommerce": "your product cost, packaging, and shipping — not just the sticker price",
    "service": "your time and the value the client actually gets, not a guessed rate",
    "digital": "what a user would realistically pay per month, not just what it costs you to build",
    "general": "your real costs, not a round number",
}


_WHERE_TO_FIND_CUSTOMERS_BY_SUBTYPE: dict[str, str] = {
    "juice": "colleges, offices, gyms, and busy residential areas where people want a quick, healthy drink regularly",
    "bakery": "residential societies and offices taking bulk/celebration orders, plus nearby schools or colleges",
    "salon": "residential neighbourhoods and nearby apartment complexes where people want convenient, regular grooming",
    "cafe": "college areas, office parks, and busy street corners with steady daily footfall",
    "tutoring": "parents in your residential area, school/parent community groups, and students preparing for the specific exams you cover",
    "repair": "residential societies and office complexes where people own the specific devices you repair",
}
_WHERE_TO_FIND_CUSTOMERS_BY_ARCHETYPE: dict[str, str] = {
    "restaurant_food_beverage": "colleges, offices, gyms, and busy residential areas with regular footfall",
    "retail_ecommerce": "the specific online audience for your product, reached through social media and marketplace listings — not a physical location",
    "physical_local_business": "residential neighbourhoods and workplaces within easy reach of your actual location",
    "professional_service": "referrals from existing clients, local business associations, and online listings for your specific service",
    "manufacturing_hardware": "the specific industry or buyer segment your product serves — usually reached through direct outreach or distributors, not foot traffic",
    "logistics_delivery": "businesses and residential areas that actually fall within your real delivery radius",
    "marketplace": "both sides of your marketplace separately — the supply side (sellers/providers) first in a small area, then buyers once real supply exists",
    "software_saas": "the specific type of user or business your software serves, reached online — a physical location is not the constraint here",
    "healthcare_service": "the residential area around your practice, plus referrals from other local healthcare providers",
    "education": "students and parents matching your subject and level, reached through school networks, parent groups, or online communities regardless of physical distance",
    "creator_media": "the specific online audience your content is made for, reached through the platform your content already lives on",
}


_LOCATION_SCOPE_PREFIX_BY_GEOGRAPHY: dict[str, str] = {
    "my neighbourhood": "Within your immediate neighbourhood, focus on",
    "my city": "Across your city, focus on",
    "anywhere in india": "Since you're reaching across India, focus on",
    "online / worldwide": "Since you're operating online, focus on",
}


def _where_to_find_customers(
    track: str,
    archetype_name: str | None,
    subtype: str | None,
    geography: str | None = None,
) -> str:
    """Where to find customers."""
    base = (
        _WHERE_TO_FIND_CUSTOMERS_BY_SUBTYPE.get(subtype or "")
        or _WHERE_TO_FIND_CUSTOMERS_BY_ARCHETYPE.get(archetype_name or "")
        or _TRACK_CUSTOMER_CHANNEL_HINT.get(
            track, _TRACK_CUSTOMER_CHANNEL_HINT["general"]
        )
    )
    geo_key = (geography or "").strip().lower()
    if track == "physical_local" and geo_key in _BROAD_LOCATION_SCOPES:
        return base
    prefix = _LOCATION_SCOPE_PREFIX_BY_GEOGRAPHY.get(geo_key)
    return f"{prefix} {base}" if prefix else base


# Sourcing/buying guidance — only meaningful for tracks that actually buy physical
# materials/inventory. `None` for a track/archetype with nothing to source (software, most
# services) rather than inventing a hollow "look for suppliers" sentence that doesn't apply.
# Deliberately names categories of supplier ("wholesale fruit/vegetable markets", "spare-parts
# wholesalers") rather than a specific named shop, address, or price — none of which this system
# can verify.
_SOURCING_GUIDANCE_BY_SUBTYPE: dict[str, str] = {
    "juice": "Look for wholesale fruit/vegetable markets or local produce suppliers within a short delivery distance of your starting location.",
    "bakery": "Look for wholesale baking-supply stores or flour/sugar distributors near your area — retail pricing eats into thin margins fast.",
    "cafe": "Look for local coffee/tea wholesale suppliers or roasters who deliver to small businesses in your area.",
    "repair": "Look for electronics spare-parts wholesalers or authorized distributors for the specific device brands you plan to service.",
}
_SOURCING_GUIDANCE_BY_ARCHETYPE: dict[str, str | None] = {
    "restaurant_food_beverage": "Look for wholesale food/ingredient markets or local suppliers within a short delivery distance of your location.",
    "retail_ecommerce": "Look for a manufacturer, wholesaler, or wholesale marketplace for your specific product category rather than buying at retail prices.",
    "physical_local_business": "Look for local wholesale suppliers for whatever materials your specific service actually consumes.",
    "manufacturing_hardware": "Look for component suppliers or contract manufacturers appropriate to your product's specific parts.",
    "logistics_delivery": "Plan your vehicle/fuel arrangement and any packaging materials around your actual expected delivery volume.",
    "healthcare_service": "Look for medical/clinical supply distributors appropriate to your specific practice type.",
    "professional_service": None,
    "marketplace": None,
    "software_saas": None,
    "education": None,
    "creator_media": None,
}


# Geography-specific sourcing clauses — only for archetypes where "how you source" genuinely
# changes with reach (an ecommerce seller sourcing hyperlocal vs. shipping nationally vs.
# shipping internationally faces different real constraints: return logistics, courier
# coverage, customs). Appended to the base sourcing sentence rather than replacing it.
_SOURCING_GEOGRAPHY_NOTE_BY_ARCHETYPE: dict[str, dict[str, str]] = {
    "retail_ecommerce": {
        "my neighbourhood": " Since you're starting hyperlocal, a supplier you can visit in person is worth more right now than a distant one.",
        "my city": " Look within your city first — sourcing locally keeps delivery times and returns simple while you're starting out.",
        "anywhere in india": " Since you're selling across India, prioritize a supplier who can ship to you reliably and a courier or marketplace partner with genuinely nationwide delivery.",
        "online / worldwide": " Since you're selling internationally, factor in customs, import duties, and cross-border shipping times before committing to a supplier.",
    },
}


def _sourcing_guidance(
    archetype_name: str | None, subtype: str | None, geography: str | None = None
) -> str | None:
    base = (
        _SOURCING_GUIDANCE_BY_SUBTYPE.get(subtype or "")
        if subtype and subtype in _SOURCING_GUIDANCE_BY_SUBTYPE
        else _SOURCING_GUIDANCE_BY_ARCHETYPE.get(archetype_name or "")
    )
    if not base:
        return base
    note = _SOURCING_GEOGRAPHY_NOTE_BY_ARCHETYPE.get(archetype_name or "", {}).get(
        (geography or "").strip().lower()
    )
    return f"{base}{note}" if note else base


_SCOPE_LABEL_BY_GEOGRAPHY: dict[str, str] = {
    "my neighbourhood": "local",
    "my city": "city-wide",
    "anywhere in india": "india_wide",
    "online / worldwide": "online",
}


def _build_location_intelligence(
    track: str,
    archetype_name: str | None,
    subtype: str | None,
    geography: str | None,
    location_dependent: bool,
    scope_note: str | None,
) -> dict:
    """Build location intelligence."""
    recommended_scope = (
        "local_or_city"
        if location_dependent
        else (
            "india_wide_or_online"
            if track in ("ecommerce", "digital")
            else "depends_on_service_area"
        )
    )
    stated_scope = _SCOPE_LABEL_BY_GEOGRAPHY.get((geography or "").strip().lower())
    return {
        "where_to_find_customers": _where_to_find_customers(
            track, archetype_name, subtype, geography
        ),
        "sourcing_guidance": _sourcing_guidance(archetype_name, subtype, geography),
        "recommended_operating_scope": recommended_scope,
        "stated_operating_scope": stated_scope,
        "scope_assessment": scope_note
        or (
            "Your chosen location scope fits how this kind of business actually reaches customers."
            if stated_scope
            else None
        ),
    }


def _build_goal_first_step(
    key_constraint: str | None,
    track: str,
    target_customer: str,
    geography: str | None,
    archetype_name: str | None = None,
    subtype: str | None = None,
) -> dict | None:
    """Build goal first step."""
    if not key_constraint:
        return None
    has_customer = (
        bool(target_customer)
        and target_customer != "Not yet specified — add who this is for."
    )
    customer_phrase = target_customer if has_customer else "the people you're targeting"
    channel = _where_to_find_customers(track, archetype_name, subtype, geography)
    pricing_basis = _TRACK_PRICING_BASIS.get(track, _TRACK_PRICING_BASIS["general"])

    if key_constraint == "need_customers":
        return {
            "action": f"Since finding customers is what you said you need help with: pick one concrete way {customer_phrase} would actually discover this — {channel} — and get in front of 5-10 real prospects there this week.",
            "why": 'A specific, chosen channel you can measure beats a general plan to "get the word out."',
            "done": "You've reached 5-10 real prospects through that one channel and noted how many responded.",
        }
    if key_constraint == "limited_money":
        return {
            "action": f"Since your budget is what you said you need help with: work out your real price against {pricing_basis} before spending anything else.",
            "why": "Knowing your real numbers first stops you from either overspending or underpricing once you do start spending.",
            "done": "You know your rough cost per unit/hour and the price that actually covers it.",
        }
    if key_constraint == "dont_know_how_to_start":
        return {
            "action": "Since you said you're not sure how to start: talk to 2-3 people already running something similar and ask what they'd do differently starting over.",
            "why": "Someone who's already made the early mistakes can save you from repeating them.",
            "done": "You have specific, concrete first-step advice from at least 2 real conversations, not just general encouragement.",
        }
    if key_constraint == "need_planning_help":
        return {
            "action": f"Since you want to know if this idea can work: ask 5 people who actually match {customer_phrase} whether they'd genuinely pay for this, not just whether they like the idea.",
            "why": 'A real "I\'d pay for that" from a stranger is worth far more than encouragement from friends or family.',
            "done": "You have honest reactions from 5 real prospective customers, including at least one who said no and why.",
        }
    if key_constraint == "improve_existing":
        return {
            "action": "Since you're focused on growing what you already have: identify the one part of it customers respond to most, and put your next effort into more of that before adding anything new.",
            "why": "Growing an existing business usually works better by amplifying what's already proven than by adding untested new things.",
            "done": "You can name your single best-performing offer, channel, or customer segment, with a real reason why.",
        }
    return None


_BROAD_LOCATION_SCOPES = frozenset({"anywhere in india", "online / worldwide"})


def _location_scope_note(track: str, geography: str | None) -> str | None:
    if (
        track != "physical_local"
        or not geography
        or geography.strip().lower() not in _BROAD_LOCATION_SCOPES
    ):
        return None
    return (
        "This idea sounds locally operated (it depends on a physical location), so the starting "
        "plan below assumes a local launch despite the broader location choice — a "
        "delivery/shipping-enabled version reaching beyond one area would need its own logistics "
        "plan, not just this local budget and setup."
    )


def _build_blueprint(
    track: str,
    target_customer: str,
    problem_or_need: str,
    location_intelligence: dict | None = None,
) -> dict:
    blueprint = {
        "target_customer": target_customer,
        "problem_or_need": problem_or_need,
        "recommended_starting_model": _STARTING_MODEL_BY_TRACK.get(
            track, _STARTING_MODEL_BY_TRACK["general"]
        ),
        "sales_channel": _SALES_CHANNEL_BY_TRACK.get(
            track, _SALES_CHANNEL_BY_TRACK["general"]
        ),
    }
    if location_intelligence:
        blueprint["where_to_find_customers"] = location_intelligence.get(
            "where_to_find_customers"
        )
        if location_intelligence.get("sourcing_guidance"):
            blueprint["sourcing_guidance"] = location_intelligence["sourcing_guidance"]
    return blueprint


def build_business_plan(
    *,
    business_archetype: dict,
    market_evidence: dict,
    revenue_assumptions: dict,
    capital_context: str | None,
    capital_guidance: str | None,
    current_stage_label: str | None,
    next_stage_label: str | None,
    risk_assessment: list[dict] | None,
    startup_description: str | None = None,
    current_stage: str | None = None,
    concise_verdict: str | None = None,
    startup_name: str | None = None,
    venture_profile: dict | None = None,
) -> dict:
    """Build business plan."""
    track = business_archetype.get("question_track") or "general"
    capital_amount = stated_budget(market_evidence)["available"]
    currency = market_evidence.get("available_capital_currency")
    key_constraint = market_evidence.get("key_constraint")
    target_customer = (
        market_evidence.get("customer_type")
        or "Not yet specified — add who this is for."
    )
    # The founder's own written problem/idea description is the real, always-populated source for
    # "what problem or need does this address" — `market_evidence.target_market` (confirmed
    # customer-segment chips, a WHO signal) was previously used here and left this blank for any
    # founder who typed a real problem statement but didn't tick a segment chip (a restaurant
    # scenario showed "Not yet specified" here despite a full written description).
    problem_or_need = (
        (startup_description or "").strip()
        or market_evidence.get("target_market")
        or "Not yet specified."
    )

    declared_stage_label = founder_stage_label(market_evidence.get("startup_stage"))
    if declared_stage_label:
        effective_current_stage_label = declared_stage_label
        effective_next_stage_label = founder_stage_next_label(
            market_evidence.get("startup_stage")
        )
        is_validated_stage = is_established_stage(market_evidence.get("startup_stage"))
    else:
        effective_current_stage_label = current_stage_label
        effective_next_stage_label = next_stage_label
        is_validated_stage = current_stage in _ESTABLISHED_STAGES
    recommendation = (
        concise_verdict if is_validated_stage and concise_verdict else capital_guidance
    )
    stage_key = normalize_founder_stage(market_evidence.get("startup_stage"))
    plan_bucket = _stage_bucket(stage_key, is_validated_stage)

    # Emergency Product Intelligence Rebuild — Section 1 ("Business at a Glance"): a plain,
    # founder-supplied situation summary, never inferred and never scored. Absent fields are
    # simply omitted from the string rather than guessed.
    team_setup = market_evidence.get("team_setup")
    time_commitment = market_evidence.get("time_commitment")
    founder_situation = (
        " · ".join(p for p in (team_setup, time_commitment) if p) or None
    )
    location_context = market_evidence.get("geography") or None

    feasibility, feasibility_text = "needs_more_cost_info", _FEASIBILITY_PENDING
    revenue_formula = build_revenue_formula(
        track,
        revenue_assumptions.get("price_per_customer_usd"),
        revenue_assumptions.get("initial_customers"),
        market_evidence.get("operating_days_per_week"),
    )
    budget_allocation = {"available": False, "reason": _ALLOCATION_PENDING}
    reasons = (venture_profile or {}).get("reasons")
    why_this_could_work = (
        [{"advantage": x, "status": "Potential — needs testing"} for x in reasons]
        if reasons
        else _build_why_this_could_work(track)
    )
    strategic_bottleneck = _build_strategic_bottleneck(
        track, business_archetype.get("archetype"), stage_key
    )
    subtype_for_track = (
        _detect_product_subtype(startup_description)
        if track in ("physical_local", "service")
        else None
    )
    do_this_first: list[dict] = []

    llm_first_step = None
    if venture_profile and venture_profile.get("personalized_first_action"):
        llm_first_step = {
            "action": venture_profile["personalized_first_action"],
            "why": venture_profile.get("biggest_uncertainty")
            or "It tests the least certain part of the idea first.",
            "done": "You did it and wrote down the real result.",
        }
    goal_first_step = _build_goal_first_step(
        key_constraint,
        track,
        target_customer,
        location_context,
        archetype_name=business_archetype.get("archetype"),
        subtype=subtype_for_track,
    )
    first_step = llm_first_step or goal_first_step
    if first_step:
        do_this_first = [first_step]

    what_you_need = {
        "to_buy": list((venture_profile or {}).get("procurement_items") or [])[:8],
        "to_learn": [],
        "to_arrange": [],
        "people_services": [],
        "compliance_note": _COMPLIANCE_NOTE,
    }

    short_verdict = _build_short_verdict(
        startup_name=startup_name,
        track=track,
        location_setup=market_evidence.get("location_setup"),
        target_customer=target_customer,
        is_established=is_validated_stage,
        why_this_could_work=why_this_could_work,
        bottleneck=strategic_bottleneck,
        do_this_first=do_this_first,
        startup_description=startup_description,
    )
    if venture_profile and venture_profile.get("executive_abstract"):
        short_verdict = {
            **short_verdict,
            "headline": venture_profile["executive_abstract"],
        }

    location_scope_note = _location_scope_note(track, location_context)
    location_intelligence = _build_location_intelligence(
        track,
        business_archetype.get("archetype"),
        subtype_for_track,
        location_context,
        bool(business_archetype.get("location_dependent")),
        location_scope_note,
    )
    # What was read from this founder's own description beats the wording kept for its sector.
    if reach := business_archetype.get("reach"):
        location_intelligence["where_to_find_customers"] = reach
    if "suppliers" in business_archetype:
        location_intelligence["sourcing_guidance"] = (
            business_archetype["suppliers"] or None
        )

    return {
        "business_plan_version": BUSINESS_PLAN_VERSION,
        "track": track,
        "business_type_label": business_archetype.get("label"),
        "current_stage_label": effective_current_stage_label,
        "next_stage_label": effective_next_stage_label,
        "key_constraint": key_constraint,
        "founder_situation": founder_situation,
        "location_context": place_in_words(location_context),
        "location_scope_note": location_scope_note,
        "location_intelligence": location_intelligence,
        "recurring_revenue_model_appropriate": bool(
            business_archetype.get("recurring_revenue_assumption_appropriate")
        ),
        "business_path": {
            "headline": "Here is your path from idea to launch.",
            "recommendation": recommendation or feasibility_text,
        },
        "short_verdict": short_verdict,
        "blueprint": _build_blueprint(
            track, target_customer, problem_or_need, location_intelligence
        ),
        "why_this_could_work": why_this_could_work,
        "what_to_check": [
            *(x for x in [(venture_profile or {}).get("biggest_uncertainty")] if x),
            *_build_what_to_check(
                track, place_in_words(location_context), is_validated_stage
            ),
        ][:4],
        "what_you_need": what_you_need,
        "venture_reasoning_source": "llm" if venture_profile else "deterministic",
        "money_plan": {
            "available_capital": {
                "amount": capital_amount,
                "currency": currency,
                "context": capital_context,
            },
            "launch_feasibility": feasibility,
            "launch_feasibility_text": feasibility_text,
            "budget_allocation": budget_allocation,
            "revenue_formula": revenue_formula,
            "break_even": {"available": False, "text": _BREAK_EVEN_PENDING},
        },
        "do_this_first": do_this_first,
        "roadmap": [],
        "checklist": {
            key: []
            for key in (
                "validate",
                "people_to_contact",
                "documents_permissions",
                "tools_suppliers",
                "marketing_launch",
            )
        },
        "risks": _build_risks(risk_assessment or [], track),
        "strategic_question": _build_strategic_question(track, plan_bucket),
        "evidence_summary": _build_evidence_summary(risk_assessment or [], track),
        "strategic_bottleneck": strategic_bottleneck,
    }
