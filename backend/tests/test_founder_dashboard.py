from app.analysis.founder_dashboard import build_founder_dashboard


def _plan(**overrides) -> dict:
    return {
        "track": "physical_local",
        "current_stage_label": "Idea",
        "why_this_could_work": [
            {"advantage": "Footfall may create demand", "status": "Needs testing"}
        ],
        "money_plan": {"launch_feasibility": "lean_pilot_recommended"},
        "risks": [{"risk": "Footfall uncertainty"}],
        **overrides,
    }


def _numbers(value) -> list:
    if isinstance(value, dict):
        return [n for v in value.values() for n in _numbers(v)]
    if isinstance(value, list):
        return [n for v in value for n in _numbers(v)]
    return [value] if isinstance(value, (int, float)) else []


def test_no_score_is_made_from_a_few_filled_in_fields():
    assert _numbers(build_founder_dashboard(_plan())) == []


def test_established_business_gets_a_growth_focused_verdict_not_idea_validation_language():
    result = build_founder_dashboard(_plan(current_stage_label="Early Customers"))
    assert "already a running business" in result["verdict"]


def test_the_verdict_follows_the_founders_own_figures():
    verdicts = {
        f: build_founder_dashboard(_plan(money_plan={"launch_feasibility": f}))[
            "verdict"
        ]
        for f in ("enough_info", "lean_pilot_recommended", "needs_more_cost_info")
    }
    assert len(set(verdicts.values())) == 3
    assert "demand" in verdicts["enough_info"]
    assert "cost more than" in verdicts["lean_pilot_recommended"]


def test_funding_route_is_track_specific_and_not_venture_capital_for_a_local_business():
    physical = build_founder_dashboard(_plan())["funding_route"]
    digital = build_founder_dashboard(_plan(track="digital"))["funding_route"]
    assert physical != digital
    assert "bootstrap" in physical.lower() and "venture cap" not in physical.lower()
