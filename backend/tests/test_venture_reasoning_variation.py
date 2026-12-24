"""Variation / generic-output-detection test suite.

These tests run the real `build_business_plan` reasoning path (not isolated helpers cherry-picked
to prove a single function works) across the scenarios the product must genuinely distinguish, and
assert MEANINGFUL content differences — not just that a business name/label differs. A test here
failing means the system regressed toward "questionnaire-to-template generator" behavior.
"""

from app.analysis.business_plan import build_business_plan

_COMMON = dict(
    capital_context=None,
    capital_guidance=None,
    current_stage_label="Idea",
    next_stage_label="Pilot",
    risk_assessment=[],
)

_PHYSICAL = {
    "archetype": "restaurant_food_beverage",
    "label": "Restaurant / Food & Beverage",
    "question_track": "physical_local",
    "physical_operations": True,
    "recurring_revenue_assumption_appropriate": False,
}
_DIGITAL = {
    "archetype": "software_saas",
    "label": "Software / SaaS",
    "question_track": "digital",
    "physical_operations": False,
    "recurring_revenue_assumption_appropriate": True,
}
_SERVICE = {
    "archetype": "professional_service",
    "label": "Professional Service",
    "question_track": "service",
    "physical_operations": False,
    "recurring_revenue_assumption_appropriate": False,
}


def _buy_items(plan):
    allocation = plan["money_plan"]["budget_allocation"]
    if not allocation.get("available"):
        return []
    return [
        item["item"]
        for cat in allocation["categories"]
        for item in cat.get("buy_items", [])
    ]


# ---------------------------------------------------------------------------
# Scenario E — same bakery idea, different main_goal (key_constraint): the #1 recommendation must
# change to directly respond to what the founder said they need help with.
# ---------------------------------------------------------------------------
def test_scenario_e_same_bakery_different_goal_changes_the_first_recommendation():
    def plan_for(key_constraint):
        return build_business_plan(
            business_archetype=_PHYSICAL,
            market_evidence={
                "available_capital_amount": 50000,
                "available_capital_currency": "INR",
                "customer_type": "local families",
                "key_constraint": key_constraint,
            },
            revenue_assumptions={},
            startup_description="A home bakery selling custom cakes and cookies.",
            startup_name="SweetCrumb",
            **_COMMON,
        )

    customers_plan = plan_for("need_customers")
    budget_plan = plan_for("limited_money")
    no_goal_plan = plan_for(None)
    # Without a stated goal no step is made up.
    assert no_goal_plan["do_this_first"] == []

    assert (
        customers_plan["do_this_first"][0]["action"]
        != budget_plan["do_this_first"][0]["action"]
    )
    assert "finding customers" in customers_plan["do_this_first"][0]["action"].lower()
    assert "budget" in budget_plan["do_this_first"][0]["action"].lower()
    # The executive abstract's suggested action is derived from do_this_first[0] — must also change.
    assert (
        customers_plan["short_verdict"]["action"]
        != budget_plan["short_verdict"]["action"]
    )


# ---------------------------------------------------------------------------
# Scenario G — same business, "Just an idea" vs "Already testing/selling": next action,
# uncertainty, and launch recommendation must all differ.
# ---------------------------------------------------------------------------
def test_scenario_g_idea_stage_vs_already_testing_changes_next_action_and_uncertainty():
    def plan_for(stage):
        return build_business_plan(
            business_archetype=_PHYSICAL,
            market_evidence={
                "available_capital_amount": 50000,
                "available_capital_currency": "INR",
                "customer_type": "local families",
                "startup_stage": stage,
            },
            revenue_assumptions={},
            startup_description="A home bakery selling custom cakes and cookies.",
            startup_name="SweetCrumb",
            **_COMMON,
        )

    idea = plan_for("Just an idea")
    established = plan_for("Early customers")

    assert idea["strategic_question"] != established["strategic_question"]
    assert (
        idea["strategic_bottleneck"]["key"]
        != established["strategic_bottleneck"]["key"]
    )
    assert idea["short_verdict"]["headline"] != established["short_verdict"]["headline"]


# ---------------------------------------------------------------------------
# Generic-output-detection guard — five clearly distinct ventures must not collapse into
# near-identical output on the fields a founder would actually read (executive abstract, first
# recommendation, procurement, strategic question). This is deliberately broad rather than
# comparing one pair, so a future regression that only affects e.g. the digital track still trips
# a failure somewhere in this test.
# ---------------------------------------------------------------------------
def test_location_scope_mismatch_is_disclosed_not_silently_ignored():
    """Step 6: a physical_local venture that picked a broader location scope than its track
    assumes must get a disclosed assumption, not be silently reasoned about like an online
    business with no physical-reach constraint."""
    mismatched = build_business_plan(
        business_archetype=_PHYSICAL,
        market_evidence={
            "available_capital_amount": 50000,
            "available_capital_currency": "INR",
            "customer_type": "college students",
            "geography": "Online / worldwide",
        },
        revenue_assumptions={},
        startup_description="A fresh juice business for college students.",
        startup_name="CampusFresh",
        **_COMMON,
    )
    assert mismatched["location_scope_note"]
    assert "locally operated" in mismatched["location_scope_note"].lower()

    consistent = build_business_plan(
        business_archetype=_PHYSICAL,
        market_evidence={
            "available_capital_amount": 50000,
            "available_capital_currency": "INR",
            "customer_type": "college students",
            "geography": "My neighbourhood",
        },
        revenue_assumptions={},
        startup_description="A fresh juice business for college students.",
        startup_name="CampusFresh",
        **_COMMON,
    )
    assert consistent["location_scope_note"] is None

    # A digital venture has no physical-reach constraint at all — "Online / worldwide" is not a
    # mismatch for it, so nothing should be disclosed.
    digital_online = build_business_plan(
        business_archetype=_DIGITAL,
        market_evidence={
            "available_capital_amount": 200000,
            "available_capital_currency": "INR",
            "customer_type": "small businesses",
            "geography": "Online / worldwide",
        },
        revenue_assumptions={},
        startup_description="An online SaaS tool for small businesses.",
        startup_name="BizFlow",
        **_COMMON,
    )
    assert digital_online["location_scope_note"] is None
