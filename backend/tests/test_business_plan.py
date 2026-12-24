"""Founder Value & Output Quality Product Architecture Correction — app.analysis.business_plan.

Every scenario here mirrors the live acceptance scenarios (restaurant, SaaS,
existing juice shop, service, retail) so a regression here is a regression a real founder would
actually hit.
"""

from app.analysis.business_plan import build_business_plan

_PHYSICAL_ARCHETYPE = {
    "archetype": "restaurant_food_beverage",
    "label": "Restaurant / Food & Beverage",
    "question_track": "physical_local",
    "physical_operations": True,
    "recurring_revenue_assumption_appropriate": False,
}
_DIGITAL_ARCHETYPE = {
    "archetype": "software_saas",
    "label": "Software / SaaS",
    "question_track": "digital",
    "physical_operations": False,
    "recurring_revenue_assumption_appropriate": True,
}
_SERVICE_ARCHETYPE = {
    "archetype": "professional_service",
    "label": "Professional Service",
    "question_track": "service",
    "physical_operations": False,
    "recurring_revenue_assumption_appropriate": False,
}
_ECOMMERCE_ARCHETYPE = {
    "archetype": "retail_ecommerce",
    "label": "Retail / E-commerce",
    "question_track": "ecommerce",
    "physical_operations": True,
    "recurring_revenue_assumption_appropriate": False,
}


def _risks(n=2):
    return [
        {
            "title": f"Risk {i}",
            "severity": "high",
            "evidence_basis": [f"Why {i} matters"],
            "mitigation": f"Do this now {i}",
        }
        for i in range(n)
    ]


def test_where_to_find_customers_differs_by_stated_geography_for_a_physical_business():
    """A physical_local business's stated location scope (Question 3)
    must genuinely change 'where to find customers' — not just the recommended_operating_scope
    label — since 'my neighbourhood' and 'my city' describe a materially different reach."""

    def _plan_for_geography(geography):
        return build_business_plan(
            business_archetype=_PHYSICAL_ARCHETYPE,
            market_evidence={
                "available_capital_amount": 30000,
                "available_capital_currency": "INR",
                "customer_type": "College students",
                "geography": geography,
            },
            revenue_assumptions={},
            capital_context=None,
            capital_guidance=None,
            current_stage_label="Idea",
            next_stage_label="Pilot",
            risk_assessment=[],
            startup_description="A fresh juice stall near campus.",
        )

    neighbourhood_plan = _plan_for_geography("My neighbourhood")
    city_plan = _plan_for_geography("My city")
    unspecified_plan = _plan_for_geography(None)

    neighbourhood_channel = neighbourhood_plan["location_intelligence"][
        "where_to_find_customers"
    ]
    city_channel = city_plan["location_intelligence"]["where_to_find_customers"]
    unspecified_channel = unspecified_plan["location_intelligence"][
        "where_to_find_customers"
    ]

    assert neighbourhood_channel != city_channel
    assert "immediate neighbourhood" in neighbourhood_channel
    assert "across your city" in city_channel.lower()
    # Both still name the same concrete, juice-specific place types — geography sharpens the
    # scope, it doesn't replace the subtype-specific guidance.
    assert "colleges, offices, gyms" in neighbourhood_channel
    assert "colleges, offices, gyms" in city_channel
    # No stated geography: falls back to the plain subtype guidance, no scope prefix invented.
    assert unspecified_channel.startswith("colleges, offices, gyms")


def test_where_to_find_customers_differs_by_geography_for_non_physical_tracks_too():
    """Before this, geography only ever changed 'where to find customers' for
    the physical_local track — a service (tutoring) or ecommerce business got the exact same
    channel guidance whether the founder said 'my neighbourhood' or 'online / worldwide'. That's
    real cross-scenario leakage: two founders with materially different stated reach received
    byte-identical guidance."""

    def _plan_for(archetype, geography, description):
        return build_business_plan(
            business_archetype=archetype,
            market_evidence={
                "available_capital_amount": 20000,
                "available_capital_currency": "INR",
                "customer_type": "Parents of school students",
                "geography": geography,
            },
            revenue_assumptions={},
            capital_context=None,
            capital_guidance=None,
            current_stage_label="Idea",
            next_stage_label="Pilot",
            risk_assessment=[],
            startup_description=description,
        )

    local_service = _plan_for(
        _SERVICE_ARCHETYPE,
        "My neighbourhood",
        "One-on-one home tutoring for school kids.",
    )
    online_service = _plan_for(
        _SERVICE_ARCHETYPE,
        "Online / worldwide",
        "One-on-one home tutoring for school kids.",
    )
    local_channel = local_service["location_intelligence"]["where_to_find_customers"]
    online_channel = online_service["location_intelligence"]["where_to_find_customers"]
    assert local_channel != online_channel
    assert "immediate neighbourhood" in local_channel
    assert "since you're operating online" in online_channel.lower()

    local_ecom = _plan_for(
        _ECOMMERCE_ARCHETYPE,
        "My city",
        "A small online store selling handmade jewellery.",
    )
    national_ecom = _plan_for(
        _ECOMMERCE_ARCHETYPE,
        "Anywhere in India",
        "A small online store selling handmade jewellery.",
    )
    assert (
        local_ecom["location_intelligence"]["where_to_find_customers"]
        != national_ecom["location_intelligence"]["where_to_find_customers"]
    )
    assert (
        "across your city"
        in local_ecom["location_intelligence"]["where_to_find_customers"].lower()
    )
    assert (
        "reaching across india"
        in national_ecom["location_intelligence"]["where_to_find_customers"].lower()
    )


def test_ecommerce_sourcing_guidance_evolves_with_stated_shipping_reach():
    """An ecommerce seller sourcing hyperlocal, shipping nationally, and
    shipping internationally faces genuinely different real constraints (return logistics,
    courier coverage, customs) — sourcing_guidance must reflect that, not just the geography
    label sitting elsewhere in the response."""

    def _sourcing_for(geography):
        plan = build_business_plan(
            business_archetype=_ECOMMERCE_ARCHETYPE,
            market_evidence={
                "available_capital_amount": 40000,
                "available_capital_currency": "INR",
                "customer_type": "Young professionals",
                "geography": geography,
            },
            revenue_assumptions={},
            capital_context=None,
            capital_guidance=None,
            current_stage_label="Idea",
            next_stage_label="Pilot",
            risk_assessment=[],
            startup_description="An online store selling handmade jewellery.",
        )
        return plan["location_intelligence"]["sourcing_guidance"]

    neighbourhood = _sourcing_for("My neighbourhood")
    national = _sourcing_for("Anywhere in India")
    worldwide = _sourcing_for("Online / worldwide")

    assert neighbourhood != national != worldwide
    assert "customs" in worldwide.lower()
    assert "nationwide delivery" in national.lower()
    assert "visit in person" in neighbourhood.lower()


def test_restaurant_scenario_never_fabricates_a_revenue_number_without_operating_days():
    """The exact acceptance scenario: ₹30,000 restaurant, idea stage. Average order
    value and customers/day are supplied but operating days per week is not — the formula must
    report exactly what's missing rather than assume a default."""
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
            "customer_type": "College students near campus",
            "target_market": "Affordable meals near college",
        },
        revenue_assumptions={"price_per_customer_usd": 150, "initial_customers": 30},
        capital_context="You told me you have 30,000 INR available to start with.",
        capital_guidance="Prioritize a small, lean pilot over a full commercial build-out.",
        current_stage_label="Pilot Operation",
        next_stage_label="Early Revenue",
        risk_assessment=_risks(),
    )
    formula = plan["money_plan"]["revenue_formula"]
    assert formula["available"] is False
    assert "operating days per week" in formula["missing_inputs"]
    assert "operating days" in formula["message"].lower()


def test_restaurant_scenario_computes_transparent_formula_when_all_inputs_present():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
            "customer_type": "College students",
            "operating_days_per_week": 6,
        },
        revenue_assumptions={"price_per_customer_usd": 150, "initial_customers": 30},
        capital_context="You told me you have 30,000 INR available to start with.",
        capital_guidance="Prioritize a small, lean pilot over a full commercial build-out.",
        current_stage_label="Pilot Operation",
        next_stage_label="Early Revenue",
        risk_assessment=[],
    )
    formula = plan["money_plan"]["revenue_formula"]
    assert formula["available"] is True
    expected_monthly = 150 * 30 * (6 * 4.33)
    # A genuinely computed value is still rounded to a realistic
    # step (never presented to the paisa) — within 500 of the raw math, not exactly equal to it.
    assert abs(formula["monthly_scenarios"]["expected"] - expected_monthly) <= 500
    assert (
        formula["monthly_scenarios"]["conservative"]
        < formula["monthly_scenarios"]["expected"]
        < formula["monthly_scenarios"]["strong"]
    )
    assert (
        "average order value x customers per day x operating days"
        in formula["formula_description"]
    )


def test_revenue_scenarios_are_realistic_rounded_values_not_fake_precision():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
            "operating_days_per_week": 5,
        },
        revenue_assumptions={"price_per_customer_usd": 137, "initial_customers": 23},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    scenarios = plan["money_plan"]["revenue_formula"]["monthly_scenarios"]
    for value in scenarios.values():
        assert value == round(value / 100) * 100 or value == round(value / 500) * 500


def test_budget_allocation_is_never_shown_without_a_real_stated_capital():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    allocation = plan["money_plan"]["budget_allocation"]
    assert allocation["available"] is False


def test_short_verdict_is_short_and_varies_between_a_new_idea_and_an_established_business():
    """The top summary must be short (roughly one sentence plus an optional action) and
    must genuinely change based on the venture's own stage/track signals, not a fixed template."""
    idea_stage = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance="Some longer capital guidance sentence.",
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    established = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
            "startup_stage": "Growing",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance="Some longer capital guidance sentence.",
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    assert len(idea_stage["short_verdict"]["headline"].split()) <= 45
    assert (
        idea_stage["short_verdict"]["headline"]
        != established["short_verdict"]["headline"]
    )
    # The fuller planning text must still exist somewhere (never deleted) — it just isn't the hero.
    assert idea_stage["business_path"]["recommendation"]


def test_short_verdict_is_a_real_executive_abstract_not_just_a_risk_sentence():
    """The top summary must answer what the business is, who it's for,
    the strongest reason it could work, and what must be validated — not just a strength/risk
    fragment. Must be venture-specific (uses the real startup name and customer) every time."""
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 50000,
            "available_capital_currency": "INR",
            "location_setup": "Home-based",
            "customer_type": "nearby students and working professionals",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance="Some longer capital guidance sentence.",
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        startup_name="FreshBlend",
    )
    headline = plan["short_verdict"]["headline"]
    assert "FreshBlend" in headline
    assert "nearby students and working professionals" in headline
    assert "home-based" in headline.lower()
    assert 20 <= len(headline.split()) <= 55


def test_short_verdict_differs_between_two_same_track_ventures_with_different_products():
    """Master Fix pass regression: a home bakery and a home juice business are both
    physical_local — the abstract must not read as the same template with only the name swapped."""
    bakery = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        startup_description="A home bakery selling custom cakes and pastries.",
        startup_name="SweetCrumb",
    )
    juice = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        startup_description="A home-based fresh juice delivery service.",
        startup_name="Campus Fresh Juice",
    )
    bakery_headline = bakery["short_verdict"]["headline"].replace("SweetCrumb", "")
    juice_headline = juice["short_verdict"]["headline"].replace(
        "Campus Fresh Juice", ""
    )
    assert bakery_headline != juice_headline


def test_short_verdict_differs_by_track_and_customer_never_a_fixed_template():
    a = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 50000,
            "available_capital_currency": "INR",
            "customer_type": "College students",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        startup_name="Campus Fresh Juice",
    )
    b = build_business_plan(
        business_archetype=_DIGITAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 200000,
            "available_capital_currency": "INR",
            "customer_type": "College students",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Building",
        next_stage_label="Pilot",
        risk_assessment=[],
        startup_name="StudyMate AI",
    )
    assert a["short_verdict"]["headline"] != b["short_verdict"]["headline"]
    assert "Campus Fresh Juice" in a["short_verdict"]["headline"]
    assert "StudyMate AI" in b["short_verdict"]["headline"]


_HEALTHCARE_ARCHETYPE = {
    "archetype": "healthcare_service",
    "label": "Healthcare Service",
    "question_track": "physical_local",
    "physical_operations": True,
    "recurring_revenue_assumption_appropriate": False,
}
_LOGISTICS_ARCHETYPE = {
    "archetype": "logistics_delivery",
    "label": "Logistics / Delivery",
    "question_track": "physical_local",
    "physical_operations": True,
    "recurring_revenue_assumption_appropriate": False,
}
_MANUFACTURING_ARCHETYPE = {
    "archetype": "manufacturing_hardware",
    "label": "Manufacturing",
    "question_track": "physical_local",
    "physical_operations": True,
    "recurring_revenue_assumption_appropriate": False,
}


def test_strategic_bottleneck_progresses_through_stages_for_the_same_venture():
    """Idea -> demand, building/MVP -> product, early customers ->
    acquisition, growing -> a track/archetype-specific bottleneck (never a repeat of 'demand')."""
    common = dict(
        business_archetype=_PHYSICAL_ARCHETYPE,
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="x",
        next_stage_label="y",
        risk_assessment=[],
    )
    idea_bottleneck = build_business_plan(
        market_evidence={"startup_stage": "Just an idea"}, **common
    )["strategic_bottleneck"]
    building_bottleneck = build_business_plan(
        market_evidence={"startup_stage": "Building"}, **common
    )["strategic_bottleneck"]
    early_bottleneck = build_business_plan(
        market_evidence={"startup_stage": "Early customers"}, **common
    )["strategic_bottleneck"]
    growing_bottleneck = build_business_plan(
        market_evidence={"startup_stage": "Growing"}, **common
    )["strategic_bottleneck"]

    assert idea_bottleneck["key"] == "demand"
    assert building_bottleneck["key"] == "product"
    assert early_bottleneck["key"] == "acquisition"
    assert growing_bottleneck["key"] not in ("demand",)
    assert (
        len(
            {
                idea_bottleneck["key"],
                building_bottleneck["key"],
                early_bottleneck["key"],
                growing_bottleneck["key"],
            }
        )
        == 4
    )


def test_strategic_bottleneck_differs_across_industries_at_the_same_growing_stage():
    """A growing restaurant's real constraint (capacity) must not be presented identically to a
    growing logistics company's (operations) or a growing SaaS product's (retention)."""

    def _growing_bottleneck(archetype):
        return build_business_plan(
            business_archetype=archetype,
            market_evidence={"startup_stage": "Growing"},
            revenue_assumptions={},
            capital_context=None,
            capital_guidance=None,
            current_stage_label="x",
            next_stage_label="y",
            risk_assessment=[],
        )["strategic_bottleneck"]["key"]

    restaurant_key = _growing_bottleneck(_PHYSICAL_ARCHETYPE)
    logistics_key = _growing_bottleneck(_LOGISTICS_ARCHETYPE)
    digital_key = _growing_bottleneck(_DIGITAL_ARCHETYPE)
    assert restaurant_key == "capacity"
    assert logistics_key == "operations"
    assert digital_key == "retention"
    assert len({restaurant_key, logistics_key, digital_key}) == 3


def test_service_track_revenue_formula_uses_clients_x_price():
    plan = build_business_plan(
        business_archetype=_SERVICE_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={"price_per_customer_usd": 500, "initial_customers": 4},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    formula = plan["money_plan"]["revenue_formula"]
    assert formula["available"] is True
    assert formula["monthly_scenarios"]["expected"] == 2000.0
    assert "clients x average price per client" in formula["formula_description"]


def test_ecommerce_track_revenue_formula_needs_no_operating_days():
    plan = build_business_plan(
        business_archetype=_ECOMMERCE_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={"price_per_customer_usd": 40, "initial_customers": 50},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    formula = plan["money_plan"]["revenue_formula"]
    assert formula["available"] is True
    assert formula["monthly_scenarios"]["expected"] == 2000.0


def test_existing_revenue_business_never_gets_idea_stage_pilot_advice():
    """An existing, revenue-generating juice shop
    (stage='revenue', constraint='improve_existing') was shown capital_guidance's idea-stage
    framing verbatim — "learn whether the concept works ... before committing the rest of this
    capital" — wrong advice for a founder who already has paying customers and asked to improve,
    not validate, the business."""
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 100000,
            "available_capital_currency": "INR",
            "key_constraint": "improve_existing",
        },
        revenue_assumptions={},
        capital_context="You told me you have 100,000 INR available to start with.",
        capital_guidance="Prioritize a small, lean pilot over a full commercial build-out, so you learn whether the concept works before committing the rest of this capital.",
        current_stage_label="Early Revenue",
        next_stage_label="Established & Growing",
        risk_assessment=[],
        current_stage="revenue",
        concise_verdict="You have real revenue, which changes the conversation. Show the revenue is repeatable.",
    )
    recommendation = plan["business_path"]["recommendation"]
    assert "learn whether the concept works" not in recommendation
    assert "real revenue" in recommendation


def test_existing_revenue_business_never_gets_idea_stage_actions_or_roadmap():
    """Acceptance guard: an already-revenue-generating business must get
    improve/expand-framed actions ("review what's working", "test a price change"), never
    idea-stage "start from scratch" language ("deliver to one real client", "get findable")."""
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={"key_constraint": "improve_existing"},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Early Revenue",
        next_stage_label="Established & Growing",
        risk_assessment=[],
        current_stage="revenue",
        concise_verdict="You have real revenue.",
    )
    actions_text = " ".join(a["action"] for a in plan["do_this_first"]).lower()
    # The one step comes from what the founder said they want, never from a stage template.
    assert "growing what you already have" in actions_text
    assert "smallest version" not in actions_text
    assert plan["roadmap"] == []


def test_idea_stage_business_keeps_capital_guidance_budget_scoping():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance="Prioritize a small, lean pilot over a full commercial build-out.",
        current_stage_label="Pilot Operation",
        next_stage_label="Early Revenue",
        risk_assessment=[],
        current_stage="pilot",
        concise_verdict="You have real people engaging with this.",
    )
    assert (
        plan["business_path"]["recommendation"]
        == "Prioritize a small, lean pilot over a full commercial build-out."
    )


def test_break_even_is_never_fabricated_without_cost_inputs():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={"operating_days_per_week": 6},
        revenue_assumptions={"price_per_customer_usd": 150, "initial_customers": 30},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    assert plan["money_plan"]["break_even"]["available"] is False
    assert "fixed" in plan["money_plan"]["break_even"]["text"].lower()


def test_risks_reuse_planning_risk_assessment_in_risk_why_what_shape():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=_risks(3),
    )
    assert len(plan["risks"]) == 3
    for r in plan["risks"]:
        assert set(r) == {"risk", "why_it_matters", "what_you_can_do_now"}
        assert r["risk"]
        assert r["why_it_matters"]
        assert r["what_you_can_do_now"]


def test_risks_capped_at_four():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=_risks(9),
    )
    assert len(plan["risks"]) == 4


def test_blueprint_problem_or_need_uses_the_founders_own_written_description():
    """The restaurant scenario showed
    "Not yet specified" for Problem/Need despite the founder writing a full description, because
    the field previously only read market_evidence.target_market (populated from confirmed
    customer-segment chips, a WHO signal, not a problem statement)."""
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        startup_description="I want to start a small restaurant near my college with a limited budget.",
    )
    assert (
        plan["blueprint"]["problem_or_need"]
        == "I want to start a small restaurant near my college with a limited budget."
    )


def test_founder_situation_reflects_solo_and_part_time_without_penalizing_it():
    """A solo, part-time founder must be shown
    as a plain fact ("Solo · Part-time"), never as a deficiency."""
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "team_setup": "Solo",
            "time_commitment": "Part-time",
            "geography": "Near college",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    assert plan["founder_situation"] == "Solo · Part-time"
    assert plan["location_context"] == "Near college"
    text = _all_founder_facing_text(plan)
    assert "incomplete team" not in text
    assert "partial team" not in text


def test_founder_situation_is_none_when_not_supplied_never_guessed():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    assert plan["founder_situation"] is None


def test_recurring_revenue_model_appropriate_flag_is_false_for_physical_track():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    assert plan["recurring_revenue_model_appropriate"] is False


def test_blueprint_never_fabricates_target_customer_when_not_supplied():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
    )
    assert "not yet" in plan["blueprint"]["target_customer"].lower()


# ---------------------------------------------------------------------------
# Acceptance guards. These assert the exact
# forbidden outputs the juice-shop scenario surfaced can never appear again, across
# every founder-facing field this module produces (do_this_first, roadmap, checklist).
# ---------------------------------------------------------------------------
_FORBIDDEN_PHRASES = [
    "letter of intent",
    " loi ",
    "kitchen manager",
    "in-app messaging",
    "organizer analytics",
    "partial team",
    "incomplete team",
    "signed commitment",
    "prototype",
    "mvp",
]


def _all_founder_facing_text(plan: dict) -> str:
    parts = [plan["business_path"]["recommendation"] or ""]
    parts += [item["advantage"] for item in plan["why_this_could_work"]]
    parts += plan["what_to_check"]
    for item in plan["do_this_first"]:
        parts += [item["action"], item["why"], item["done"]]
    for week in plan["roadmap"]:
        parts += [week["goal"], week["expected_outcome"], *week["actions"]]
    for values in plan["checklist"].values():
        parts += values
    for key, values in plan.get("what_you_need", {}).items():
        if key == "compliance_note":
            parts.append(values)
        else:
            parts += values
    return " ".join(parts).lower()


def test_founder_declared_idea_stage_is_never_silently_overridden_by_evidence_derived_pilot_stage():
    """The exact, repeatedly-reported bug: a founder who
    selected "Just an idea" was shown "Pilot Operation" as their current stage (and consequently
    "you have real people engaging with this, which most ideas never reach") purely because their
    evidence answers, taken alone, looked more advanced. The founder's own declared stage must win
    everywhere: the displayed label, the established-vs-new bucketing for actions/roadmap, and the
    choice of recommendation text."""
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={"startup_stage": "Just an idea"},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance="Prioritize a small, lean pilot over a full commercial build-out.",
        # Evidence-derived signals disagree — this is exactly what happened live: the rubric
        # answers implied "pilot"/"revenue" while the founder said "idea."
        current_stage_label="Pilot Operation",
        next_stage_label="Early Revenue",
        current_stage="revenue",
        concise_verdict="You have real people engaging with this, which most ideas never reach.",
        risk_assessment=[],
    )
    assert plan["current_stage_label"] == "Idea"
    assert plan["next_stage_label"] == "Validating"
    assert "most ideas never reach" not in (
        plan["business_path"]["recommendation"] or ""
    )
    assert "Prioritize a small, lean pilot" in plan["business_path"]["recommendation"]


def test_founder_declared_growing_stage_is_never_downgraded_to_idea_by_a_weak_evidence_dimension():
    """The reverse direction of the same bug: an existing, growing business must never be treated
    as idea-stage just because one rubric answer is weak."""
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={"startup_stage": "Growing"},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance="Prioritize a small, lean pilot over a full commercial build-out.",
        current_stage_label="Idea",  # evidence signal disagrees, in the other direction
        next_stage_label="Pilot",
        current_stage="idea",
        concise_verdict="You have real revenue, which changes the conversation.",
        risk_assessment=[],
    )
    assert plan["current_stage_label"] == "Growing"
    assert plan["next_stage_label"] is None
    assert "real revenue" in plan["business_path"]["recommendation"]


def test_physical_track_risks_never_include_the_software_prototype_risk():
    """The exact live defect found in the own
    juice-shop run: planning.risks() includes a "technical" category risk ("There's a core
    technical uncertainty you haven't resolved" / "Prototype the riskiest technical assumption
    before broadening scope.") purely because product_maturity is a missing-evidence dimension at
    idea stage — true for every business type, software or not. Must never reach a physical/
    service/ecommerce founder's risk list; the literal word "Prototype" is on the explicit
    forbidden-phrase list for those tracks."""
    from app.analysis.planning import risks as planning_risks

    funding = {"missing_evidence": ["product_maturity", "team_completeness"]}
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=planning_risks(funding, None),
    )
    risk_text = " ".join(
        f"{r['risk']} {r['what_you_can_do_now']}" for r in plan["risks"]
    ).lower()
    assert "prototype" not in risk_text
    assert (
        "capability owner" not in risk_text
    )  # execution_team — never penalizes a solo founder


def test_digital_track_keeps_the_technical_risk_since_a_software_prototype_is_actually_relevant():
    from app.analysis.planning import risks as planning_risks

    funding = {"missing_evidence": ["product_maturity"]}
    plan = build_business_plan(
        business_archetype=_DIGITAL_ARCHETYPE,
        market_evidence={},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=planning_risks(funding, None),
    )
    risk_text = " ".join(r["risk"] for r in plan["risks"]).lower()
    assert "technical uncertainty" in risk_text


def test_juice_shop_scenario_never_contains_any_forbidden_cross_domain_phrase():
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 50000,
            "available_capital_currency": "INR",
            "key_constraint": "dont_know_how_to_start",
        },
        revenue_assumptions={},
        capital_context="You told me you have 50,000 INR available to start with.",
        capital_guidance="Prioritize a small, lean pilot over a full commercial build-out.",
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        current_stage="idea",
        startup_description="I am a college student and I want to start a small juice shop near my college as a part-time side business.",
    )
    text = _all_founder_facing_text(plan)
    for phrase in _FORBIDDEN_PHRASES:
        assert phrase not in text, (
            f"forbidden phrase leaked into juice shop plan: {phrase!r}"
        )


def test_saas_scenario_do_this_first_never_contains_physical_business_language():
    plan = build_business_plan(
        business_archetype=_DIGITAL_ARCHETYPE,
        market_evidence={
            "available_capital_amount": 300000,
            "available_capital_currency": "INR",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        current_stage="idea",
    )
    text = _all_founder_facing_text(plan)
    for phrase in ("ingredients", "footfall", "supplier", "storefront", "menu"):
        assert phrase not in text


def test_service_scenario_never_recommends_saas_capability_or_team_building():
    plan = build_business_plan(
        business_archetype=_SERVICE_ARCHETYPE,
        market_evidence={"key_constraint": "need_customers"},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        current_stage="idea",
    )
    text = _all_founder_facing_text(plan)
    for phrase in ("cloud", "app store", "hire a co-founder", "recruit"):
        assert phrase not in text


def test_top_risk_is_never_a_dimension_the_founder_has_already_strongly_confirmed():
    """Real bug found via a live 5-scenario founder-output audit: an operating, revenue-generating
    juice shop (customer_pain_evidence confirmed_positive, severity 2) still surfaced "You haven't
    confirmed this problem is real yet" as its #1 risk, because the old `_build_risks` fallback
    (no risk was literally "high") used raw definition order, not evidence order, once nothing
    qualified as "high" — silently ranking an already-resolved dimension first. See
    app.analysis.planning.risks' `confirmed_strong` set and this module's `_SEVERITY_RANK`."""
    from app.analysis.planning import risks as planning_risks

    funding_assessment = {
        "missing_evidence": ["competitive_differentiation"],
        "breakdown": [
            {
                "dimension": "customer_pain_evidence",
                "state": "confirmed_positive",
                "raw_score": 2,
            },
            {
                "dimension": "competitive_differentiation",
                "state": "not_sure_yet",
                "raw_score": 0,
            },
        ],
    }
    risk_assessment = planning_risks(
        funding_assessment, None, business_archetype=_PHYSICAL_ARCHETYPE
    )
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={"startup_stage": "Growing"},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Growing",
        next_stage_label=None,
        risk_assessment=risk_assessment,
        current_stage="revenue",
    )
    assert plan["risks"][0]["risk"] != "You haven't confirmed this problem is real yet"
    assert (
        plan["risks"][0]["risk"]
        == "You don't have a clear reason yet why customers would pick you over the alternatives (differentiation)"
    )


def test_same_business_different_stage_gets_a_different_strategic_question():
    """The same physical_local venture at idea vs
    established stage must ask a fundamentally different question — "should this exist at all" vs
    "what's constraining growth" — never the same sentence with a few words changed."""
    idea_plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={"startup_stage": "Idea"},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        current_stage="idea",
    )
    established_plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={"startup_stage": "Growing"},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Growing",
        next_stage_label=None,
        risk_assessment=[],
        current_stage="revenue",
    )
    assert idea_plan["strategic_question"] != established_plan["strategic_question"]
    assert "before you commit" in idea_plan["strategic_question"]
    assert "limiting" in established_plan["strategic_question"]


def test_same_business_different_stage_gets_different_what_to_check_not_location_scouting_advice():
    """Real bug found via a live 5-scenario founder-output audit: an operating, revenue-generating
    juice shop was still told to "check how many people actually pass your intended location" —
    location-scouting advice for a business that has already opened and is already running there."""
    established_plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={
            "startup_stage": "Growing",
            "geography": "Chennai, Tamil Nadu",
        },
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Growing",
        next_stage_label=None,
        risk_assessment=[],
        current_stage="revenue",
    )
    text = " ".join(established_plan["what_to_check"])
    assert "intended location" not in text
    assert "Repeat-visit rate" in text


def test_roadmap_never_repeats_do_this_first_sentences_verbatim():
    """Real duplication found via a full founder-journey audit: the 30-Day Roadmap's weeks 1-3
    used to restate `do_this_first`'s exact action/done sentences under different labels — the same
    three sentences shown twice, back to back, on the same page. The roadmap must add sequencing
    value (which week each step belongs to), not repeat the step itself."""
    plan = build_business_plan(
        business_archetype=_PHYSICAL_ARCHETYPE,
        market_evidence={"startup_stage": "Idea"},
        revenue_assumptions={},
        capital_context=None,
        capital_guidance=None,
        current_stage_label="Idea",
        next_stage_label="Pilot",
        risk_assessment=[],
        current_stage="idea",
    )
    do_this_first_actions = {item["action"] for item in plan["do_this_first"]}
    do_this_first_done = {item["done"] for item in plan["do_this_first"]}
    for week in plan["roadmap"][:3]:
        for action in week["actions"]:
            assert action not in do_this_first_actions
        assert week["expected_outcome"] not in do_this_first_done


from app.ml.business_archetype import detect_business_archetype

_LOCATION_PLAN_DEFAULTS = dict(
    capital_context=None,
    capital_guidance=None,
    current_stage_label="Idea",
    next_stage_label="Pilot",
    risk_assessment=[],
)


def _location_plan_for(
    description: str,
    customer: str,
    geography: str,
    key_constraint: str = "need_customers",
) -> dict:
    archetype = detect_business_archetype(description, customer)
    market_evidence = {
        "available_capital_amount": 50000,
        "available_capital_currency": "INR",
        "customer_type": customer,
        "startup_stage": "idea",
        "geography": geography,
        "key_constraint": key_constraint,
    }
    return build_business_plan(
        business_archetype=archetype,
        market_evidence=market_evidence,
        revenue_assumptions={},
        startup_description=description,
        startup_name="TestVenture",
        **_LOCATION_PLAN_DEFAULTS,
    )


def test_juice_business_gets_concrete_place_types_not_generic_location_advice():
    plan = _location_plan_for(
        "A fresh juice and smoothie stall near a college campus.",
        "college students",
        "My city",
    )
    where = plan["location_intelligence"]["where_to_find_customers"].lower()
    # Matches the specification's "good output" example almost exactly.
    assert any(place in where for place in ("college", "office", "gym", "residential"))
    assert where != "choose a suitable location"


def test_juice_and_repair_get_different_where_to_find_customers():
    juice = _location_plan_for(
        "A fresh juice and smoothie stall near a college campus.",
        "college students",
        "My city",
    )
    repair = _location_plan_for(
        "A mobile phone and laptop repair service that visits customers at home.",
        "phone owners",
        "My city",
    )
    assert (
        juice["location_intelligence"]["where_to_find_customers"]
        != repair["location_intelligence"]["where_to_find_customers"]
    )


def test_sourcing_guidance_present_for_physical_business_absent_for_software():
    juice = _location_plan_for(
        "A fresh juice and smoothie stall near a college campus.",
        "college students",
        "My city",
    )
    software = _location_plan_for(
        "An AI study assistant app for engineering students.",
        "engineering students",
        "Online / worldwide",
    )
    assert juice["location_intelligence"]["sourcing_guidance"]
    assert (
        "market" in juice["location_intelligence"]["sourcing_guidance"].lower()
        or "supplier" in juice["location_intelligence"]["sourcing_guidance"].lower()
    )
    assert software["location_intelligence"]["sourcing_guidance"] is None


def test_sourcing_guidance_never_names_a_specific_shop_or_price():
    juice = _location_plan_for(
        "A fresh juice and smoothie stall near a college campus.",
        "college students",
        "My city",
    )
    text = juice["location_intelligence"]["sourcing_guidance"]
    assert "₹" not in text and "Rs." not in text
    # No digit-led price/address-shaped tokens (e.g. "123 Main St", "₹50/kg").
    assert not any(char.isdigit() for char in text)


def test_location_affects_the_number_one_recommendation_for_need_customers():
    juice = _location_plan_for(
        "A fresh juice and smoothie stall near a college campus.",
        "college students",
        "My city",
    )
    action = juice["do_this_first"][0]["action"].lower()
    assert any(place in action for place in ("college", "office", "gym", "residential"))


def test_digital_business_gets_online_reach_not_forced_local_advice():
    software = _location_plan_for(
        "An AI study assistant app for engineering students.",
        "engineering students",
        "Online / worldwide",
    )
    where = software["location_intelligence"]["where_to_find_customers"].lower()
    assert (
        "online" in where
        or "reached online" in where
        or "not a physical location" in where
        or "physical location" in where
    )
    assert (
        software["location_intelligence"]["recommended_operating_scope"]
        == "india_wide_or_online"
    )


def test_physical_business_scope_recommendation_is_local_or_city():
    juice = _location_plan_for(
        "A fresh juice and smoothie stall near a college campus.",
        "college students",
        "My city",
    )
    assert (
        juice["location_intelligence"]["recommended_operating_scope"] == "local_or_city"
    )


def test_blueprint_surfaces_location_intelligence_fields():
    juice = _location_plan_for(
        "A fresh juice and smoothie stall near a college campus.",
        "college students",
        "My city",
    )
    assert juice["blueprint"]["where_to_find_customers"]
    assert juice["blueprint"]["sourcing_guidance"]
