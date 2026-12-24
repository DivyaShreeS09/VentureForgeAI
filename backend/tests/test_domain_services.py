"""Tests for the deterministic analysis steps: market intelligence, competitor analysis,
customer persona, and business model. Each must never fabricate a fact absent from its inputs —
these tests assert that missing evidence is reported as a gap, not silently invented.
"""

import json

from app.analysis.business_model import generate_business_model
from app.analysis.competitors import generate_competitor_analysis
from app.analysis.market import generate_market_analysis
from app.analysis.personas import generate_customer_persona

# --- Market Intelligence Agent -------------------------------------------------------------


def test_market_analysis_flags_missing_evidence_when_nothing_submitted():
    result = generate_market_analysis(
        industry_prediction=None, funding_assessment={}, market_evidence={}
    )
    assert "target_market" in result["evidence_gaps"]
    assert "geography" in result["evidence_gaps"]
    assert result["confidence"] == "low"


def test_market_analysis_never_invents_a_market_size_number():
    result = generate_market_analysis(
        industry_prediction={"predicted_industry": "fintech", "is_uncertain": False},
        funding_assessment={"breakdown": []},
        market_evidence={"target_market": "SMB payments", "geography": "USA"},
    )
    serialized = json.dumps(result)
    assert "$" not in serialized  # no invented dollar figure anywhere in the output
    assert "billion" not in serialized.lower() and "million" not in serialized.lower()


def test_market_analysis_quotes_available_capital_verbatim_never_converts():
    """The founder's own stated capital must be quoted back
    exactly as given — never converted to another currency or used in arithmetic here."""
    result = generate_market_analysis(
        industry_prediction=None,
        funding_assessment={},
        market_evidence={
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
        },
    )
    assert result["available_capital_amount"] == 30000
    assert result["available_capital_currency"] == "INR"
    assert "30,000" in result["capital_context"]
    assert "INR" in result["capital_context"]
    assert "available_capital" not in result["evidence_gaps"]


def test_market_analysis_flags_missing_capital_as_a_gap():
    result = generate_market_analysis(
        industry_prediction=None, funding_assessment={}, market_evidence={}
    )
    assert "available_capital" in result["evidence_gaps"]
    assert result["available_capital_amount"] is None


def test_market_analysis_capital_guidance_is_archetype_aware_not_a_fabricated_number():
    """Capital is planning context, never a fabricated
    cost estimate — the guidance sentence must reflect the business's question_track (physical vs
    digital vs ecommerce vs service) and must never claim a specific rent/inventory/tooling price
    this system has no real data on."""
    physical = generate_market_analysis(
        industry_prediction=None,
        funding_assessment={},
        market_evidence={
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
        },
        business_archetype={"archetype": "restaurant_food_beverage"},
    )
    assert "pilot" in physical["capital_guidance"].lower()
    assert "30,000 INR" in physical["capital_guidance"]

    digital = generate_market_analysis(
        industry_prediction=None,
        funding_assessment={},
        market_evidence={
            "available_capital_amount": 30000,
            "available_capital_currency": "INR",
        },
        business_archetype={"archetype": "software_saas"},
    )
    assert digital["capital_guidance"] != physical["capital_guidance"]
    assert "$" not in digital["capital_guidance"]


def test_market_analysis_capital_guidance_differs_by_budget_tier_not_just_the_number():
    """regression: `capital_guidance` used to be the
    exact same strategy sentence regardless of whether the founder had ₹20,000 or ₹10,000,000 —
    only the quoted amount changed. The actual posture (validate-only vs small pilot vs fuller
    launch vs parallel-test) must now differ by order-of-magnitude budget tier, for the same
    business/track."""
    guidance_by_budget = {}
    for amount in (20000, 50000, 200000, 1000000):
        result = generate_market_analysis(
            industry_prediction=None,
            funding_assessment={},
            market_evidence={
                "available_capital_amount": amount,
                "available_capital_currency": "INR",
            },
            business_archetype={"archetype": "restaurant_food_beverage"},
        )
        guidance_by_budget[amount] = result["capital_guidance"]

    values = list(guidance_by_budget.values())
    assert len(set(values)) == len(values), (
        f"capital_guidance did not vary by budget tier: {guidance_by_budget}"
    )
    assert "validation budget" in guidance_by_budget[20000].lower()
    assert "parallel test" in guidance_by_budget[1000000].lower()


def test_market_analysis_capital_guidance_present_even_without_capital_stated():
    result = generate_market_analysis(
        industry_prediction=None, funding_assessment={}, market_evidence={}
    )
    assert result["capital_guidance"]


def test_market_analysis_uses_higher_confidence_with_more_evidence():
    low = generate_market_analysis(
        industry_prediction=None, funding_assessment={}, market_evidence={}
    )
    high = generate_market_analysis(
        industry_prediction={"predicted_industry": "fintech", "is_uncertain": False},
        funding_assessment={"breakdown": []},
        market_evidence={
            "target_market": "SMBs",
            "geography": "USA",
            "customer_type": "B2B",
            "startup_stage": "growth",
        },
    )
    assert low["confidence"] == "low"
    assert high["confidence"] == "medium"


# --- Competitor Analysis Agent --------------------------------------------------------------


def test_competitor_analysis_echoes_user_named_competitors_as_unverified():
    result = generate_competitor_analysis(
        known_competitors=["Acme Corp"], industry_prediction=None
    )
    assert result["entries"][0]["competitor_or_alternative"] == "Acme Corp"
    assert result["entries"][0]["confidence"] == "low"
    assert "not independently verified" in result["entries"][0]["category"]


def test_competitor_analysis_falls_back_to_generic_categories_when_none_named():
    result = generate_competitor_analysis(
        known_competitors=[], industry_prediction={"predicted_industry": "saas"}
    )
    assert len(result["entries"]) == 3
    for entry in result["entries"]:
        assert "category" in entry["category"] or "categor" in entry["category"]


def test_competitor_analysis_never_invents_a_specific_pricing_or_market_share_number():
    result = generate_competitor_analysis(
        known_competitors=["Acme Corp"], industry_prediction=None
    )
    serialized = json.dumps(result).lower()
    # The disclaimer legitimately discusses these concepts by name; what must never appear is an
    # invented numeric figure (a dollar amount or a percentage) attached to them.
    import re

    assert not re.search(r"\$\s?\d", serialized)
    assert not re.search(r"\d+(\.\d+)?\s?%", serialized)


def test_competitor_analysis_prefers_confident_archetype_over_misclassified_industry():
    # Same dilution bug as planning.py (see test_student3.py) — "juice shop near my college" reads
    # as "education" to the trained classifier; the archetype layer must override it here too.
    misclassified_industry = {"predicted_industry": "education", "is_uncertain": False}
    confident_archetype = {
        "archetype": "restaurant_food_beverage",
        "label": "Restaurant / Food & Beverage",
        "confidence": 0.9,
        "is_uncertain": False,
    }
    result = generate_competitor_analysis(
        known_competitors=[],
        industry_prediction=misclassified_industry,
        business_archetype=confident_archetype,
    )
    serialized = json.dumps(result).lower()
    assert "education" not in serialized
    assert "restaurant / food & beverage" in serialized


# --- Customer Persona Agent ------------------------------------------------------------------


def test_customer_persona_marks_unknown_fields_when_no_evidence():
    result = generate_customer_persona(market_evidence={}, industry_prediction=None)
    persona = result["personas"][0]
    assert (
        persona["pain_point"]
        == "unknown — no direct evidence of a specific pain point was submitted"
    )
    assert (
        "pain_point" not in persona["field_provenance"]
        or persona["field_provenance"]["pain_point"] == "unknown"
    )


def test_customer_persona_never_invents_demographics():
    result = generate_customer_persona(
        market_evidence={"customer_type": "clinic administrators"},
        industry_prediction=None,
    )
    serialized = json.dumps(result).lower()
    for forbidden in ("age:", "income:", "years old"):
        assert forbidden not in serialized


def test_customer_persona_uses_evidence_backed_customer_type_when_provided():
    result = generate_customer_persona(
        market_evidence={"customer_type": "clinic administrators"},
        industry_prediction=None,
    )
    persona = result["personas"][0]
    assert persona["customer_type"] == "clinic administrators"


def test_customer_persona_prospective_traits_differ_by_business_track():
    """At idea stage (no customer_type submitted), every persona previously
    converged on the same flat "unknown — requires customer interviews" text for pain_point/
    decision_criteria/etc regardless of business type. `prospective_persona_traits` must reason
    from the actual business track and clearly disclose itself as a hypothesis, not a verified
    finding — a juice shop and an AI study app must get different buyer psychology."""
    juice_archetype = {
        "archetype": "restaurant_food_beverage",
        "confidence": 0.9,
        "is_uncertain": False,
    }
    digital_archetype = {
        "archetype": "education",
        "confidence": 0.9,
        "is_uncertain": False,
        "question_track": "digital",
    }

    juice_result = generate_customer_persona(
        market_evidence={}, industry_prediction=None, business_archetype=juice_archetype
    )
    digital_result = generate_customer_persona(
        market_evidence={},
        industry_prediction=None,
        business_archetype=digital_archetype,
    )

    juice_persona = juice_result["personas"][0]
    digital_persona = digital_result["personas"][0]
    assert juice_persona["persona_type"] == "prospective"
    assert (
        juice_persona["prospective_persona_traits"]
        != digital_persona["prospective_persona_traits"]
    )
    assert "hypothesis" in juice_persona["prospective_evidence_status"].lower()
    assert (
        "impulse"
        in juice_persona["prospective_persona_traits"]["why_they_would_buy"].lower()
    )


def test_customer_persona_with_real_customer_type_is_marked_evidence_backed_not_prospective():
    result = generate_customer_persona(
        market_evidence={"customer_type": "clinic administrators"},
        industry_prediction=None,
    )
    assert result["personas"][0]["persona_type"] == "evidence-backed"


def test_customer_persona_prefers_confident_archetype_over_misclassified_industry():
    # No customer_type submitted, so the persona falls back to the industry-inference branch —
    # this is exactly the branch that used to leak "education" for a juice shop near a college.
    misclassified_industry = {"predicted_industry": "education", "is_uncertain": False}
    confident_archetype = {
        "archetype": "restaurant_food_beverage",
        "label": "Restaurant / Food & Beverage",
        "confidence": 0.9,
        "is_uncertain": False,
    }
    result = generate_customer_persona(
        market_evidence={},
        industry_prediction=misclassified_industry,
        business_archetype=confident_archetype,
    )
    persona = result["personas"][0]
    assert "education" not in persona["role_or_context"].lower()
    assert "restaurant / food & beverage" in persona["role_or_context"].lower()


# --- Business Model Agent --------------------------------------------------------------------


def test_business_model_marks_missing_revenue_streams_when_no_assumptions():
    result = generate_business_model(
        startup_description="A tool for X.",
        market_evidence={},
        revenue_estimate={"available": False},
        funding_assessment={"breakdown": []},
    )
    assert "unknown" in result["revenue_streams"]
    assert "revenue_streams" in result["evidence_gaps"]


def test_business_model_never_invents_cac_or_ltv_numbers():
    result = generate_business_model(
        startup_description="A tool for X.",
        market_evidence={},
        revenue_estimate={"available": False},
        funding_assessment={"breakdown": []},
    )
    serialized = json.dumps(result).lower()
    assert "cac:" not in serialized
    assert "ltv:" not in serialized


def test_business_model_value_proposition_is_first_sentence_of_description():
    result = generate_business_model(
        startup_description="A telehealth platform for chronic care. It connects patients with clinicians.",
        market_evidence={},
        revenue_estimate={"available": False},
        funding_assessment={"breakdown": []},
    )
    assert result["value_proposition"] == "A telehealth platform for chronic care."
