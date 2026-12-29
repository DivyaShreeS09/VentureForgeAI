"""The finance engine is checked against figures worked out by hand, not against itself."""

import pytest
from app.analysis import financial_model as fm
from app.analysis.financial_model import CostLine, FinanceInputs
from pydantic import ValidationError


def line(name, amount, **kw):
    return CostLine(name=name, amount=amount, **kw)


def simple(**over):
    base = dict(
        price_per_unit=100,
        units_per_month=100,
        variable_cost_per_unit=40,
        monthly_fixed_costs=[line("rent", 3000)],
        one_time_costs=[line("setup", 5000)],
        opening_cash=10000,
        ramp_months=0,
        horizon_months=3,
        working_capital_months=0,
        emergency_reserve_months=0,
    )
    base.update(over)
    return FinanceInputs(**base)


def test_rupees_round_halves_up_not_to_even():
    assert [fm.rupees(x) for x in (0.5, 1.5, 2.5, 2.4, 2.6)] == [1, 2, 3, 2, 3]


def test_break_even_by_hand():
    # 60,000 / (120 - 45) = 800 units; 800 x 120 = 96,000
    be = fm.break_even(60000, 120, 45)
    assert be["available"] and be["units_per_month"] == 800
    assert be["revenue_per_month"] == 96000 and be["contribution_per_unit"] == 75
    assert be["contribution_margin"] == 0.625


def test_break_even_rounds_units_up_and_counts_fees():
    # contribution = 120 x 0.95 - 45 = 69; 60,000 / 69 = 869.6 -> 870
    assert fm.break_even(60000, 120, 45, 0.05)["units_per_month"] == 870


@pytest.mark.parametrize("price,var", [(45, 45), (40, 45)])
def test_break_even_refuses_when_each_sale_loses_money(price, var):
    result = fm.break_even(1000, price, var)
    assert result["available"] is False and "loses money" in result["reason"]


def test_capital_needed_by_hand():
    inputs = simple(
        units_per_month=500,
        variable_cost_per_unit=45,
        price_per_unit=120,
        monthly_fixed_costs=[line("rent", 30000)],
        one_time_costs=[line("equipment", 100000), line("deposit", 50000)],
        working_capital_months=2,
        emergency_reserve_months=1,
        opening_cash=300000,
    )
    cap = fm.capital_needed(inputs)
    # working capital: 2 x (30,000 fixed + 350 conservative units x 45) = 91,500
    assert cap["one_time_costs"] == 150000
    assert cap["working_capital"] == 91500
    assert cap["emergency_reserve"] == 30000
    assert cap["total"] == 271500
    assert cap["surplus_or_shortfall"] == 28500


def test_cash_flow_by_hand_without_ramp():
    flow = fm.plan(simple())["cash_flow"]
    # operating profit each month = 100x100 - 100x40 - 3000 = 3000; cash starts 10,000 - 5,000
    assert [m["operating_profit"] for m in flow["expected"]["months"]] == [3000] * 3
    assert [m["cash_at_end"] for m in flow["expected"]["months"]] == [
        8000,
        11000,
        14000,
    ]
    assert flow["expected"]["setup_cost_recovered_in_month"] == 2
    assert flow["expected"]["cash_runs_out_in_month"] is None


def test_conservative_and_optimistic_scale_the_volume():
    flow = fm.plan(simple(conservative_factor=0.7, optimistic_factor=1.3))["cash_flow"]
    # conservative: 70 units -> 7,000 - 2,800 - 3,000 = 1,200 a month
    assert [m["cash_at_end"] for m in flow["conservative"]["months"]] == [
        6200,
        7400,
        8600,
    ]
    assert flow["conservative"]["setup_cost_recovered_in_month"] is None
    # optimistic: 130 units -> 13,000 - 5,200 - 3,000 = 4,800 a month
    assert [m["cash_at_end"] for m in flow["optimistic"]["months"]] == [
        9800,
        14600,
        19400,
    ]


def test_tax_is_charged_on_positive_profit_only():
    flow = fm.plan(simple(tax_rate=0.2))["cash_flow"]["expected"]["months"]
    assert [m["tax"] for m in flow] == [600, 600, 600]
    assert flow[0]["cash_at_end"] == 5000 + 2400
    loss = fm.plan(simple(units_per_month=10, tax_rate=0.5))["cash_flow"]["expected"]
    assert all(m["tax"] == 0 for m in loss["months"])


def test_sales_ramp_up_then_grow():
    inputs = simple(
        ramp_months=2, start_fraction=0.5, monthly_growth=0.1, horizon_months=5
    )
    units = [m["units"] for m in fm.plan(inputs)["cash_flow"]["expected"]["months"]]
    # month 1 = 50%, month 2 = 75%, then steady (100) and 10% growth a month
    assert units == [50.0, 75.0, 100.0, 110.0, 121.0]


def test_cash_running_out_is_found_and_runway_month_reported():
    inputs = simple(
        units_per_month=10,
        variable_cost_per_unit=0,
        monthly_fixed_costs=[line("rent", 2000)],
        one_time_costs=[line("setup", 9000)],
    )
    expected = fm.plan(inputs)["cash_flow"]["expected"]
    # cash after setup 1,000; each month loses 1,000
    assert [m["cash_at_end"] for m in expected["months"]] == [0, -1000, -2000]
    assert expected["cash_runs_out_in_month"] == 2
    assert expected["lowest_cash"] == -2000 and expected["lowest_cash_month"] == 3


def test_sensitivity_row_by_hand():
    rows = fm.sensitivity(simple())
    price_up = next(r for r in rows if r["parameter"] == "price" and r["change"] == 0.1)
    # price 110: revenue 11,000 - 4,000 - 3,000 = 4,000 a month; cash 5,000 + 12,000 = 17,000
    assert price_up["cash_at_end_of_horizon"] == 17000
    assert price_up["difference_from_expected"] == 3000
    assert price_up["break_even_units"] == 43  # 3,000 / 70 = 42.9
    assert len(rows) == 16


def test_fitting_a_smaller_budget_drops_optional_items_largest_first():
    inputs = simple(
        one_time_costs=[
            line("oven", 50000),
            line("sign board", 10000, essential=False),
            line("sound system", 25000, essential=False),
        ],
        monthly_fixed_costs=[line("rent", 10000)],
        working_capital_months=2,
        emergency_reserve_months=1,
        units_per_month=0,
        opening_cash=100000,
    )
    # needed: 85,000 + 2 x 10,000 + 10,000 = 115,000
    assert fm.capital_needed(inputs)["total"] == 115000
    result = fm.fit_to_budget(inputs, 100000)
    assert [s["action"] for s in result["steps"]] == ["Postpone or skip 'sound system'"]
    assert result["steps"][0]["saves"] == 25000 and result["needed_after"] == 90000
    assert result["fits"] is True and result["still_short_by"] == 0


def test_cushion_cuts_are_marked_as_reducing_the_safety_margin():
    inputs = simple(
        one_time_costs=[line("oven", 80000)],
        monthly_fixed_costs=[line("rent", 10000)],
        working_capital_months=3,
        emergency_reserve_months=2,
        units_per_month=0,
        opening_cash=100000,
    )
    # needed 80,000 + 30,000 + 20,000 = 130,000; nothing optional to drop
    result = fm.fit_to_budget(inputs, 100000)
    assert [s["reduces_safety_margin"] for s in result["steps"]] == [True, True]
    assert result["needed_after"] == 90000 and result["fits"]


def test_a_budget_that_cannot_be_met_says_how_short_it_stays():
    inputs = simple(
        one_time_costs=[line("oven", 80000)],
        monthly_fixed_costs=[line("rent", 10000)],
        working_capital_months=0,
        emergency_reserve_months=0,
        units_per_month=0,
        opening_cash=50000,
    )
    result = fm.fit_to_budget(inputs, 50000)
    assert result["fits"] is False and result["still_short_by"] == 30000


def test_missing_inputs_are_listed_and_their_sections_left_out():
    result = fm.plan(FinanceInputs(monthly_fixed_costs=[line("rent", 5000)]))
    assert "price per unit" in result["missing_inputs"]
    assert "cash_flow" not in result and "break_even" not in result
    assert result["capital"]["total"] > 0


@pytest.mark.parametrize(
    "bad",
    [
        {"price_per_unit": 0},
        {"price_per_unit": -5},
        {"units_per_month": -1},
        {"other_variable_share": 1.0},
        {"horizon_months": 0},
        {"horizon_months": 61},
        {"tax_rate": 0.9},
        {"conservative_factor": 1.5},
        {"optimistic_factor": 0.5},
        {"one_time_costs": [{"name": "x", "amount": -1}]},
        {"one_time_costs": [{"name": "x", "amount": 1e12}]},
        {"monthly_fixed_costs": [{"name": "", "amount": 5}]},
    ],
)
def test_nonsense_inputs_are_rejected_before_any_arithmetic(bad):
    with pytest.raises(ValidationError):
        FinanceInputs(**bad)


def test_the_same_inputs_always_give_the_same_plan():
    inputs = simple(ramp_months=2, monthly_growth=0.05, tax_rate=0.1)
    assert fm.plan(inputs) == fm.plan(inputs)


def test_the_summary_states_the_numbers_and_never_promises_profit():
    text = fm.summarize(fm.plan(simple(opening_cash=4000)))
    assert "Capital needed: ₹5,000" in text and "₹1,000 short" in text
    assert "Break-even: 50 sales" in text
    for word in ("guarantee", "will make", "certain"):
        assert word not in text.lower()


def test_cost_sources_are_counted_and_labelled_unverified():
    inputs = simple(
        one_time_costs=[
            line("oven", 100, source="quote"),
            line("table", 50, source="estimate"),
        ]
    )
    sources = fm.plan(inputs)["cost_sources"]
    assert (
        sources["quote"] == 1
        and sources["estimate"] == 1
        and sources["user_entered"] == 1
    )
    assert "None of these figures is a verified market price" in sources["note"]


def test_money_is_written_with_indian_digit_groups():
    written = [fm.rupees_text(n) for n in (0, 999, 1000, 921920, 12345678)]
    assert written == ["₹0", "₹999", "₹1,000", "₹9,21,920", "₹1,23,45,678"]
    assert fm.rupees_text(-38.5) == "-₹38.50"


def test_break_even_is_not_shown_as_zero_when_no_monthly_cost_is_entered():
    result = fm.break_even(0, 120, 45)
    assert result["available"] is False and "units_per_month" not in result
    assert "monthly costs" in result["reason"]


def test_money_below_the_set_up_cost_runs_out_before_opening():
    inputs = FinanceInputs(
        one_time_costs=[CostLine(name="Oven", amount=20000)],
        monthly_fixed_costs=[CostLine(name="Rent", amount=1000)],
        price_per_unit=100,
        units_per_month=1000,
        opening_cash=10000,
    )
    result = fm.plan(inputs)
    # 10,000 - 20,000 leaves -10,000 before a first month that earns far more.
    flow = result["cash_flow"]["conservative"]
    assert flow["cash_runs_out_in_month"] == 0 and flow["lowest_cash"] == -10000
    assert "runs out while setting up" in fm.summarize(result)


def test_unknown_funding_is_never_summed_up_as_cash_in_hand():
    inputs = FinanceInputs(
        one_time_costs=[CostLine(name="Oven", amount=20000)],
        monthly_fixed_costs=[CostLine(name="Rent", amount=1000)],
        price_per_unit=100,
        units_per_month=5,
    )
    said = fm.summarize(fm.plan(inputs))
    assert "cash after" not in said and "less than you start with" in said


def test_binary_fractions_do_not_add_a_sale_to_the_break_even():
    # 0.21 / (1.10 - 1.03) is exactly 3, but 3.0000000000000004-ish in binary.
    assert fm.break_even(0.21, 1.10, 1.03)["units_per_month"] == 3
