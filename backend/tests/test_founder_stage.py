"""Direct unit coverage for app.analysis.founder_stage — previously untested in isolation, only
exercised indirectly through test_demo_scenarios.py. That indirect coverage had a real gap: the
"C_tutoring" scenario passed `startup_stage="early_customers"` (an underscore) instead of the real
frontend's literal option text `"Early customers"` (see frontend/src/components/discovery/
WhereYouAreScene.tsx's STAGES list) — a string `_STAGE_ALIASES` never matches, so
`is_established_stage()` silently returned False for that scenario the whole time. Every real
founder using the actual UI was unaffected (the frontend always sends the correctly-spaced string),
but this module's own "established stage" behavior had never actually been unit-tested against
either the real frontend string or the specific mismatch that exposed the gap. Fixed in
test_demo_scenarios.py; this file adds the missing direct coverage.
"""

from app.analysis.founder_stage import (
    ESTABLISHED_STAGE_KEYS,
    founder_stage_label,
    founder_stage_next_label,
    is_early_stage,
    is_established_stage,
    normalize_founder_stage,
)


def test_normalizes_every_real_frontend_option_string():
    # Exact strings from WhereYouAreScene.tsx's STAGES list — the only values a real founder can
    # ever actually submit through the UI.
    assert normalize_founder_stage("Just an idea") == "idea"
    assert normalize_founder_stage("Validating") == "validating"
    assert normalize_founder_stage("Building") == "building"
    assert normalize_founder_stage("Early customers") == "early_customers"
    assert normalize_founder_stage("Growing") == "growing"


def test_is_established_stage_true_for_the_real_frontend_strings():
    assert is_established_stage("Early customers") is True
    assert is_established_stage("Growing") is True
    assert is_established_stage("Just an idea") is False
    assert is_established_stage("Validating") is False
    assert is_established_stage("Building") is False


def test_is_established_stage_false_for_missing_or_unrecognized_input():
    assert is_established_stage(None) is False
    assert is_established_stage("") is False
    assert is_established_stage("some made up stage") is False


def test_underscored_stage_key_does_not_match_a_spaced_alias():
    """Documents the exact string-format gap this module's own regression suite fell into: an
    underscored key (never sent by the real frontend, but easy to type by hand when writing a
    script or test) does not normalize at all, so is_established_stage() defaults to False for it
    — the safer default, but worth knowing explicitly rather than discovering it live."""
    assert normalize_founder_stage("early_customers") is None
    assert is_established_stage("early_customers") is False


def test_established_stage_keys_are_exactly_early_customers_and_growing():
    assert set(ESTABLISHED_STAGE_KEYS) == {"early_customers", "growing"}


def test_is_early_stage_matches_idea_and_validating_only():
    assert is_early_stage("Just an idea") is True
    assert is_early_stage("Validating") is True
    assert is_early_stage("Building") is False
    assert is_early_stage("Early customers") is False
    assert is_early_stage("Growing") is False
    assert (
        is_early_stage(None) is True
    )  # safer default: unstated founder treated as early-stage


def test_founder_stage_label_and_next_label_round_trip():
    assert founder_stage_label("Just an idea") == "Idea"
    assert founder_stage_next_label("Just an idea") == "Validating"
    assert founder_stage_next_label("Growing") is None  # last stage in the ladder
    assert founder_stage_label("nonsense") is None
