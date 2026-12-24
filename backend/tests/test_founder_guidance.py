from app.analysis.founder_guidance import (
    build_founder_guidance_items,
    finalize_priority,
    score_item,
)


def _breakdown_item(dimension, label, state, raw_score, weight, scale_description):
    return {
        "dimension": dimension,
        "label": label,
        "state": state,
        "raw_score": raw_score,
        "max_score": 2,
        "weight": weight,
        "weighted_contribution": 0.0,
        "scale_description": scale_description,
    }


def test_confirmed_positive_severity_2_is_strength():
    funding = {
        "breakdown": [
            _breakdown_item(
                "problem_clarity",
                "Problem Clarity",
                "confirmed_positive",
                2,
                0.14,
                "Specific, well-defined problem",
            )
        ]
    }
    items = build_founder_guidance_items(funding)
    assert items[0]["category"] == "strength"


def test_confirmed_positive_severity_1_is_improvement_opportunity():
    funding = {
        "breakdown": [
            _breakdown_item(
                "problem_clarity",
                "Problem Clarity",
                "confirmed_positive",
                1,
                0.14,
                "Problem stated but broad",
            )
        ]
    }
    items = build_founder_guidance_items(funding)
    assert items[0]["category"] == "improvement_opportunity"


def test_not_sure_yet_is_always_discovery_question():
    funding = {
        "breakdown": [
            _breakdown_item(dim, dim, "not_sure_yet", 0, 0.1, "x")
            for dim in (
                "problem_clarity",
                "customer_pain_evidence",
                "market_size_evidence",
                "product_maturity",
                "traction",
                "revenue_model_clarity",
                "team_completeness",
                "competitive_differentiation",
            )
        ]
    }
    items = build_founder_guidance_items(funding)
    assert all(item["category"] == "discovery_question" for item in items)


def test_not_applicable_dimension_produces_no_item():
    funding = {
        "breakdown": [
            _breakdown_item(
                "traction",
                "Traction",
                "not_applicable",
                None,
                0.0,
                "Not applicable to this venture",
            )
        ]
    }
    assert build_founder_guidance_items(funding) == []


def test_confirmed_negative_never_maps_to_confirmed_risk_for_any_of_the_8_dimensions():
    dims = [
        "problem_clarity",
        "customer_pain_evidence",
        "market_size_evidence",
        "product_maturity",
        "traction",
        "revenue_model_clarity",
        "team_completeness",
        "competitive_differentiation",
    ]
    funding = {
        "breakdown": [
            _breakdown_item(dim, dim, "confirmed_negative", 0, 0.1, "x") for dim in dims
        ]
    }
    items = build_founder_guidance_items(funding)
    assert all(item["category"] != "confirmed_risk" for item in items)


def test_stage_softens_language_without_changing_category():
    funding = {
        "breakdown": [
            _breakdown_item(
                "traction",
                "Traction",
                "confirmed_negative",
                0,
                0.14,
                "No users/customers",
            )
        ]
    }
    idea_stage = build_founder_guidance_items(
        funding, market_evidence={"startup_stage": "Idea"}
    )[0]
    growth_stage = build_founder_guidance_items(
        funding, market_evidence={"startup_stage": "Growth"}
    )[0]
    assert (
        idea_stage["category"] == growth_stage["category"] == "validation_opportunity"
    )
    assert "completely normal this early on" in idea_stage["why_it_matters"]
    assert "completely normal this early on" not in growth_stage["why_it_matters"]


def test_priority_is_deterministic_and_1_indexed():
    funding = {
        "breakdown": [
            _breakdown_item(
                "traction",
                "Traction",
                "confirmed_negative",
                0,
                0.14,
                "No users/customers",
            ),
            _breakdown_item(
                "problem_clarity",
                "Problem Clarity",
                "confirmed_positive",
                2,
                0.14,
                "Specific, well-defined problem",
            ),
        ]
    }
    items = build_founder_guidance_items(funding)
    priorities = sorted(item["priority"] for item in items)
    assert priorities == list(range(1, len(items) + 1))
    # A validation_opportunity item must outrank a strength item.
    by_category = {item["category"]: item for item in items}
    assert (
        by_category["validation_opportunity"]["priority"]
        < by_category["strength"]["priority"]
    )


def test_required_fields_present_on_every_item():
    funding = {
        "breakdown": [
            _breakdown_item(
                "traction",
                "Traction",
                "confirmed_negative",
                0,
                0.14,
                "No users/customers",
            )
        ]
    }
    required = {
        "dimension",
        "category",
        "status",
        "title",
        "observation",
        "why_it_matters",
        "next_step",
        "example",
        "priority",
        "evidence_state",
        "source",
    }
    item = build_founder_guidance_items(funding)[0]
    assert required <= set(item)
    assert item["source"] == "deterministic"


def test_finalize_priority_does_not_mutate_input_items():
    original = [
        {"dimension": "a", "category": "strength", "_weight": 0.1, "priority": 0}
    ]
    result = finalize_priority(original, strip_internal=True)
    assert "_weight" in original[0]  # input untouched
    assert "_weight" not in result[0]
    assert result[0] is not original[0]


def test_score_item_ranks_confirmed_risk_above_strength():
    assert score_item("confirmed_risk", 0.0) > score_item("strength", 1.0)


def test_confidently_physical_venture_never_sees_prototype_or_mvp_language():
    """A restaurant founder who
    confirms "a small-scale or trial version" for product_maturity previously got back "You have a
    prototype or MVP" / "Get it in front of one more real user" — software jargon shown as literal
    top-priority advice to someone opening a physical restaurant."""
    funding = {
        "breakdown": [
            _breakdown_item(
                "product_maturity",
                "Product Maturity",
                "confirmed_positive",
                1,
                0.14,
                "Small-scale version running",
            )
        ]
    }
    physical_archetype = {
        "archetype": "restaurant_food_beverage",
        "confidence": 0.9,
        "is_uncertain": False,
        "physical_operations": True,
    }
    item = build_founder_guidance_items(funding, business_archetype=physical_archetype)[
        0
    ]
    assert "prototype" not in item["title"].lower()
    assert "mvp" not in item["title"].lower()
    assert "mvp" not in item["why_it_matters"].lower()


def test_uncertain_or_low_confidence_physical_signal_keeps_default_product_maturity_content():
    funding = {
        "breakdown": [
            _breakdown_item(
                "product_maturity",
                "Product Maturity",
                "confirmed_positive",
                1,
                0.14,
                "Prototype built",
            )
        ]
    }
    uncertain_physical = {
        "archetype": "restaurant_food_beverage",
        "confidence": 0.3,
        "is_uncertain": True,
        "physical_operations": True,
    }
    item = build_founder_guidance_items(funding, business_archetype=uncertain_physical)[
        0
    ]
    assert item["title"] == "You have a prototype or MVP."


def test_digital_venture_keeps_prototype_or_mvp_language():
    funding = {
        "breakdown": [
            _breakdown_item(
                "product_maturity",
                "Product Maturity",
                "confirmed_positive",
                1,
                0.14,
                "Prototype built",
            )
        ]
    }
    digital_archetype = {
        "archetype": "software_saas",
        "confidence": 0.9,
        "is_uncertain": False,
        "physical_operations": False,
    }
    item = build_founder_guidance_items(funding, business_archetype=digital_archetype)[
        0
    ]
    assert item["title"] == "You have a prototype or MVP."


def test_professional_service_venture_never_sees_prototype_or_mvp_language():
    """Founder Value & Output Quality Red Team Audit regression: a marketing consultancy
    (archetype='professional_service') is neither physical_operations=True (so never hit the
    restaurant/hardware override) nor software — "You have a prototype or MVP" is equally wrong
    here as it is for a restaurant, but was still shown verbatim to a consultancy founder."""
    funding = {
        "breakdown": [
            _breakdown_item(
                "product_maturity",
                "Product Maturity",
                "confirmed_positive",
                1,
                0.14,
                "Delivered to one early client",
            )
        ]
    }
    service_archetype = {
        "archetype": "professional_service",
        "confidence": 0.9,
        "is_uncertain": False,
        "physical_operations": False,
    }
    item = build_founder_guidance_items(funding, business_archetype=service_archetype)[
        0
    ]
    assert "prototype" not in item["title"].lower()
    assert "mvp" not in item["title"].lower()
    assert "mvp" not in item["why_it_matters"].lower()


def test_physical_override_uses_archetype_neutral_wording_not_food_specific():
    """A hardware/robotics founder (physical_operations=True but not a restaurant) must not see
    food-specific phrasing like "pop-up" or "limited-menu day" in their guidance."""
    funding = {
        "breakdown": [
            _breakdown_item(
                "product_maturity",
                "Product Maturity",
                "confirmed_positive",
                1,
                0.14,
                "Small-scale version running",
            )
        ]
    }
    hardware_archetype = {
        "archetype": "manufacturing_hardware",
        "confidence": 0.9,
        "is_uncertain": False,
        "physical_operations": True,
    }
    item = build_founder_guidance_items(funding, business_archetype=hardware_archetype)[
        0
    ]
    for banned in ("pop-up", "menu", "stall"):
        assert banned not in item["why_it_matters"].lower()
