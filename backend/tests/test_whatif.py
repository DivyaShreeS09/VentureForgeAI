"""What-ifs on the saved plan: the model names the change, code works out the new value."""

import asyncio
import json

import pytest
from app.assistant import money, orchestrator, whatif

PLAN = {
    "price_per_unit": 120,
    "units_per_month": 1500,
    "variable_cost_per_unit": 45,
    "opening_cash": 300000,
    "monthly_fixed_costs": [
        {"name": "Rent", "amount": 25000},
        {"name": "Wages", "amount": 30000},
    ],
}


class Reader:
    def __init__(self, *labels):
        rows = [{"words": "", "what": w, "how": h} for w, h in labels]
        self.reply = json.dumps({f"figure_{n}": row for n, row in enumerate(rows)})

    async def complete_json(self, messages, schema):
        return self.reply


def read(text, *labels):
    return asyncio.run(whatif.read(Reader(*labels), text, PLAN))


@pytest.mark.parametrize(
    "text, labels, expected",
    [
        (
            "What if rent went up by 5000?",
            [("Rent", "up_by")],
            {"monthly_cost_name": "Rent", "monthly_cost_amount": 30000},
        ),
        (
            "What if I sold half as many?",
            [("number of sales", "down_percent")],
            {"units_per_month": 750},
        ),
        (
            "What if wages dropped by a third?",
            [("Wages", "down_percent")],
            {"monthly_cost_name": "Wages", "monthly_cost_amount": 20000},
        ),
        (
            "What if we lost two thirds of our customers?",
            [("number of sales", "down_percent")],
            {"units_per_month": 500},
        ),
        (
            "What if my price tripled?",
            [("price of one sale", "up_percent")],
            {"price_per_unit": 360},
        ),
        (
            "Suppose I hire two helpers at 9000 each",
            [("how many of them", "becomes"), ("a new monthly cost", "becomes")],
            {"extra_monthly_cost": 18000},
        ),
        (
            "Imagine sales go up 20 percent and rent rises to 30000",
            [("number of sales", "up_percent"), ("Rent", "becomes")],
            {
                "units_per_month": 1800,
                "monthly_cost_name": "Rent",
                "monthly_cost_amount": 30000,
            },
        ),
    ],
)
def test_code_works_out_the_changed_value(text, labels, expected):
    assert read(text, *labels) == expected


def test_a_change_the_plan_cannot_show_is_not_read():
    text = "What if a rival opened 3 shops next door?"
    assert read(text, ("something else", "becomes")) == {}
    assert read(text, ("how many of them", "becomes")) == {}
    # Whatever the reader says, a rival's figure is no change to this plan.
    assert read(text, ("number of sales", "up_by")) == {}


def test_only_an_imagined_change_to_a_saved_plan_is_read():
    assert whatif.applies(["finance"], "What if I sold half as many?", True)
    assert not whatif.applies(["finance"], "What if I sold half as many?", False)
    assert not whatif.applies(["finance"], "What if I sold fewer?", True)
    assert not whatif.applies(["finance"], "My rent is 25000 a month.", True)


@pytest.mark.parametrize(
    ("text", "counts"),
    [
        ("Two crews each fit 15 doors a day for 12 days. How many doors?", True),
        ("How many visits is 14 nurses doing 9 visits each?", True),
        ("Rent is 25000 and each lesson is 400. How many lessons?", False),
        ("I charge 400 and pay 90. How many to break even on 20000?", False),
        ("How many 250 g jars must I sell at 180 to reach 90,000?", False),
        ("What do 12 staff at 18000 cost?", False),
    ],
)
def test_a_count_of_things_is_not_a_money_question(text, counts):
    assert orchestrator.only_counts(text) is counts
    assert money.applies(["finance"], text, [text], False) is not counts


def test_an_order_to_update_the_plan_is_not_a_what_if():
    assert whatif.updates_plan("I now have 24 lakh, not 20 lakh. Update my plan.")
    assert whatif.updates_plan("Change the rent in my finance plan to 30000")
    assert not whatif.updates_plan("What if I update my plan to a rent of 30000?")
    assert not whatif.updates_plan("Update my plan")


def test_the_value_being_replaced_changes_nothing():
    changed = {"opening_cash": 2400000}
    label = ("money available", "becomes")
    assert read("I now have 24 lakh, not 20 lakh. Update my plan.", label) == changed
    assert read("Update my plan from 20 lakh to 24 lakh.", label) == changed
