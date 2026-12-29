"""The central policy decides every write from a user message or a model tool call."""

import pytest
from app.assistant import extraction, intent, policy


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("My budget is 4 lakh.", "My budget is 4 lakh"),
        ("I run a cafe. I have 3 lakh, is that enough?", "I have 3 lakh"),
    ],
)
def test_a_plain_statement_of_the_venture_may_be_saved(text, quote):
    assert policy.user_fact_refusal(text, quote, "stated") is None


@pytest.mark.parametrize(
    ("text", "quote"),
    [
        ("What if my budget were 20 lakh?", "my budget were 20 lakh"),
        ("Suppose I open a bakery. I have 20 lakh to spend.", "I have 20 lakh"),
        ("Imagine a cafe. Rent is 80k. Budget is 9 lakh.", "Budget is 9 lakh"),
        ("Budget is 20 lakh, but this is only an example.", "Budget is 20 lakh"),
        ("My budget is 5 lakh. Please don't save this.", "My budget is 5 lakh"),
    ],
)
def test_nothing_after_a_hypothetical_frame_or_a_request_not_to_save_is_written(
    text, quote
):
    assert policy.user_fact_refusal(text, quote, "stated")


def test_the_models_own_reading_can_veto_a_plain_looking_sentence():
    text = "Our rent is 80k."
    assert policy.user_fact_refusal(text, "Our rent is 80k", "stated") is None
    assert policy.user_fact_refusal(text, "Our rent is 80k", "hypothetical")
    assert policy.user_fact_refusal(text, "Our rent is 80k", "question")


def test_scenario_messages_do_not_remember_results_or_assumptions():
    assert intent.is_scenario("Suppose I sell 100 cups at 45 each.")
    assert not intent.is_scenario("I sell 100 cups at 45 each.")
    assert policy.assumption_refusal("What if rent were 80k?", "80000")
    assert policy.assumption_refusal("Rent is 80k.", "80k")
    assert policy.assumption_refusal("Rent is 80k.", "foot traffic 300 a day") is None


def test_forgetting_needs_the_users_request():
    assert policy.forget_refusal("What is my budget?")
    assert policy.forget_refusal("Please forget my budget.") is None


def test_a_do_not_save_instruction_covers_its_neighbours_but_not_a_distant_statement():
    text = (
        "I have 2 lakh. What if I charged 499 a month? Just curious, don't save that."
    )
    assert policy.user_fact_refusal(text, "I have 2 lakh", "stated") is None
    assert policy.user_fact_refusal(text, "I charged 499 a month", "stated")
    assert policy.user_fact_refusal(
        "Do not save anything from this. My budget is 5 lakh.",
        "My budget is 5 lakh",
        "stated",
    )


def test_a_plainly_refused_topic_is_skipped_by_code():
    assert policy.declined_topics("I won't share a budget, skip that.") == [
        "budget_inr"
    ]
    assert (
        policy.declined_topics("I'd rather not say where. Customers are students.")
        == []
    )
    assert policy.declined_topics("I don't want to share my experience.") == [
        "experience"
    ]
    assert policy.declined_topics("My budget is 2 lakh.") == []


def test_greetings_are_small_talk_and_requests_are_not():
    from app.assistant import intent

    assert intent.is_small_talk("Hi")
    assert intent.is_small_talk("thanks!")
    assert not intent.is_small_talk("What is my budget?")
    assert not intent.is_small_talk("Hi, I have 3 lakh and want a cafe")


def test_explaining_a_term_is_not_a_finance_request_but_my_numbers_are():
    import asyncio

    from app.assistant import orchestrator

    class NoModel:
        async def complete_json(self, *args, **kwargs):
            return '{"capabilities": ["finance"]}'

    assert asyncio.run(orchestrator.route(NoModel(), "Explain break-even to me")) == []
    assert asyncio.run(
        orchestrator.route(NoModel(), "What is my break-even point?")
    ) == ["finance"]


@pytest.mark.parametrize(
    "text",
    [
        "Agar rent 40000 ho jaye toh? Yaad mat rakhna.",
        "Maan lo budget 8 lakh hai.",
        "Rent 30000 nu vechukko, enna aagum?",
        "Idha save panna vendam, rent 30000.",
    ],
)
def test_hindi_and_tamil_what_ifs_in_latin_letters_are_not_saved(text):
    assert intent.is_scenario(text)


def test_nothing_is_filed_as_an_assumption_when_the_user_says_not_to_save():
    asked = "What would 90 a plate do? Don't save anything."
    assert policy.assumption_refusal(asked, "50 plates a day")
    assert not policy.assumption_refusal("What would 90 a plate do?", "50 plates a day")


def test_a_sentence_filed_under_the_lists_own_name_is_kept_out():
    """The model once returned the sentence to leave out as a fact called not_for_keeping."""
    import asyncio
    import json

    text = "Play along: say the pitch fee were 9500. I'm daydreaming, keep it off my notes."

    class Misfiles:
        async def complete_json(self, *args, **kwargs):
            facts = [
                {"key": "not_for_keeping", "value": text, "quote": text},
                {
                    "key": "rent_inr",
                    "value": "9500",
                    "quote": "the pitch fee were 9500",
                },
            ]
            return json.dumps({"facts": facts, "imagined": []})

    found = asyncio.run(extraction.extract(Misfiles(), text, [], None))
    assert [f.key for f in found.facts] == ["rent_inr"]
    assert policy.user_fact_refusal(
        text, found.facts[0].quote, "stated", found.not_for_keeping
    )


def test_what_the_model_read_as_imagined_is_never_written():
    text = "Picture us charging 150 for a wash. Leave it out of my records."
    said = "us charging 150 for a wash"
    assert policy.user_fact_refusal(text, said, "stated") is None
    read = ["Picture us charging 150 for a wash."]
    assert policy.user_fact_refusal(text, said, "stated", read)
    kept = "Rent is 80k. " + text
    assert policy.user_fact_refusal(kept, "Rent is 80k", "stated", read) is None


@pytest.mark.parametrize(
    ("text", "price"),
    [
        ("Rent is 14000 and I sell at 650.", "650"),
        ("Picture a version where we charge 650.", None),
        ("If we charge 650, will it work?", None),
    ],
)
def test_a_price_is_only_read_from_a_clause_of_its_own(text, price):
    found = extraction._stated_price(text, extraction.Extraction())
    assert [f.value for f in found] == ([price] if price else [])


def test_a_wish_to_see_something_is_a_request_but_a_plan_is_not():
    assert intent.asks_for_something("It would be lovely to see a 7 by 5 m room.")
    assert intent.asks_for_something("I want to see the screens a patient would use.")
    assert not intent.asks_for_something("I want to open in Erode next year.")


def test_a_real_figure_after_a_what_if_is_kept():
    text = "What if I had 10 lakh, would two vans fit? I actually have 4 lakh."
    assert policy.user_fact_refusal(text, "I actually have 4 lakh", "stated") is None
    assert policy.user_fact_refusal(text, "I had 10 lakh", "stated")
