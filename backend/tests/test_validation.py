"""app.analysis.validation."""

from app.analysis.validation import run_output_quality_gate


def test_clean_output_passes():
    output = {
        "mentor_interpretation": {
            "summary": "Interview prospective customers near the college."
        }
    }
    report = run_output_quality_gate(
        output, business_track="physical_local", stage="idea"
    )
    assert report["passed"] is True
    assert report["flags"] == []


def test_wrong_track_vocabulary_is_flagged():
    output = {
        "mentor_interpretation": {"summary": "Build an MVP and deploy it on AWS."}
    }
    report = run_output_quality_gate(
        output, business_track="physical_local", stage="idea"
    )
    assert report["passed"] is False
    assert any(f["check"] == "wrong_track_vocabulary" for f in report["flags"])


def test_usd_leakage_is_flagged():
    output = {
        "business_model": {
            "revenue_streams": "Usage-based pricing at $999.0/customer/month."
        }
    }
    report = run_output_quality_gate(output, business_track="digital", stage="idea")
    assert report["passed"] is False
    assert any(f["check"] == "usd_leakage" for f in report["flags"])


def test_fx_methodology_dollar_mention_is_not_flagged_as_leakage():
    # "an approximate reference rate of ₹83/$1" is a disclosed, legitimate FX-conversion note, not
    # a price asserted to the founder in USD — must not trip the same check as a real $ price.
    output = {
        "mentor_interpretation": {
            "rationale": "Converted at an approximate reference rate of ₹83/$1."
        }
    }
    report = run_output_quality_gate(output, business_track="digital", stage="idea")
    assert report["passed"] is True


def test_stage_contradiction_is_flagged_for_operating_business():
    output = {
        "judge_summary": {
            "next_actions": [{"action": "Build an MVP before doing anything else."}]
        }
    }
    report = run_output_quality_gate(
        output, business_track="physical_local", stage="growing"
    )
    assert report["passed"] is False
    assert any(f["check"] == "stage_contradiction" for f in report["flags"])


def test_idea_stage_language_not_flagged_for_idea_stage_business():
    output = {
        "judge_summary": {
            "next_actions": [{"action": "Build an MVP before doing anything else."}]
        }
    }
    report = run_output_quality_gate(output, business_track="digital", stage="idea")
    assert report["passed"] is True


def test_never_mutates_input():
    output = {"mentor_interpretation": {"summary": "Build an MVP and use AWS."}}
    original = dict(output)
    run_output_quality_gate(output, business_track="physical_local", stage="idea")
    assert output == original
