"""App.ai.india_context / app.ai.grounding_validator."""

import re

from app.ai.grounding_validator import find_track_violation
from app.ai.india_context import (
    do_not_block,
    forbidden_terms_for_track,
    format_inr,
    venture_facts_block,
)


def test_format_inr_uses_lakh_and_crore_conventions():
    assert format_inr(50000) == "₹50,000"
    assert format_inr(150000) == "₹1.5 lakh"
    assert format_inr(1000000) == "₹10 lakh"
    assert format_inr(10000000) == "₹1 crore"
    assert format_inr(None) is None


def test_venture_facts_block_never_mentions_usd_and_states_currency_explicitly():
    block = venture_facts_block(
        business_archetype_label="Restaurant / Food & Beverage",
        business_track="physical_local",
        city="Chennai",
        state_region="Tamil Nadu",
        location_context="Near an engineering college",
        budget_amount=50000,
        stage="idea",
    )
    assert "India" in block
    assert "INR" in block
    # No dollar-sign AMOUNT anywhere (e.g. "$50,000") — the block does mention "$" once as part of
    # its own "never USD/$" instruction, which is fine; a dollar figure would not be.
    assert not re.search(r"\$\d", block)
    assert "Chennai, Tamil Nadu" in block
    assert "₹50,000" in block


def test_venture_facts_block_omits_unknown_fields_rather_than_guessing():
    block = venture_facts_block(business_archetype_label=None, business_track=None)
    assert "City:" not in block
    assert "Founder's stated budget:" not in block


def test_venture_facts_block_discloses_founder_priority_when_given():
    """The founder's own stated main goal must reach every
    Generated/Ollama prompt built from this shared block — this is what keeps live AI advice from
    contradicting the deterministic plan's own priority (see
    app.analysis.business_plan.founder_priority_label)."""
    block = venture_facts_block(
        business_archetype_label=None,
        business_track=None,
        founder_priority_label="Finding new customers",
    )
    assert "Finding new customers" in block
    assert "prioritize this" in block.lower()

    without = venture_facts_block(business_archetype_label=None, business_track=None)
    assert "need the most help with" not in without


def test_forbidden_terms_differ_by_track():
    physical = forbidden_terms_for_track("physical_local")
    digital = forbidden_terms_for_track("digital")
    assert "saas" in physical and "mvp" in physical
    assert "shop rent" in digital and "kitchen equipment" in digital
    assert "saas" not in digital
    assert "shop rent" not in physical


def test_find_track_violation_uses_word_boundaries_not_substrings():
    # "aws" must not falsely match inside "draws" (the false-positive class already caught in
    # tests/test_demo_scenarios.py for the same forbidden-term family).
    assert find_track_violation("what it draws on", "physical_local") is None
    assert find_track_violation("use AWS for hosting", "physical_local") == "aws"
    assert find_track_violation("hire a tutor near you", "service") is None


def test_do_not_block_lists_the_same_terms_the_validator_checks():
    block = do_not_block("physical_local")
    for term in forbidden_terms_for_track("physical_local"):
        assert term in block
