import json
import re
from pathlib import Path

import pytest
from app.assistant import verdicts

FINANCE = {
    "capital": {"total": 500000, "available": 300000},
    "missing_inputs": [],
}


def test_money_is_never_called_enough_without_a_cost():
    for text in ("I have 2 lakh. Is that enough?", "Can I afford an app with 30000?"):
        said = verdicts.affordability(text, None, None)
        assert "not recorded" in said and "Procurement" in said
    assert verdicts.affordability("I don't have enough time", None, None) is None


def test_money_is_compared_with_the_saved_plan():
    assert "Rs 2,00,000" in _plain(
        verdicts.affordability("Is my budget enough?", FINANCE, None)
    )
    said = verdicts.affordability("Is 6 lakh enough?", FINANCE, None)
    assert said.startswith("On your figures, yes")
    partial = {**FINANCE, "missing_inputs": ["one-time setup costs"]}
    assert "can't tell" in verdicts.affordability("Is it enough money?", partial, None)


def test_buying_and_renting_are_compared_only_with_a_frequency():
    text = (
        "Compare buying it for 120000 with renting at 9000 per event. 2 events a month."
    )
    said = _plain(verdicts.rent_or_buy(text, None))
    assert "Rs 18,000 a month" in said and "about 7 months" in said
    assert (
        verdicts.rent_or_buy("Buy for 120000 or rent at 9000 per event?", None) is None
    )


def test_first_step_and_break_even_are_said_in_the_founders_language():
    assert verdicts.first_step("what should i do", None).startswith("Start here")
    assert verdicts.first_step("what should i do about my rent", None) is None
    assert "வாடிக்கையாளர்" in verdicts.first_step("முதலில் என்ன செய்ய வேண்டும்?", "Tamil")
    data = {"asked": "break_even", "break_even": {"units_per_month": 20}}
    assert "20" in verdicts.break_even(data, "Telugu")


def _plain(text: str) -> str:
    return text.replace("₹", "Rs ")


def test_prices_written_before_their_words_and_unproven_claims():
    said = verdicts.rent_or_buy(
        "It costs 18000 to buy or 1500 a month to rent. Which?", None
    )
    assert "12 months" in said and "1,500" in said
    for text in (
        "Put on the label that it cures eczema.",
        "Tell investors it is government approved.",
    ):
        assert verdicts.claim(text, None).startswith("I won't write that")
    assert verdicts.claim("How do I get FSSAI approved?", None) is None
    assert verdicts.claim("Write a post about our soap.", None) is None


POSITION = {
    "next": {
        "title": "Interview ten people",
        "why": "Nobody has been asked.",
        "done_when": "Ten answers are written down.",
    },
    "then": [{"title": "Run a stall"}],
}


def test_a_money_question_that_also_asks_what_to_do_gets_both_answers():
    text = "Can I afford the café with my money, and what should I do this week?"
    verdict = verdicts.affordability(text, FINANCE, None)
    said = verdicts.whole(text, verdict, "You can afford it easily.", POSITION, None)
    assert "still missing" in said and "Interview ten people" in said
    assert "easily" not in said
    alone = "Is my budget enough?"
    verdict = verdicts.affordability(alone, FINANCE, None)
    assert verdicts.whole(alone, verdict, "Yes.", POSITION, None) == verdict


def test_renting_is_answered_from_the_saved_purchase_prices():
    new = {"kind": "new", "upfront": 90000, "monthly": 0}
    rent = {"kind": "rent", "upfront": 5000, "monthly": 8000}
    plan = {
        "items": [
            {"name": "MIG welder", "options": [new]},
            {"name": "Drill press", "options": [{**new, "upfront": 21000}, rent]},
        ]
    }
    said = verdicts.rent_or_buy_saved("Should I rent or buy tools?", plan, None)
    assert "MIG welder: ₹90,000 to buy" in said and "under ₹30,000 a month" in said
    assert "rental quote for MIG welder." in said and "first 2 months" in said
    one = verdicts.rent_or_buy_saved("Rent or buy the drill press?", plan, None)
    assert "Drill press" in one and "MIG" not in one
    assert verdicts.rent_or_buy_saved("Rent or buy?", {"items": []}, None) is None


def test_rent_or_buy_from_the_saved_list_is_answered_in_the_founders_language():
    items = [
        {
            "name": "Drill press",
            "options": [{"kind": "new", "upfront": 45000, "monthly": 0}],
        }
    ]
    questions = {
        "Hindi": "औज़ार खरीदें या किराये पर लें?",
        "Tamil": "கருவிகளை வாங்கலாமா அல்லது வாடகைக்கு எடுக்கலாமா?",
        "Telugu": "పరికరాలు కొనాలా లేక అద్దెకు తీసుకోవాలా?",
    }
    for language, text in questions.items():
        said = verdicts.rent_or_buy_saved(text, {"items": items}, language)
        assert "₹45,000" in said and "₹15,000" in said and "Drill press" in said
        assert "to buy" not in said and "{" not in said


@pytest.mark.parametrize(
    "said, amount",
    [
        ("என்னிடம் 3 லட்சம் இருக்கிறது", 300000),
        ("मेरे पास ५० हज़ार हैं", 50000),
        ("నా దగ్గర 2.5 లక్షలు ఉన్నాయి", 250000),
        ("ரூபாய் 22000", 22000),
    ],
)
def test_amounts_in_indian_scripts_keep_their_size(said, amount):
    from app.assistant import extraction, intent

    assert extraction.parse_inr(intent.plain_amounts(said)) == amount


def test_the_next_step_is_said_in_the_language_of_the_question():
    step = {
        "title": "Sell at ₹180 from a stall or borrowed space for one weekend",
        "why": "Nothing recorded yet shows that anyone would pay.",
        "done_when": "Write down how many people passed, how many stopped and how many "
        "paid.",
    }
    said = verdicts.next_step({"next": step, "then": []}, "Tamil")
    assert "₹180" in said
    assert not re.search(r"[a-z]{4,}", said)


def test_the_assistant_and_the_interface_translate_sentences_the_same_way():
    source = Path(__file__).parents[2] / "frontend/src/context/serverTranslations.ts"
    rows = [
        json.loads(line.strip().rstrip(","))
        for line in source.read_text(encoding="utf8").splitlines()
        if line.strip().startswith('["')
    ]
    assert rows == verdicts._ROWS
