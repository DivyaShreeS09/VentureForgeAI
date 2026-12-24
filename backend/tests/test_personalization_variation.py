"""Strict personalization regression suite.

Runs the real, full deterministic reasoning path (`detect_business_archetype` +
`build_business_plan` — the same functions the live orchestrator calls, not isolated helpers
cherry-picked to prove one function works in isolation) across genuinely different ventures and
explicitly asserts that the visible output changes in *meaning*, not just that a business name got
substituted into an otherwise-identical sentence. A failure here means the product has regressed
toward "questionnaire-to-template generator" behavior — see the specification for the
exact failure modes this guards against.

No live LLM call is made here (this suite must stay hermetic — see backend/.env's own comment on
why OLLAMA_ENABLED is left off for pytest) — every scenario below exercises the deterministic
fallback path (`venture_profile=None`), which is what every founder using this product without a
configured/reachable AI provider actually sees, and which the LLM layer only ever supplements
On top of, never depends on for baseline quality.
"""

from app.analysis.business_plan import build_business_plan
from app.ml.business_archetype import detect_business_archetype

_COMMON = dict(
    capital_context=None,
    capital_guidance=None,
    current_stage_label="Idea",
    next_stage_label="Pilot",
    risk_assessment=[],
)

# The exact forbidden generic-placeholder phrases from the specification — a response
# containing any of these (case-insensitively) is not genuinely venture-specific.
_FORBIDDEN_GENERIC_PHRASES = (
    "core equipment",
    "marketing tools",
    "necessary supplies",
    "specific tools required",
    "relevant equipment",
    "necessary software",
    "basic equipment",
)


def _plan_for(
    description: str,
    *,
    customer: str,
    budget: float | None,
    stage: str = "idea",
    key_constraint: str | None = None,
    geography: str = "My city",
    name: str = "TestVenture",
) -> dict:
    archetype = detect_business_archetype(description, customer)
    market_evidence = {
        "available_capital_amount": budget,
        "available_capital_currency": "INR",
        "customer_type": customer,
        "startup_stage": stage,
        "geography": geography,
        "key_constraint": key_constraint,
    }
    return build_business_plan(
        business_archetype=archetype,
        market_evidence=market_evidence,
        revenue_assumptions={},
        startup_description=description,
        startup_name=name,
        **_COMMON,
    )


def _to_buy(plan: dict) -> list[str]:
    return plan["what_you_need"]["to_buy"]


def _assert_no_generic_placeholders(texts: list[str], context: str) -> None:
    for text in texts:
        lowered = text.lower()
        for phrase in _FORBIDDEN_GENERIC_PHRASES:
            assert phrase not in lowered, (
                f"{context}: found forbidden generic phrase {phrase!r} in {text!r}"
            )


# ---------------------------------------------------------------------------
# The 8 distinct ventures (including a second physical_local pair) — each must resolve
# to an appropriate archetype/track and receive procurement items that would be visibly WRONG on a
# different one of these ventures.
# ---------------------------------------------------------------------------
_VENTURES = {
    "bakery": (
        "A home bakery selling custom cakes and cookies to students in Chennai.",
        "college students",
    ),
    "juice": (
        "A fresh juice and smoothie stall near a college campus.",
        "college students nearby",
    ),
    "repair": (
        "A mobile phone and laptop repair service that visits customers at home.",
        "phone and laptop owners",
    ),
    "study_assistant": (
        "An AI study assistant app that helps engineering students prepare for exams.",
        "engineering students",
    ),
    "clothing_store": (
        "An online clothing store selling casual wear for young adults.",
        "young adults shopping online",
    ),
    "farm_robot": (
        "An autonomous farm robot that automates weeding for small farms.",
        "small farm owners",
    ),
    "consultancy": (
        "A marketing consultancy helping small businesses with their advertising strategy.",
        "small business owners",
    ),
}


def _build_all_plans(budget: float = 100000) -> dict[str, dict]:
    return {
        key: _plan_for(description, customer=customer, budget=budget)
        for key, (description, customer) in _VENTURES.items()
    }


def test_seven_distinct_ventures_resolve_to_appropriate_tracks():
    plans = _build_all_plans()
    # bakery/juice/repair/farm_robot depend on physical operations; study_assistant is software;
    # clothing_store is ecommerce; consultancy is a professional service. Failure here means the
    # archetype classifier regressed for one of the named businesses.
    assert plans["bakery"]["track"] == "physical_local"
    assert plans["juice"]["track"] == "physical_local"
    assert plans["repair"]["track"] == "physical_local"
    assert plans["farm_robot"]["track"] == "physical_local"
    assert plans["study_assistant"]["track"] == "digital"
    assert plans["clothing_store"]["track"] == "ecommerce"
    assert plans["consultancy"]["track"] == "service"


def test_software_venture_gets_software_needs_not_physical_shop_equipment():
    plans = _build_all_plans()
    items = " ".join(_to_buy(plans["study_assistant"])).lower()
    assert not any(
        word in items
        for word in (
            "oven",
            "blender",
            "mixer",
            "cooking",
            "refrigeration",
            "screwdriver",
        )
    )
    _assert_no_generic_placeholders(
        _to_buy(plans["study_assistant"]), "study_assistant to_buy"
    )


def test_no_generic_placeholder_phrases_in_any_ventures_things_to_buy():
    plans = _build_all_plans()
    for key, plan in plans.items():
        _assert_no_generic_placeholders(_to_buy(plan), f"{key} to_buy")


def test_no_generic_placeholder_phrases_in_do_this_first():
    plans = _build_all_plans()
    for key, plan in plans.items():
        actions = [item["action"] for item in plan["do_this_first"]]
        _assert_no_generic_placeholders(actions, f"{key} do_this_first")


def test_executive_abstract_headline_differs_across_unrelated_businesses():
    plans = _build_all_plans()
    headlines = {key: plan["short_verdict"]["headline"] for key, plan in plans.items()}
    assert len(set(headlines.values())) == len(headlines), (
        f"duplicate executive abstracts found: {headlines}"
    )


# ---------------------------------------------------------------------------
# Goal sensitivity — same venture, same budget, different founder-stated main
# goal must change the #1 recommended action.
# ---------------------------------------------------------------------------
def test_different_main_goals_produce_different_first_actions_for_the_same_venture():
    description = (
        "A mobile phone and laptop repair service that visits customers at home."
    )
    customer = "phone and laptop owners"
    budget = 50000

    need_customers = _plan_for(
        description, customer=customer, budget=budget, key_constraint="need_customers"
    )
    limited_money = _plan_for(
        description, customer=customer, budget=budget, key_constraint="limited_money"
    )
    dont_know = _plan_for(
        description,
        customer=customer,
        budget=budget,
        key_constraint="dont_know_how_to_start",
    )

    first_actions = {
        "need_customers": need_customers["do_this_first"][0]["action"],
        "limited_money": limited_money["do_this_first"][0]["action"],
        "dont_know_how_to_start": dont_know["do_this_first"][0]["action"],
    }
    assert len(set(first_actions.values())) == 3, (
        f"goal did not change the first action: {first_actions}"
    )
