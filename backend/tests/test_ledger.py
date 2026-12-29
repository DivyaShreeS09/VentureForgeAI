"""Money questions as a ledger: the sums, and the refusal to give a total with a gap in it."""

import asyncio
import json

import pytest
from app.analysis import ledger
from app.assistant import money


def line(name, kind, amount, per, count=None, count_per=None, item=None):
    return dict(
        name=name, kind=kind, amount=amount, per=per,
        count=count, count_per=count_per, item=item,
    )  # fmt: skip


def book(*entries, **more):
    return ledger.Ledger(entries=list(entries), **more)


def test_income_costs_quantities_and_periods_reconcile():
    r = ledger.statement(
        book(
            line("cakes", "income", 500, "sale", 10, "day", "cake"),
            line("ingredients", "cost", 200, "sale"),
            line("rent", "cost", 20000, "month"),
            line("helpers", "cost", 9000, "month", 2),
            line("insurance", "cost", 12000, "year"),
            line("app fee", "cost", 10, "percent_of_income"),
            line("oven", "cost", 80000, "once"),
            open_days_per_month=26,
        )
    )
    assert r["monthly_income"] == 130000
    # 260 x 200 + 20000 + 18000 + 1000 + 13000
    assert r["monthly_costs"] == 104000
    assert r["left_a_month"] == 26000
    assert r["payback_months"] == 4  # 80000 / 26000, rounded up
    # Each cake adds 500 - 50 - 200; fixed costs are 39000.
    assert r["break_even"]["units_per_month"] == 156
    assert sum(x["amount"] for x in r["lines"] if x["kind"] == "cost") == 104000 + 80000


def test_two_products_keep_their_own_costs():
    sales = (
        line("bread", "income", 50, "sale", 100, "month", "bread"),
        line("cake", "income", 600, "sale", 20, "month", "cake"),
    )
    r = ledger.statement(
        book(
            *sales,
            line("bread cost", "cost", 20, "sale", None, None, "bread"),
            line("cake cost", "cost", 250, "sale", None, None, "cake"),
        )
    )
    assert r["left_a_month"] == 17000 - 2000 - 5000
    with pytest.raises(ledger.Unclear, match="which product packing"):
        ledger.statement(book(*sales, line("packing", "cost", 5, "sale")))


def test_a_missing_figure_is_asked_for_and_never_assumed():
    r = ledger.statement(
        book(
            line("tiffins", "income", 90, "sale", 60, "day"),
            line("rent", "cost", 8000, "month"),
        )
    )
    assert r["missing"] == ["days open a month"]
    assert r["monthly_income"] is None and r["left_a_month"] is None
    text, _ = ledger.render(r)
    assert text.startswith("I can't work that out fully yet.")
    assert "days open a month" in text


@pytest.mark.parametrize(
    "entries, more, expected",
    [
        (
            [
                line("savings", "money_in_hand", 500000, "once"),
                line("setup", "cost", 200000, "once"),
                line("rent", "cost", 30000, "month"),
            ],
            {"asked": "enough_money"},
            "about 10 months",
        ),
        (
            [
                line("savings", "money_in_hand", 100000, "once"),
                line("rent", "cost", 30000, "month"),
            ],
            {"months": 6},
            "₹80,000 short",
        ),
        (
            [
                line("soap", "income", 85, "sale"),
                line("making", "cost", 30, "sale"),
                line("fixed", "cost", 11000, "month"),
                line("profit wanted", "target_profit", 20000, "month"),
            ],
            {"asked": "units_for_target"},
            "564 sales a month to reach that profit",
        ),
        (
            [
                line("fees", "income", 1000, "month", 10),
                line("rent", "cost", 15000, "month"),
            ],
            {},
            "You lose ₹5,000 a month",
        ),
    ],
)
def test_the_answer_to_what_was_asked(entries, more, expected):
    text, _ = ledger.render(ledger.statement(book(*entries, **more)))
    assert expected in text


def test_figures_are_found_in_words_lakhs_and_not_in_sizes_or_years():
    text = money.digits("Twenty two students, 2.5L saved, two lakh loan, rent 15k")
    assert money.figures(text) == [22, 250000, 200000, 15000]
    assert money.figures("300 sq ft near the 12th cross, open since 2019") == []


def test_a_cost_left_out_stops_the_total():
    src = money.Sources("I have 2.5 lakh. Blender 45000, counter 60000, advance 90000.")
    entries = [
        line("savings", "money_in_hand", 250000, "once"),
        line("blender", "cost", 45000, "once"),
        line("counter", "cost", 60000, "once"),
    ]
    with pytest.raises(ledger.Unclear, match="₹90,000"):
        money.check(book(*entries), src)
    entries.append(line("advance", "cost", 90000, "once"))
    assert money.check(book(*entries), src)["left_in_hand"] == 55000


def test_made_up_and_repeated_amounts_are_refused():
    src = money.Sources("Rent 15000 and wages 9000")
    rent = line("rent", "cost", 15000, "month")
    assert (
        "Nobody gave"
        in money.problems(
            book(
                rent,
                line("wages", "cost", 9000, "month"),
                line("gas", "cost", 500, "month"),
            ),
            src,
        )[0]
    )
    assert (
        "more often"
        in money.problems(
            book(
                rent,
                line("deposit", "cost", 15000, "once"),
                line("w", "cost", 9000, "month"),
            ),
            src,
        )[0]
    )


def test_costs_on_record_are_named_when_a_result_leaves_them_out():
    src = money.Sources(
        "20 members pay 1500 a month and rent is 12000 a month",
        recorded=[("trainer salary", 10000, "saved finance plan")],
    )
    members = line("members", "income", 1500, "month", 20)
    rent = line("rent", "cost", 12000, "month")
    notes = money.check(book(members, rent), src)["notes"]
    assert notes == [
        "On record but not counted here: trainer salary ₹10,000 (saved finance plan)."
    ]
    trainer = line("trainer salary", "cost", 10000, "month")
    result = money.check(book(members, rent, trainer), src)
    assert result["left_a_month"] == 8000 and not result["notes"]


def test_a_cost_with_no_period_shows_both_readings():
    src = money.Sources("18 kids pay 1500 a month and the piano is 11000")
    kids = line("kids", "income", 1500, "month", 18)
    result = money.check(book(kids, line("piano", "cost", 11000, "once")), src)
    assert result["left_a_month"] == 27000
    assert result["notes"] == [
        "I read piano as paid once. If you pay it every month: "
        "You keep ₹16,000 a month."
    ]


class Reader:
    """Answers the ledger question, then the one about how often each cost is paid."""

    def __init__(self, *answers):
        self.answers = list(answers)

    async def complete_json(self, messages, schema):
        return json.dumps(self.answers.pop(0))


SETUP = (
    "I have 6 lakh. The press is 210000 and the wiring 35000. Then 40000 every month."
)
PRESS_AND_WIRING = [
    line("savings", "money_in_hand", 600000, "once"),
    line("press", "cost", 210000, "once"),
    line("wiring", "cost", 35000, "month"),
    line("running costs", "cost", 40000, "month"),
]


def test_a_cost_read_two_ways_follows_the_list_it_was_named_in():
    labels = {"entries": PRESS_AND_WIRING, "asked": "enough_money"}
    reader = Reader(labels, labels, {"1": "once", "2": "once"})
    src = money.Sources(money.digits(SETUP))
    read = asyncio.run(money.read(reader, src))
    assert [e["per"] for e in read["entries"]] == ["once", "once", "once", "month"]
    result = money.check(ledger.Ledger.model_validate(read), src)
    assert result["one_time_costs"] == 245000
    assert result["months_covered"] == 8  # 355000 / 40000


def test_a_cost_assumed_monthly_also_shows_the_other_answer():
    src = money.Sources(money.digits(SETUP))
    result = money.check(book(*PRESS_AND_WIRING, asked="enough_money"), src)
    assert result["months_covered"] == 5  # 390000 / 75000
    assert any(
        n.startswith("I read wiring as monthly. If wiring is paid once: ")
        and "8 months" in n
        for n in result["notes"]
    )


def test_a_cost_smaller_than_one_sale_is_questioned_as_monthly():
    src = money.Sources("juice is 38 a glass, 10 to make, overheads 14000 a month")
    juice = line("juice", "income", 38, "sale")
    overheads = line("overheads", "cost", 14000, "month")
    monthly = book(juice, line("making", "cost", 10, "month"), overheads)
    assert any("making each one" in d for d in money._doubts(monthly, src))
    each = book(juice, line("making", "cost", 10, "sale"), overheads)
    assert not any("making each one" in d for d in money._doubts(each, src))


EVENTS = "An event earns 18000, materials 7000 each. 6 a month and a helper at 12000 monthly."
EVENT = line("events", "income", 18000, "sale", 6, "month")
MATERIALS = line("materials", "cost", 7000, "sale")
HELPER = line("helper", "cost", 12000, "month")
RIGHT = {"entries": [EVENT, MATERIALS, HELPER]}
HELPER_ONCE = {"entries": [EVENT, MATERIALS, {**HELPER, "per": "once"}]}
MATERIALS_ONCE = {"entries": [EVENT, {**MATERIALS, "per": "once"}, HELPER]}
AS_INCOME = {"entries": [EVENT, MATERIALS, {**HELPER, "kind": "income"}]}


def read_and_check(*readings, text=EVENTS, **known):
    src = money.Sources(money.digits(text), **known)
    book = asyncio.run(money.read(Reader(*readings), src))
    return money.check(ledger.Ledger.model_validate(book), src)


def test_two_readings_must_agree_and_a_third_decides():
    assert read_and_check(RIGHT, RIGHT)["left_a_month"] == 54000
    assert read_and_check(HELPER_ONCE, RIGHT, RIGHT)["left_a_month"] == 54000


def test_no_total_is_given_when_no_two_readings_agree():
    with pytest.raises(ledger.Unclear, match="haven't given a total"):
        read_and_check(MATERIALS_ONCE, RIGHT, AS_INCOME)


def test_a_remembered_copy_of_a_figure_is_not_a_second_cost():
    src = money.Sources(EVENTS, recorded=[("rent", 12000, "what you told me")])
    twice = book(EVENT, MATERIALS, HELPER, line("rent", "cost", 12000, "month"))
    assert any("more often" in p for p in money.problems(twice, src))


def test_a_subtotal_the_reader_added_is_dropped():
    honey = line("honey", "income", 180, "sale", 40, "week")
    subtotal = line("weekly sales", "income", 7200, "week")
    src = money.Sources("I sell 40 kg a week at 180 a kilo")
    result = money.check(book(honey, subtotal, asked="revenue"), src)
    assert result["monthly_income"] == 31200  # 7200 x 52 / 12


def test_an_advance_is_paid_out_unless_a_customer_paid_it():
    src = money.Sources("We have 850000. Shop advance 100000")
    held = line("savings", "money_in_hand", 850000, "once")
    advance = line("shop advance", "money_in_hand", 100000, "once")
    assert money.check(book(held, advance), src)["left_in_hand"] == 750000
    paid = {**advance, "name": "customer advance"}
    assert money.check(book(held, paid), src)["money_in_hand"] == 950000


def test_another_shops_figure_is_no_part_of_the_sum():
    src = money.Sources(
        "The rival store pays 42000 in rent. Ours comes to 26000 a month"
    )
    rival = line("rival rent", "cost", 42000, "month")
    ours = line("our rent", "cost", 26000, "month")
    result = money.check(book(rival, ours, asked="total_cost"), src)
    assert result["monthly_costs"] == 26000
    assert "Not part of the sum: 42000 (someone else's)." in result["notes"]


def test_money_with_nothing_to_set_against_it_is_not_a_sum():
    savings = {"entries": [line("savings", "money_in_hand", 1200000, "once")]}
    src = money.Sources("Pretend I had 1200000, what would change?")
    assert asyncio.run(money.read(Reader(savings), src)) == {}


def test_an_old_amount_that_was_replaced_is_not_added():
    src = money.Sources("Our rent rose from 15000 to 17500. Power is 4000 a month.")
    rows = [line(n, "cost", a, "month") for n, a in
            (("old rent", 15000), ("rent", 17500), ("power", 4000))]  # fmt: skip
    result = money.check(book(*rows, asked="total_cost"), src)
    assert result["monthly_costs"] == 21500
    assert "Not part of the sum: 15000 (the old amount)." in result["notes"]


def test_an_amount_the_person_rejects_is_not_added():
    src = money.Sources("My price is 49 a month, not 99. 500 users pay.")
    rows = book(
        line("price", "income", 49, "month", 500),
        line("old price", "income", 99, "month"),
    )
    assert money.check(rows, src)["monthly_income"] == 24500


def test_a_figure_given_earlier_gives_way_to_its_new_value():
    src = money.Sources(
        "Suppose the landlord asked for 21000 a month. Would we cope?",
        ["We pay 15000 a month in rent and 4000 a month for power."],
    )
    rows = book(
        line("rent", "cost", 15000, "month"),
        line("new rent", "cost", 21000, "month"),
        line("power", "cost", 4000, "month"),
        asked="total_cost",
    )
    assert money.check(rows, src)["monthly_costs"] == 25000


def test_the_period_in_the_words_beats_the_label():
    src = money.Sources(
        "An annual pass is 2400 each, 50 people. Space is 3000 a month."
    )
    result = money.check(
        book(
            line("annual pass", "income", 2400, "month", 50),
            line("space", "cost", 3000, "month"),
        ),
        src,
    )
    assert result["left_a_month"] == 7000


def test_a_customers_advance_is_part_of_the_price():
    src = money.Sources(
        "Buyers gave 20000 advance. The job is 70000, it costs me 45000"
    )
    result = money.check(
        book(
            line("advance", "money_in_hand", 20000, "once"),
            line("job", "income", 70000, "once"),
            line("cost", "cost", 45000, "once"),
        ),
        src,
    )
    assert "25,000" in ledger.render(result)[0].split("\n")[0]


@pytest.mark.parametrize(
    "text, per, monthly",
    [
        ("12 learners pay 4000 every quarter", "quarter", 16000),
        ("12 learners pay 4000 every three months", "quarter", 16000),
        ("12 learners pay 4000 once in 2 months", "two_months", 24000),
        ("12 learners pay 4000 half-yearly", "half_year", 8000),
    ],
)
def test_longer_periods_are_brought_to_a_month(text, per, monthly):
    # The reader wrote "month"; the words beside the figure decide.
    src = money.Sources(money.digits(text))
    wrong = book(line("fees", "income", 4000, "month", 12), asked="revenue")
    assert money.check(wrong, src)["monthly_income"] == monthly
    right = book(line("fees", "income", 4000, per, 12), asked="revenue")
    assert money.check(right, src)["monthly_income"] == monthly


def test_a_quarter_of_something_is_not_a_period():
    assert not money._EVERY["quarter"].search("a quarter of the 40 seats are empty")


@pytest.mark.parametrize(
    "text, price, buyers",
    [
        ("I charge 999 a month and expect 40 clinics in year 1.", 999, 40),
        ("My price is 49 a month. What would 500 paying users bring in?", 49, 500),
    ],
)
def test_a_number_of_buyers_is_never_added_up_as_money(text, price, buyers):
    src = money.Sources(text)
    for label in ("income", "target_profit"):
        wrong = book(
            line("fee", "income", price, "month"),
            line("target", label, buyers, "year"),
        )
        with pytest.raises(ledger.Unclear):
            money.check(wrong, src)
    right = book(line("fee", "income", price, "month", buyers))
    assert money.check(right, src)["monthly_income"] == price * buyers


@pytest.mark.parametrize(
    "text",
    [
        "We get 5000 from donations and 20000 from ticket sales a month.",
        "The hall brings 5000 a month and 20000 comes in from classes.",
        "Members give 5000 rupees and visitors 20000 rupees a month.",
    ],
)
def test_two_real_incomes_are_still_added_up(text):
    incomes = book(
        line("first", "income", 5000, "month"),
        line("second", "income", 20000, "month"),
    )
    assert money.check(incomes, money.Sources(text))["monthly_income"] == 25000


def test_how_many_members_cover_the_costs_reads_the_fee_as_the_price_of_one():
    text = "Rent is 18000, a coordinator 22000, membership is 400 a month."
    read = book(
        line("Rent", "cost", 18000, "month"),
        line("Coordinator", "cost", 22000, "month"),
        line("Membership", "income", 400, "month"),
    )
    asked = money.Sources(f"{text} How many members to break even?")
    result = ledger.statement(money._without_guesses(read, asked))
    assert result["break_even"]["units_per_month"] == 100
    plain = money._without_guesses(read, money.Sources(f"{text} What is left?"))
    assert [e.per for e in plain.entries] == ["month"] * 3


def test_a_follow_up_keeps_the_figures_of_the_message_before():
    src = money.Sources(
        "And if rent goes up to 24000?",
        ["Rent is 18000, a helper 22000, a pass 400 a month. How many to break even?"],
    )
    read = book(
        line("Rent", "cost", 24000, "month"), line("Pass", "income", 400, "month")
    )
    assert any("22,000" in d for d in money._doubts(read, src))
    assert money._without_guesses(read, src).entries[1].per == "sale"
    alone = money.Sources("Rent is 24000 and a pass is 400 a month.", src.earlier)
    assert not any("message before" in d for d in money._doubts(read, alone))


def test_what_one_sale_leaves_needs_no_sales_figure():
    read = book(
        line("lining", "cost", 85, "sale", 3),
        line("tailoring", "cost", 450, "sale"),
        line("dress", "income", 1400, "sale"),
    )
    text, headline = ledger.render(ledger.statement(read))
    assert headline == 695 and "lining ₹255, tailoring ₹450" in text
    with_rent = book(
        *(e.model_dump() for e in read.entries), line("rent", "cost", 6950, "month")
    )
    assert ledger.statement(with_rent)["break_even"]["units_per_month"] == 10


def test_a_cost_given_beside_the_price_of_a_visit_is_paid_for_each_visit():
    src = money.Sources(
        "I charge 600 a visit and travel costs me 120. My monthly costs are 24,000. "
        "How many visits to break even?"
    )
    read = book(
        line("visit", "income", 600, "sale"),
        line("travel", "cost", 120, "once"),
        line("running costs", "cost", 24000, "month"),
        asked="break_even",
    )
    result = money.check(money._without_guesses(read, src), src)
    assert result["break_even"]["units_per_month"] == 50
    assert any("travel" in n and "each sale" in n for n in result["notes"])


def test_two_ways_to_charge_are_compared_and_never_added_together():
    src = money.Sources(
        "Compare charging parents 60 a month with charging the school 6,000 a month for "
        "150 children."
    )
    read = book(
        line("parents", "income", 60, "month", 150),
        line("school", "income", 6000, "month"),
        asked="revenue",
    )
    text, _ = ledger.render(money.check(read, src))
    assert "₹3,000 more a month" in text and "₹9,000" in text and "₹6,000" in text
    assert "15,000" not in text


def test_a_fixed_offer_is_better_for_few_jobs_and_a_rate_for_many():
    src = money.Sources(
        "A society offers 15,000 a month for unlimited calls, or 450 a call. Which is "
        "better for me?"
    )
    read = book(
        line("society", "income", 15000, "month"),
        line("call", "income", 450, "sale"),
        asked="advice",
    )
    text, _ = ledger.render(money.check(read, src))
    assert "Up to 33 a month, ₹15,000 fixed" in text and "from 34, ₹450" in text
    assert "limit" in text
