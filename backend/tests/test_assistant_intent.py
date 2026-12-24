"""The deterministic reading of a message: what is stated, asked, imagined or corrected."""

import json
from pathlib import Path

import pytest
from app.assistant import intent


def only(message: str) -> intent.Clause:
    found = intent.clauses(message)
    assert len(found) == 1, found
    return found[0]


@pytest.mark.parametrize(
    "message",
    [
        "I want to open a cafe near a college in Chennai.",
        "Our competitors charge around 120 per cup.",
        "My target customers are college students.",
        "Rent is 25k a month.",
        "We run a small tailoring unit in Erode with four workers.",
        "mera budget 3 lakh hai",
    ],
)
def test_plain_statements_ask_nothing(message):
    assert not intent.asks_for_something(message)
    assert all(c.is_plain_statement for c in intent.clauses(message))


@pytest.mark.parametrize(
    "message",
    [
        "Is 3 lakh enough?",
        "How many cups must I sell to break even?",
        "kitna lagega ye sab?",
        "enna cost aagum",
        "Find competitors near my college.",
        "Please make a task list",
        "Could you check my numbers",
        "Any advice on pricing",
        "நான் எவ்வளவு சம்பாதிக்கலாம்",  # a script the rules do not cover
        "मुझे कितना पैसा चाहिए",
    ],
)
def test_questions_requests_and_unknown_scripts_count_as_asking(message):
    assert intent.asks_for_something(message)


@pytest.mark.parametrize(
    "message",
    [
        "What if my budget were 10 lakh?",
        "Suppose each cup costs 60 rupees",
        "If I price it at 150, what happens?",
        "Imagine I hire two people",
        "Let's say rent is 40k",
    ],
)
def test_hypotheticals_are_not_statements(message):
    assert any(c.is_hypothetical for c in intent.clauses(message))
    assert intent.asks_for_something(message)


@pytest.mark.parametrize(
    "message",
    [
        "Actually my budget is 4.5 lakh, not 3.",
        "Actually, the budget is 5 lakh.",
        "I meant Bangalore, not Chennai.",
        "Sorry, change my budget to 2 lakh",
        "No, my location is Madurai",
    ],
)
def test_explicit_corrections_are_recognised_across_the_sentence(message):
    assert all(c.is_correction for c in intent.clauses(message))


def test_a_statement_before_a_question_stays_a_statement():
    found = intent.clauses("I have 3 lakh, is that enough for a cafe?")
    assert [c.is_question for c in found] == [False, True]
    assert found[0].is_plain_statement


def test_the_clause_of_a_quote_is_the_one_it_came_from():
    message = "I want to open a cafe. How many cups must I sell if each costs 45?"
    assert intent.clause_of(message, "I want to open a cafe").is_plain_statement
    assert intent.clause_of(message, "how many cups must I sell").is_question
    assert intent.clause_of(message, "not in the message") is None


def test_would_like_is_not_a_hypothetical():
    assert only("I would like to open a bakery").is_plain_statement


def test_a_quote_spanning_a_what_if_and_a_remark_is_not_a_statement():
    message = "What if I charged 499 a month? Just curious."
    clause = intent.clause_of(message, message)
    assert clause is not None and clause.is_hypothetical
    assert (
        intent.clause_of(
            "I charge 499 a month. Just curious.", "I charge 499 a month. Just curious."
        )
        is None
    )


@pytest.mark.parametrize("name", ["dev", "holdout", "unseen", "fresh"])
def test_the_rules_never_swallow_a_request(name):
    """Rules may pass a statement on to the model, but must never decide that a message which
    asks for something asks for nothing (the labelled sets are in tests/data)."""
    path = Path(__file__).parent / "data" / f"routing_{name}.json"
    cases = json.loads(path.read_text(encoding="utf-8"))
    swallowed = [
        c["text"]
        for c in cases
        if c["capabilities"] and not intent.asks_for_something(c["text"])
    ]
    assert swallowed == []
