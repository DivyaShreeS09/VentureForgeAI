from app.analysis.founder_dashboard import build_founder_dashboard


def _plan(**overrides) -> dict:
    base = {
        "track": "physical_local",
        "current_stage_label": "Idea",
        "location_context": "Near a college",
        "why_this_could_work": [
            {
                "advantage": "Footfall may create demand",
                "status": "Potential — needs testing",
            },
            {
                "advantage": "Juice is a simple product",
                "status": "Potential — needs testing",
            },
        ],
        "blueprint": {"target_customer": "Students nearby"},
        "money_plan": {
            "available_capital": {"amount": 50000, "currency": "INR"},
            "launch_feasibility": "lean_pilot_recommended",
        },
        "risks": [{"risk": "Footfall uncertainty"}],
    }
    base.update(overrides)
    return base


def test_scores_never_fall_below_the_reasonable_floor_for_a_genuinely_workable_idea():
    result = build_founder_dashboard(_plan())
    for key in (
        "opportunity_score",
        "budget_fit_score",
        "launch_readiness_score",
        "growth_potential_score",
        "funding_potential_score",
    ):
        assert 0 <= result[key] <= 100
        assert result[key] >= 20, (
            f"{key} scored implausibly low for a genuinely workable idea"
        )


def test_opportunity_and_readiness_are_independent_not_collapsed_into_one_score():
    idea_stage = build_founder_dashboard(_plan(current_stage_label="Idea"))
    growing_stage = build_founder_dashboard(_plan(current_stage_label="Growing"))
    # Same underlying business fundamentals (track/location/why_this_could_work) -> opportunity
    # should not swing wildly just because stage changed, but readiness must clearly differ.
    assert (
        abs(idea_stage["opportunity_score"] - growing_stage["opportunity_score"]) <= 15
    )
    assert (
        growing_stage["launch_readiness_score"] > idea_stage["launch_readiness_score"]
    )


def test_label_is_honest_never_claims_to_be_a_trained_ml_prediction():
    result = build_founder_dashboard(_plan())
    assert result["label"] == "Business Assessment"
    assert "not a guaranteed prediction" in result["label_note"].lower()


def test_established_business_gets_a_growth_focused_verdict_not_idea_validation_language():
    result = build_founder_dashboard(_plan(current_stage_label="Early Customers"))
    assert "already a running business" in result["verdict"]
    assert "proving it can work" in result["verdict"]


def test_every_founder_score_has_an_info_breakdown_with_factors_why_and_improve():
    """Every founder-facing score needs a visible, accessible info breakdown — factors,
    a why-this-score explanation, and a concrete improvement action, never a vague placeholder."""
    result = build_founder_dashboard(_plan())
    for key in (
        "opportunity_score",
        "budget_fit_score",
        "launch_readiness_score",
        "growth_potential_score",
    ):
        detail = result["score_details"][key]
        assert len(detail["factors"]) >= 2
        assert len(detail["why"]) > 15
        assert len(detail["improve"]) > 10


def test_score_details_are_venture_specific_not_a_repeated_generic_sentence():
    no_budget = build_founder_dashboard(
        _plan(
            money_plan={
                "available_capital": {"amount": None, "currency": None},
                "launch_feasibility": "needs_more_cost_info",
            }
        )
    )
    good_budget = build_founder_dashboard(
        _plan(
            money_plan={
                "available_capital": {"amount": 500000, "currency": "INR"},
                "launch_feasibility": "enough_info",
            }
        )
    )
    assert (
        no_budget["score_details"]["budget_fit_score"]["why"]
        != good_budget["score_details"]["budget_fit_score"]["why"]
    )
    assert (
        no_budget["score_details"]["budget_fit_score"]["improve"]
        != good_budget["score_details"]["budget_fit_score"]["improve"]
    )


def test_funding_potential_is_never_zero_purely_for_being_idea_stage():
    result = build_founder_dashboard(
        _plan(
            current_stage_label="Idea",
            money_plan={
                "available_capital": {"amount": None},
                "launch_feasibility": "needs_more_cost_info",
            },
        )
    )
    assert result["funding_potential_score"] >= 35


def test_funding_route_recommends_bootstrapping_for_a_physical_local_business_not_vc():
    result = build_founder_dashboard(_plan(track="physical_local"))
    assert "bootstrap" in result["funding_route"].lower()
    assert "vc" not in result["funding_route"].lower()
    assert "venture cap" not in result["funding_route"].lower()


def test_funding_route_is_track_specific_digital_differs_from_physical():
    physical = build_founder_dashboard(_plan(track="physical_local"))
    digital = build_founder_dashboard(_plan(track="digital"))
    assert physical["funding_route"] != digital["funding_route"]
