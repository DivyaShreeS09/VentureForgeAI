from app.ml.revenue_scenario import estimate_revenue_scenario


def test_mismatch_disclaimer_points_founder_to_the_money_plan_as_the_primary_number():
    """Two independent revenue calculators exist in this product
    (this one, always subscription-shaped, and business_plan.py's track-aware formula) and can
    disagree for the same venture. Rather than unify them (they serve genuinely different purposes
    — this one is an always-available what-if sandbox; business_plan's is the business-type-correct
    primary number), the mismatch disclaimer must explicitly tell the founder which one to trust."""
    result = estimate_revenue_scenario(
        None,
        None,
        None,
        None,
        recurring_revenue_assumption_appropriate=False,
    )
    assert result["financial_model_mismatch"] is True
    assert "Money Plan" in result["disclaimer"]


def test_non_inr_currency_flags_price_scale_on_suggested_defaults_not_a_fake_currency_mismatch():
    """This system now defaults to India-first — `app.ml.revenue_defaults`'s
    suggested_default values were recalibrated to an INR price scale, so INR founders (the default
    case) get no scale caution at all. A founder who explicitly reports a non-INR currency gets an
    honest note that the suggested default was picked at an Indian price scale, not researched for
    their own market — never a fabricated "currency_mismatch" claim, and never on a value the
    founder supplied themselves (already correctly scaled to their own market)."""
    inr_result = estimate_revenue_scenario(
        None, None, None, None, founder_currency="INR"
    )
    assert inr_result["founder_currency"] == "INR"
    assert "currency_mismatch" not in inr_result
    for entry in inr_result["assumptions"].values():
        assert "Indian (INR) price scale" not in entry["explanation"]

    default_result = estimate_revenue_scenario(None, None, None, None)
    assert default_result["founder_currency"] == "INR"

    usd_result = estimate_revenue_scenario(
        None, None, None, None, founder_currency="USD"
    )
    assert "currency_mismatch" not in usd_result
    for entry in usd_result["assumptions"].values():
        assert "Indian (INR) price scale" in entry["explanation"]

    user_supplied = estimate_revenue_scenario(
        50.0, 10, 5.0, 60.0, founder_currency="USD"
    )
    for entry in user_supplied["assumptions"].values():
        assert "Indian (INR) price scale" not in entry["explanation"]


def test_usd_founder_currency_has_no_scale_caution():
    result = estimate_revenue_scenario(None, None, None, None, founder_currency="USD")
    for entry in result["assumptions"].values():
        assert "US-market price scale" not in entry["explanation"]


def test_no_founder_currency_supplied_has_no_scale_caution():
    result = estimate_revenue_scenario(None, None, None, None)
    for entry in result["assumptions"].values():
        assert "US-market price scale" not in entry["explanation"]


def test_zero_supplied_assumptions_still_returns_available_scenarios():
    """Available=False no longer exists — a scenario is always produced,
    every field falling back to a labeled suggested default."""
    result = estimate_revenue_scenario(
        price_per_customer_usd=None,
        initial_customers=None,
        monthly_growth_rate_pct=None,
        gross_margin_pct=None,
    )
    assert result["available"] is True
    assert result["scenarios"] is not None
    assert set(result["missing_assumptions"]) == {
        "price_per_customer_usd",
        "initial_customers",
        "monthly_growth_rate_pct",
        "gross_margin_pct",
    }
    for field in result["missing_assumptions"]:
        assert result["assumptions"][field]["assumption_source"] == "suggested_default"
        assert result["assumptions"][field]["editable"] is True


def test_fully_user_supplied_assumptions_are_labeled_as_such():
    result = estimate_revenue_scenario(
        price_per_customer_usd=50,
        initial_customers=100,
        monthly_growth_rate_pct=10,
        gross_margin_pct=70,
    )
    assert result["available"] is True
    assert result["missing_assumptions"] == []
    for field in (
        "price_per_customer_usd",
        "initial_customers",
        "monthly_growth_rate_pct",
        "gross_margin_pct",
    ):
        assert result["assumptions"][field]["assumption_source"] == "user_supplied"
    assert set(result["scenarios"].keys()) == {"conservative", "base", "optimistic"}


def test_partially_supplied_assumptions_mix_provenance_per_field():
    result = estimate_revenue_scenario(
        price_per_customer_usd=20,
        initial_customers=10,
        monthly_growth_rate_pct=None,
        gross_margin_pct=None,
    )
    assert (
        result["assumptions"]["price_per_customer_usd"]["assumption_source"]
        == "user_supplied"
    )
    assert (
        result["assumptions"]["initial_customers"]["assumption_source"]
        == "user_supplied"
    )
    assert (
        result["assumptions"]["monthly_growth_rate_pct"]["assumption_source"]
        == "suggested_default"
    )
    assert (
        result["assumptions"]["gross_margin_pct"]["assumption_source"]
        == "suggested_default"
    )
    assert set(result["missing_assumptions"]) == {
        "monthly_growth_rate_pct",
        "gross_margin_pct",
    }


def test_domain_default_used_when_primary_domain_recognized():
    result = estimate_revenue_scenario(
        None, None, None, None, primary_domain="Restaurant Operations Technology"
    )
    assert result["default_basis"] == "domain_default"
    assert result["assumptions"]["price_per_customer_usd"]["value"] == 2499.0


def test_model_category_fallback_used_when_domain_unrecognized():
    result = estimate_revenue_scenario(
        None, None, None, None, primary_domain=None, model_category_label="b2b"
    )
    assert result["default_basis"] == "model_category_default"


def test_unknown_domain_and_category_falls_back_to_generic_discovery_stage():
    result = estimate_revenue_scenario(
        None,
        None,
        None,
        None,
        primary_domain="Not A Real Domain",
        model_category_label="not_a_real_category",
    )
    assert result["default_basis"] == "generic_discovery_stage_default"
    assert (
        "discovery-stage"
        in result["assumptions"]["price_per_customer_usd"]["explanation"]
    )


def test_scenario_ordering_conservative_lte_base_lte_optimistic():
    result = estimate_revenue_scenario(
        price_per_customer_usd=50,
        initial_customers=100,
        monthly_growth_rate_pct=10,
        gross_margin_pct=70,
    )
    conservative = result["scenarios"]["conservative"]["annual_revenue_usd"]
    base = result["scenarios"]["base"]["annual_revenue_usd"]
    optimistic = result["scenarios"]["optimistic"]["annual_revenue_usd"]
    assert conservative <= base <= optimistic


def test_scenario_ordering_holds_for_negative_growth_rate_too():
    """A multiplier-based scenario spread inverts ordering for negative growth — the additive
    delta must preserve conservative <= base <= optimistic regardless of sign."""
    result = estimate_revenue_scenario(
        price_per_customer_usd=50,
        initial_customers=100,
        monthly_growth_rate_pct=-10,
        gross_margin_pct=70,
    )
    conservative = result["scenarios"]["conservative"]["annual_revenue_usd"]
    base = result["scenarios"]["base"]["annual_revenue_usd"]
    optimistic = result["scenarios"]["optimistic"]["annual_revenue_usd"]
    assert conservative <= base <= optimistic


def test_zero_growth_rate_is_flat_revenue():
    result = estimate_revenue_scenario(
        price_per_customer_usd=10,
        initial_customers=50,
        monthly_growth_rate_pct=0,
        gross_margin_pct=100,
    )
    base = result["scenarios"]["base"]
    assert base["annual_revenue_usd"] == 10 * 50 * 12


def test_negative_user_supplied_value_is_treated_as_not_supplied():
    """A negative price/customer count should never be computed as a fact — it falls back to the
    suggested default rather than producing a nonsensical negative scenario."""
    result = estimate_revenue_scenario(
        price_per_customer_usd=-50,
        initial_customers=-10,
        monthly_growth_rate_pct=10,
        gross_margin_pct=70,
    )
    assert (
        result["assumptions"]["price_per_customer_usd"]["assumption_source"]
        == "suggested_default"
    )
    assert (
        result["assumptions"]["initial_customers"]["assumption_source"]
        == "suggested_default"
    )
    assert result["scenarios"]["base"]["annual_revenue_usd"] >= 0


def test_assumptions_used_backward_compat_alias_present():
    result = estimate_revenue_scenario(50, 100, 10, 70)
    assert result["assumptions_used"] == {
        "price_per_customer_usd": 50,
        "initial_customers": 100,
        "monthly_growth_rate_pct": 10,
        "gross_margin_pct": 70,
    }


def test_result_is_json_serializable():
    import json

    result = estimate_revenue_scenario(50, 100, 10, 70)
    json.dumps(result)

    result_all_defaults = estimate_revenue_scenario(None, None, None, None)
    json.dumps(result_all_defaults)


def test_restaurant_archetype_never_inherits_saas_domain_explanation():
    """A juice shop resolved to
    'Campus & Student Services' by the positioning taxonomy must never show that domain's
    subscription-flavored explanation ("Student-facing tools are typically low-price,
    high-volume...") — business_archetype's recurring_revenue_assumption_appropriate=False must
    override the domain-keyed default entirely."""
    result = estimate_revenue_scenario(
        None,
        None,
        None,
        None,
        primary_domain="Campus & Student Services",
        model_category_label="consumer",
        recurring_revenue_assumption_appropriate=False,
        business_archetype={
            "archetype": "restaurant_food_beverage",
            "recurring_revenue_assumption_appropriate": False,
        },
    )
    assert result["default_basis"] == "archetype_non_recurring_default"
    for field in result["missing_assumptions"]:
        assert "student" not in result["assumptions"][field]["explanation"].lower()
        assert "campus" not in result["assumptions"][field]["explanation"].lower()


def test_saas_archetype_keeps_original_domain_explanation():
    result = estimate_revenue_scenario(
        None,
        None,
        None,
        None,
        primary_domain="Campus & Student Services",
        model_category_label="consumer",
        recurring_revenue_assumption_appropriate=True,
        business_archetype={
            "archetype": "software_saas",
            "recurring_revenue_assumption_appropriate": True,
        },
    )
    assert result["default_basis"] == "domain_default"
    assert (
        "student"
        in result["assumptions"]["price_per_customer_usd"]["explanation"].lower()
    )


def test_ecommerce_and_service_archetypes_get_distinct_non_recurring_explanations():
    ecommerce = estimate_revenue_scenario(
        None,
        None,
        None,
        None,
        business_archetype={
            "archetype": "retail_ecommerce",
            "recurring_revenue_assumption_appropriate": False,
        },
    )
    service = estimate_revenue_scenario(
        None,
        None,
        None,
        None,
        business_archetype={
            "archetype": "professional_service",
            "recurring_revenue_assumption_appropriate": False,
        },
    )
    assert (
        ecommerce["assumptions"]["price_per_customer_usd"]["explanation"]
        != service["assumptions"]["price_per_customer_usd"]["explanation"]
    )
    assert (
        "order"
        in ecommerce["assumptions"]["price_per_customer_usd"]["explanation"].lower()
    )
    assert (
        "client"
        in service["assumptions"]["price_per_customer_usd"]["explanation"].lower()
    )
