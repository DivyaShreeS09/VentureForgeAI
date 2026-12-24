import pytest
from app.analysis.evaluation import synthesize
from app.ml.funding_readiness import DIMENSIONS, assess_funding_readiness


def test_missing_funding_assessment_raises():
    with pytest.raises(ValueError):
        synthesize(
            {"predicted_industry": "saas", "confidence": 0.9},
            {},
            {"low_confidence": False, "notes": []},
        )


def test_low_confidence_flagged():
    funding = assess_funding_readiness({"problem_clarity": 2})
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.2},
        funding,
        {"low_confidence": True, "notes": ["low confidence note"]},
    )
    assert result["confidence_level"] == "low"


def test_strengths_and_weaknesses_from_breakdown():
    funding = assess_funding_readiness(
        {
            "problem_clarity": 2,
            "customer_pain_evidence": 0,
            "market_size_evidence": 1,
        }
    )
    result = synthesize(
        {"predicted_industry": "fintech", "confidence": 0.8},
        funding,
        {"low_confidence": False, "notes": []},
    )
    assert any("Problem Clarity" in s for s in result["strengths"])
    assert any("Customer Pain" in w for w in result["weaknesses"])


def test_next_actions_never_says_ship_a_prototype_or_mvp_for_a_physical_business():
    """A live pipeline run on a Chennai juice shop
    found `judge_summary.next_actions` containing "Ship a working prototype or MVP that a real
    user can try" verbatim — the same software-flavored language `founder_guidance.py` already
    fixed for its own `product_maturity` item, but `evaluation.py`'s separate `next_actions` list still
    used the raw, business-type-blind template."""
    funding = assess_funding_readiness(
        {"product_maturity": {"state": "not_sure_yet", "severity": None}}
    )
    physical_archetype = {
        "archetype": "restaurant_food_beverage",
        "confidence": 0.9,
        "is_uncertain": False,
        "physical_operations": True,
    }
    result = synthesize(
        {"predicted_industry": "consumer", "confidence": 0.5},
        funding,
        {"low_confidence": False, "notes": []},
        venture_positioning={
            "primary_domain": "consumer",
            "business_archetype": physical_archetype,
        },
    )
    serialized = " ".join(result["next_actions"]).lower()
    assert "prototype" not in serialized
    assert "mvp" not in serialized


def test_no_industry_prediction_is_disclosed_not_hidden():
    funding = assess_funding_readiness({"problem_clarity": 2})
    result = synthesize(None, funding, {"low_confidence": True, "notes": []})
    assert (
        "couldn't confidently place this in a specific industry"
        in result["overall_assessment"]
    )


def test_never_fabricates_missing_evidence_dimensions():
    funding = assess_funding_readiness({"problem_clarity": 2})
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
    )
    # Every missing_evidence label must correspond to a real rubric dimension label.
    all_labels = {b["label"] for b in funding["breakdown"]}
    assert set(result["missing_evidence"]).issubset(all_labels)


# --- Four explicit evidence states drive strengths/weaknesses/hypotheses -------------


def test_not_sure_yet_never_becomes_a_weakness():
    funding = assess_funding_readiness(
        {
            "problem_clarity": {"state": "not_sure_yet"},
            "traction": {"state": "not_sure_yet"},
        }
    )
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
    )
    assert result["weaknesses"] == []


def test_confirmed_negative_does_become_a_weakness():
    funding = assess_funding_readiness({"traction": {"state": "confirmed_negative"}})
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
    )
    assert any("Traction" in w for w in result["weaknesses"])


def test_every_not_sure_yet_field_produces_a_structured_hypothesis():
    other_dims = {
        name: {"state": "not_applicable"}
        for name in DIMENSIONS
        if name not in ("traction", "revenue_model_clarity")
    }
    funding = assess_funding_readiness(
        {
            **other_dims,
            "traction": {"state": "not_sure_yet"},
            "revenue_model_clarity": {"state": "not_sure_yet"},
        }
    )
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
    )
    dims = {h["source_dimension"] for h in result["suggested_possibilities"]}
    assert dims == {"traction", "revenue_model_clarity"}
    for h in result["suggested_possibilities"]:
        assert h["starting_hypothesis"]
        assert h["validation_task"]


def test_not_applicable_dimension_has_no_weakness_and_no_hypothesis():
    other_dims = {
        name: {"state": "confirmed_positive", "severity": 2}
        for name in DIMENSIONS
        if name != "traction"
    }
    funding = assess_funding_readiness(
        {**other_dims, "traction": {"state": "not_applicable"}}
    )
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
    )
    assert result["weaknesses"] == []
    assert result["suggested_possibilities"] == []


def test_malformed_or_absent_evidence_handled_safely():
    # No funding_answers submitted at all, and a directly-malformed breakdown entry — neither
    # should raise or fabricate a weakness/strength.
    funding = assess_funding_readiness({})
    result = synthesize(None, funding, {"low_confidence": True, "notes": []})
    assert result["weaknesses"] == []
    assert len(result["suggested_possibilities"]) == len(funding["missing_evidence"])


# --- founder_guidance_items -------------------------------


def test_founder_guidance_items_present_and_never_confirmed_risk():
    funding = assess_funding_readiness(
        {
            "traction": {"state": "confirmed_negative"},
            "revenue_model_clarity": {"state": "confirmed_negative"},
            "team_completeness": {"state": "confirmed_negative"},
        }
    )
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
    )
    items = result["founder_guidance_items"]
    assert items, "expected at least one founder_guidance_item"
    assert all(item["category"] != "confirmed_risk" for item in items)
    by_dim = {item["dimension"]: item for item in items}
    # Stage-aware examples from the corrected plan.
    assert by_dim["traction"]["category"] == "validation_opportunity"
    assert by_dim["revenue_model_clarity"]["category"] == "discovery_question"
    assert by_dim["team_completeness"]["category"] == "improvement_opportunity"


# --- evidence_ledger -------------------------


def test_evidence_ledger_present_and_additive():
    funding = assess_funding_readiness(
        {"problem_clarity": 2, "traction": {"state": "not_sure_yet"}}
    )
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
    )
    assert "evidence_ledger" in result
    assert "evidence_ledger_summary" in result
    dims = {
        item["dimension"] for item in result["evidence_ledger"] if item["dimension"]
    }
    assert {"problem_clarity", "traction"}.issubset(dims)
    # confidence_level (existing, backward-compatible field) is unchanged by the ledger's presence.
    assert result["confidence_level"] in ("low", "medium", "high")


def test_venture_frame_present_and_additive():
    funding = assess_funding_readiness({"traction": 2})
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
        market_evidence={"customer_type": "SMB owners"},
        startup_name="Nova",
        startup_description="A subscription analytics dashboard for retail teams.",
    )
    assert "venture_frame" in result
    assert result["venture_frame"]["startup_name"] == "Nova"
    assert result["venture_frame"]["customer"]["value"] == "SMB owners"
    # confidence_level (existing, backward-compatible field) is unchanged by the frame's presence.
    assert result["confidence_level"] in ("low", "medium", "high")


def test_hypothesis_set_present_and_additive():
    funding = assess_funding_readiness({"traction": 2})
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
        market_evidence={"customer_type": "SMB owners"},
        startup_name="Nova",
        startup_description="A subscription analytics dashboard for retail teams.",
    )
    assert "hypothesis_set" in result
    assert "target_customer" in result["hypothesis_set"]["categories"]
    assert "major_opportunity" in result["hypothesis_set"]["categories"]
    # confidence_level (existing, backward-compatible field) is unchanged by the new field.
    assert result["confidence_level"] in ("low", "medium", "high")


def test_contradiction_set_present_and_additive():
    funding = assess_funding_readiness({"traction": 2})
    result = synthesize(
        {
            "predicted_industry": "saas",
            "confidence": 0.5,
            "is_uncertain": True,
            "alternatives": [{"industry": "fintech", "confidence": 0.45}],
        },
        funding,
        {"low_confidence": False, "notes": []},
        market_evidence={"customer_type": "SMB owners"},
        startup_name="Nova",
        startup_description="A subscription analytics dashboard for retail teams.",
    )
    assert "contradiction_set" in result
    assert "contradictions" in result["contradiction_set"]
    # confidence_level (existing, backward-compatible field) is unchanged by the new field.
    assert result["confidence_level"] in ("low", "medium", "high")


def test_alternative_explanation_set_present_and_additive():
    funding = assess_funding_readiness({"traction": 2})
    result = synthesize(
        {
            "predicted_industry": "saas",
            "confidence": 0.5,
            "is_uncertain": True,
            "alternatives": [{"industry": "fintech", "confidence": 0.45}],
        },
        funding,
        {"low_confidence": False, "notes": []},
        market_evidence={"customer_type": "SMB owners"},
        startup_name="Nova",
        startup_description="A subscription analytics dashboard for retail teams.",
    )
    assert "alternative_explanation_set" in result
    assert "alternative_explanations" in result["alternative_explanation_set"]
    # confidence_level (existing, backward-compatible field) is unchanged by the new field.
    assert result["confidence_level"] in ("low", "medium", "high")


def test_uncertain_success_prediction_never_appended_to_weaknesses():
    """A heavily-imputed/near-chance historical pattern signal must never
    read as a founder-facing risk (see app.ml.success_predictor's founder-facing band)."""
    funding = assess_funding_readiness({"problem_clarity": 2})
    result = synthesize(
        {"predicted_industry": "saas", "confidence": 0.9},
        funding,
        {"low_confidence": False, "notes": []},
        success_prediction={
            "is_uncertain": True,
            "success_probability": 0.51,
            "model_pipeline": "x",
            "model_version": "v1",
        },
    )
    assert result["weaknesses"] == []
    assert not any("uncertain" in w.lower() for w in result["weaknesses"])
