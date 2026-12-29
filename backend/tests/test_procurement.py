"""Procurement arithmetic checked against figures worked out by hand."""

import pytest
from app.analysis import financial_model as fm
from app.analysis import procurement as pr
from app.analysis.procurement import Item, Option
from pydantic import ValidationError


def opt(kind, price, **kw):
    return Option(kind=kind, unit_price=price, **kw)


def test_buying_costs_quantity_times_price_plus_delivery():
    item = Item(name="chairs", quantity=8, options=[opt("new", 1500, delivery=500)])
    row = pr.plan([item])["items"][0]["chosen"]
    assert (row["upfront"], row["monthly"], row["total_over_horizon"]) == (
        12500,
        0,
        12500,
    )


def test_renting_costs_monthly_rent_plus_deposit_and_delivery():
    item = Item(
        name="espresso machine",
        quantity=2,
        options=[opt("rent", 3000, deposit=5000, delivery=400)],
    )
    c = pr.plan([item], horizon_months=6)["items"][0]["chosen"]
    assert c["upfront"] == 5400 and c["monthly"] == 6000
    assert c["total_over_horizon"] == 5400 + 6 * 6000


def test_cheapest_over_the_horizon_is_chosen_unless_the_person_chose():
    options = [opt("new", 40000), opt("used", 22000), opt("rent", 3000)]
    item = Item(name="oven", options=options)
    row = pr.plan([item], horizon_months=12)["items"][0]
    # new 40,000; used 22,000; rent 36,000 over a year
    assert row["chosen"]["kind"] == "used" and row["chosen_by"] == "lowest total cost"
    assert row["price_range"] == {"low": 22000, "high": 40000}
    picked = pr.plan([item.model_copy(update={"chosen": "new"})])["items"][0]
    assert picked["chosen"]["kind"] == "new" and picked["chosen_by"] == "the person"


def test_a_longer_horizon_can_flip_rent_to_buy():
    item = Item(name="oven", options=[opt("used", 22000), opt("rent", 3000)])
    assert pr.plan([item], 6)["items"][0]["chosen"]["kind"] == "rent"
    assert pr.plan([item], 12)["items"][0]["chosen"]["kind"] == "used"


@pytest.mark.parametrize(
    "buy,deposit,rent,expected",
    [
        (12000, 0, 1000, 11),  # equal at month 12, so cheaper for the first 11
        (
            12000,
            2000,
            1000,
            9,
        ),  # 2,000 + 9 x 1,000 = 11,000 < 12,000; month 10 is equal
        (12000, 12000, 1000, None),  # the deposit alone matches the price
        (12000, 0, 12001, 0),  # the first month's rent already exceeds the price
    ],
)
def test_rent_versus_buy_months(buy, deposit, rent, expected):
    item = Item(name="x", options=[opt("new", buy), opt("rent", rent, deposit=deposit)])
    result = pr.plan([item])["items"][0]["rent_vs_buy"]
    assert result["rent_cheaper_for_months"] == expected


def test_free_rent_is_cheaper_for_as_long_as_it_lasts():
    item = Item(name="x", options=[opt("new", 500), opt("rent", 0, deposit=100)])
    result = pr.plan([item])["items"][0]["rent_vs_buy"]
    assert result["rent_cheaper_for_months"] is None  # no month count applies
    assert "for as long as it is rented" in result["reading"]


def test_an_item_with_no_price_is_never_priced_and_is_listed_for_a_quote():
    result = pr.plan(
        [Item(name="signage"), Item(name="chairs", options=[opt("new", 100)])]
    )
    assert result["needs_a_quote"] == ["signage"]
    assert (
        result["items"][0]["chosen"] is None
        and result["items"][0]["price_range"] is None
    )
    assert result["totals"]["one_time"] == 100


def test_totals_split_essential_from_optional_and_one_time_from_monthly():
    items = [
        Item(name="oven", options=[opt("new", 40000)]),
        Item(name="sound system", essential=False, options=[opt("new", 9000)]),
        Item(name="grinder", options=[opt("rent", 1500, deposit=2000)]),
    ]
    totals = pr.plan(items, horizon_months=3)["totals"]
    # grinder over 3 months: 2,000 + 3 x 1,500 = 6,500 beats buying; oven is the only option
    assert totals == {
        "one_time": 51000,
        "monthly": 1500,
        "essential_one_time": 42000,
        "optional_one_time": 9000,
        "goods": 49000,
        "delivery": 0,
        "deposit": 2000,
    }


def test_chosen_options_become_finance_lines_that_keep_their_source():
    items = [
        Item(name="oven", options=[opt("new", 40000, source="quote")]),
        Item(name="sign", essential=False, options=[opt("new", 3000)]),
        Item(name="grinder", options=[opt("rent", 1500, deposit=2000)]),
        Item(name="pending item"),
    ]
    one_time, monthly = pr.finance_lines(pr.plan(items, horizon_months=3))
    assert [(c.name, c.amount, c.essential, c.source) for c in one_time] == [
        ("oven", 40000, True, "quote"),
        ("sign", 3000, False, "estimate"),
        ("grinder", 2000, True, "estimate"),
    ]
    assert [(c.name, c.amount) for c in monthly] == [("grinder (rent)", 1500)]
    capital = fm.capital_needed(
        fm.FinanceInputs(
            one_time_costs=one_time,
            monthly_fixed_costs=monthly,
            working_capital_months=0,
            emergency_reserve_months=0,
        )
    )
    assert capital["one_time_costs"] == 45000


def test_summary_states_totals_and_what_still_needs_a_price():
    text = pr.summarize(
        pr.plan([Item(name="chairs", options=[opt("new", 100)]), Item(name="sign")])
    )
    assert "₹100 up front" in text and "Needs a price: sign." in text


def test_the_plan_is_deterministic_and_says_prices_are_unverified():
    items = [Item(name="oven", options=[opt("new", 40000), opt("rent", 3000)])]
    assert pr.plan(items) == pr.plan(items)
    assert "none is a verified market price" in pr.plan(items)["note"]


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "", "options": []},
        {"name": "x", "quantity": 0},
        {"name": "x", "options": [{"kind": "lease", "unit_price": 1}]},
        {"name": "x", "options": [{"kind": "new", "unit_price": -1}]},
        {"name": "x", "options": [{"kind": "new", "unit_price": 1, "source": "web"}]},
        {"name": "x", "chosen": "borrow"},
    ],
)
def test_invalid_items_are_rejected(bad):
    with pytest.raises(ValidationError):
        Item(**bad)


def test_a_price_of_zero_still_needs_a_price():
    item = Item(name="oven", options=[opt("new", 0), opt("used", 9000)], chosen="new")
    result = pr.plan([item])
    assert result["needs_a_quote"] == ["oven"] and result["totals"]["one_time"] == 0
    # Not choosing lets the priced option stand.
    free = pr.plan([item.model_copy(update={"chosen": None})])
    assert free["totals"]["one_time"] == 9000


def test_the_cheaper_of_two_quotes_of_one_kind_is_used():
    item = Item(name="oven", options=[opt("new", 8000), opt("new", 9000)], chosen="new")
    assert pr.plan([item])["totals"]["one_time"] == 8000


def test_a_cost_entered_in_finance_and_procurement_is_pointed_out():
    inputs = fm.FinanceInputs(
        one_time_costs=[
            fm.CostLine(name="Espresso machines", amount=1),
            fm.CostLine(name="Rent deposit", amount=1),
        ]
    )
    items = [Item(name="espresso machine", options=[opt("new", 5)]), Item(name="rent")]
    assert pr.counted_twice(inputs, items) == [
        {"cost": "Espresso machines", "item": "espresso machine"}
    ]


def test_a_redesigned_part_updates_its_size_but_not_the_words_a_person_wrote():
    from app.analysis import design_product as dp
    from app.analysis import procurement
    from app.schemas.venture_plans import ProcurementDocument
    from app.services import design_procurement as sync

    def seat(width):
        part = dp.Part(id="part-1", name="Seat", shape="box", size=[width, 400, 40])
        return sync.product_lines(dp.Product(name="Stool", parts=[part]))

    first = sync.proposal(seat(400), None, "product")["document"]
    first.items[0].options = [procurement.Option(kind="new", unit_price=900)]
    changed = sync.proposal(seat(600), first, "product")
    row = next(c for c in changed["changes"] if c["item"] == "Seat")
    item = changed["document"].items[0]
    assert row["action"] == "update"
    assert item.specification.startswith("600 x 400 x 40 mm")
    assert item.options[0].unit_price == 900

    own = ProcurementDocument(
        items=[procurement.Item(name="Seat", specification="teak, from my uncle")]
    )
    kept = sync.proposal(seat(600), own, "product")
    assert kept["document"].items[0].specification == "teak, from my uncle"


def test_a_need_bought_under_a_fuller_name_is_not_proposed_again():
    from app.analysis import design_product as dp
    from app.services import design_procurement as sync

    lamp = dp.Product(
        name="Lamp",
        parts=[dp.Part(id="p1", name="Shade", shape="box", size=[100, 100, 100])],
        needs=[dp.Need(name="Battery", why="It runs without a plug", kind="component")],
    )
    assert "Battery" in [x.name for x in sync.product_lines(lamp)]
    bought = sync.product_lines(lamp, bought={"Lithium battery 12 V": 2})
    assert "Battery" not in [x.name for x in bought]

    # What the design itself put on the list is still needed, so it is not taken off again.
    listed = sync.proposal(sync.product_lines(lamp), None, "product")["document"]
    names = {i.name: i.quantity for i in listed.items}
    again = sync.proposal(sync.product_lines(lamp, bought=names), listed, "product")
    assert {c["action"] for c in again["changes"]} == {"unchanged"}

    # A fuller name and another quantity are the founder's own, and stay.
    battery = next(i for i in listed.items if i.name == "Battery")
    battery.name, battery.quantity = "Lithium battery 12 V", 2
    names = {i.name: i.quantity for i in listed.items}
    kept = sync.proposal(sync.product_lines(lamp, bought=names), listed, "product")
    assert {c["action"] for c in kept["changes"]} == {"unchanged"}


def test_rent_entered_twice_is_noticed_and_a_bought_item_is_not():
    def item(kind):
        option = {"kind": kind, "unit_price": 900}
        return Item.model_validate({"name": "Fridge", "options": [option]})

    typed = {"monthly_fixed_costs": [{"name": "Fridge rent", "amount": 900}]}
    inputs = fm.FinanceInputs.model_validate(typed)
    assert pr.counted_twice(inputs, [item("rent")])
    assert not pr.counted_twice(inputs, [item("new")])
