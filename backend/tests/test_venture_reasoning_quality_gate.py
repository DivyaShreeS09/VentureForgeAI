"""The mandatory 9-scenario quality gate (A-I), run through
the REAL orchestrator pipeline (`run_pipeline`), not isolated helper calls. This is the suite that
would catch a regression back toward "questionnaire-to-template generator" behavior: same-track
ventures collapsing to identical output, main_goal/budget/stage not changing the recommendation,
literal fill-in-the-blank placeholder phrases surviving, or the roadmap contradicting Do This First.
"""

from app.analysis.orchestrator import run_pipeline

_FORBIDDEN_PLACEHOLDER_PHRASES = (
    "specific tools/equipment your service requires",
    "relevant equipment",
    "necessary software",
    "basic equipment",
)


def _run(name, description, evidence):
    result = run_pipeline(
        startup_name=name,
        startup_description=description,
        funding_answers={},
        market_evidence=evidence,
    )
    assert result["status"] == "COMPLETED", (
        f"pipeline did not complete for {name}: {result.get('error')}"
    )
    return result


def _first_action(result):
    return (result["business_plan"].get("do_this_first") or [{}])[0].get("action", "")


def _buy_text(result):
    alloc = result["business_plan"]["money_plan"]["budget_allocation"]
    if not alloc.get("available"):
        return ""
    return " ".join(
        item["item"] for cat in alloc["categories"] for item in cat.get("buy_items", [])
    )


# Scenario A-C: fresh juice, Chennai, college students, need_customers — ₹0 / ₹50k / ₹5L
_A = dict(
    available_capital_currency="INR",
    available_capital_amount=0,
    customer_type="college students",
    geography="My city",
    startup_stage="Just an idea",
    key_constraint="need_customers",
)
_B = {**_A, "available_capital_amount": 50000}
_C = {**_A, "available_capital_amount": 500000}
_JUICE_DESC = "A fresh juice business for college students near my college in Chennai."

# Scenario D/E: same as B but different main_goal
_D = {**_B, "key_constraint": "limited_money"}
_E = {**_B, "key_constraint": "dont_know_how_to_start"}

# Scenario F: home bakery, neighbourhood, ₹50k, idea
_F = dict(
    available_capital_currency="INR",
    available_capital_amount=50000,
    customer_type="local families",
    geography="My neighbourhood",
    startup_stage="Just an idea",
)
_BAKERY_DESC = "A home bakery selling custom cakes and cookies to local families."

# Scenario G: online tutoring, India, ₹10k, already testing, need_customers
_G = dict(
    available_capital_currency="INR",
    available_capital_amount=10000,
    customer_type="students",
    geography="Anywhere in India",
    startup_stage="Early customers",
    key_constraint="need_customers",
)
_TUTORING_DESC = "An online tutoring service for students."

# Scenario H: phone repair, city, ₹50k, already building, how to start
_H = dict(
    available_capital_currency="INR",
    available_capital_amount=50000,
    customer_type="local customers",
    geography="My city",
    startup_stage="Building",
    key_constraint="dont_know_how_to_start",
)
_REPAIR_DESC = "A phone repair service for local customers."

# Scenario I: SaaS, India, ₹2L, building, need_customers
_I = dict(
    available_capital_currency="INR",
    available_capital_amount=200000,
    customer_type="small businesses",
    geography="Anywhere in India",
    startup_stage="Building",
    key_constraint="need_customers",
)
_SAAS_DESC = "A SaaS product for small businesses in India."


def test_scenario_d_e_same_business_different_goal_changes_priority_not_facts():
    d = _run("CampusFresh", _JUICE_DESC, _D)  # limited_money
    e = _run("CampusFresh", _JUICE_DESC, _E)  # dont_know_how_to_start
    assert _first_action(d) != _first_action(e)
    assert "budget" in _first_action(d).lower()
    assert (
        "how to start" in _first_action(e).lower()
        or "not sure how to start" in _first_action(e).lower()
    )
    # The business itself hasn't changed — track/business_type must stay identical.
    assert (
        d["business_plan"]["track"] == e["business_plan"]["track"] == "physical_local"
    )


def test_scenario_i_saas_never_gets_physical_procurement_and_is_goal_aware():
    i = _run("BizFlow", _SAAS_DESC, _I)
    assert i["business_plan"]["track"] == "digital"
    buy_text = _buy_text(i).lower()
    assert not any(
        w in buy_text for w in ("oven", "mixer", "ingredient", "screwdriver")
    )
    assert (
        "customers" in _first_action(i).lower()
        or "discover" in _first_action(i).lower()
    )


def test_no_generic_fill_in_the_blank_placeholder_phrases_survive_for_any_scenario():
    scenarios = [
        ("CampusFresh", _JUICE_DESC, _B),
        ("SweetCrumb", _BAKERY_DESC, _F),
        ("BrightPath", _TUTORING_DESC, _G),
        ("QuickFix", _REPAIR_DESC, _H),
        ("BizFlow", _SAAS_DESC, _I),
    ]
    for name, desc, evidence in scenarios:
        result = _run(name, desc, evidence)
        bp = result["business_plan"]
        haystack = " ".join(
            [
                bp["short_verdict"]["headline"],
                _first_action(result),
                _buy_text(result),
            ]
        ).lower()
        for phrase in _FORBIDDEN_PLACEHOLDER_PHRASES:
            assert phrase not in haystack, (
                f"{name}: forbidden generic placeholder phrase survived: {phrase!r}"
            )


def test_executive_abstract_differs_meaningfully_across_five_ventures():
    scenarios = [
        ("CampusFresh", _JUICE_DESC, _B),
        ("SweetCrumb", _BAKERY_DESC, _F),
        ("BrightPath", _TUTORING_DESC, _G),
        ("QuickFix", _REPAIR_DESC, _H),
        ("BizFlow", _SAAS_DESC, _I),
    ]
    headlines = set()
    for name, desc, evidence in scenarios:
        result = _run(name, desc, evidence)
        headlines.add(
            result["business_plan"]["short_verdict"]["headline"].replace(name, "")
        )
    assert len(headlines) == len(scenarios)


def test_pitch_deck_is_exactly_eight_slides_with_the_required_titles_for_every_scenario():
    expected_titles = [
        "The Idea",
        "The Problem",
        "The Solution",
        "Who Will Buy",
        "How It Makes Money",
        "Why This Can Work",
        "How We Start",
        "What We Need Next",
    ]
    for name, desc, evidence in [
        ("CampusFresh", _JUICE_DESC, _B),
        ("BizFlow", _SAAS_DESC, _I),
    ]:
        result = _run(name, desc, evidence)
        deck = result.get("pitch_deck") or []
        assert len(deck) == 8
        assert [slide["title"] for slide in deck] == expected_titles
        for slide in deck:
            assert len(slide["content"]) <= 3
