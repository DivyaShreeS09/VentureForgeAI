"""Deterministic financial scenarios and launch-feasibility calculations."""


def round_money(amount: float) -> int:
    """Never presents fake precision (e.g. Rs.7,483) as if it were a researched cost — every
    amount here is a planning share of a round starting budget, so it's rounded to a step a
    founder would actually think in: nearest 10 under Rs.1,000, nearest 100 under Rs.10,000,
    nearest 500 above that."""
    if amount < 1_000:
        step = 10
    elif amount < 10_000:
        step = 100
    else:
        step = 500
    return int(round(amount / step) * step)


_SCENARIO_BAND = 0.20


_WEEKS_PER_MONTH = 4.33


def scenario_range(monthly_value: float) -> dict:
    # This is a genuinely computed value (price x count x days),
    # never invented — but presenting it to 2 decimal places (e.g. Rs.47,438.85) reads as fake
    # precision no real revenue estimate can honestly claim. Rounded to the same realistic step
    # `round_money` already uses for budget amounts, for the same reason.
    return {
        "conservative": round_money(monthly_value * (1 - _SCENARIO_BAND)),
        "expected": round_money(monthly_value),
        "strong": round_money(monthly_value * (1 + _SCENARIO_BAND)),
    }


def build_revenue_formula(
    track: str,
    price_per_unit: float | None,
    unit_count: float | None,
    operating_days_per_week: int | None,
) -> dict:
    if track == "physical_local":
        missing = [
            name
            for value, name in (
                (price_per_unit, "average order value"),
                (unit_count, "customers per day"),
                (operating_days_per_week, "operating days per week"),
            )
            if value is None
        ]
        if missing:
            return {
                "available": False,
                "formula_description": "monthly revenue = average order value x customers per day x operating days per month",
                "missing_inputs": missing,
                "message": f"Add {', '.join(missing)} to unlock your revenue scenario.",
            }
        operating_days_per_month = operating_days_per_week * _WEEKS_PER_MONTH
        monthly = price_per_unit * unit_count * operating_days_per_month
        return {
            "available": True,
            "formula_description": "monthly revenue = average order value x customers per day x operating days per month",
            "inputs": {
                "average_order_value": price_per_unit,
                "customers_per_day": unit_count,
                "operating_days_per_week": operating_days_per_week,
                "operating_days_per_month": round(operating_days_per_month, 1),
            },
            "monthly_scenarios": scenario_range(monthly),
        }

    if track == "ecommerce":
        missing = [
            name
            for value, name in (
                (price_per_unit, "average order value"),
                (unit_count, "orders per month"),
            )
            if value is None
        ]
        if missing:
            return {
                "available": False,
                "formula_description": "monthly revenue = average order value x orders per month",
                "missing_inputs": missing,
                "message": f"Add {', '.join(missing)} to unlock your revenue scenario.",
            }
        monthly = price_per_unit * unit_count
        return {
            "available": True,
            "formula_description": "monthly revenue = average order value x orders per month",
            "inputs": {
                "average_order_value": price_per_unit,
                "orders_per_month": unit_count,
            },
            "monthly_scenarios": scenario_range(monthly),
        }

    if track == "service":
        missing = [
            name
            for value, name in (
                (price_per_unit, "price per client/session"),
                (unit_count, "client count"),
            )
            if value is None
        ]
        if missing:
            return {
                "available": False,
                "formula_description": "monthly revenue = clients x average price per client",
                "missing_inputs": missing,
                "message": f"Add {', '.join(missing)} to unlock your revenue scenario.",
            }
        monthly = price_per_unit * unit_count
        return {
            "available": True,
            "formula_description": "monthly revenue = clients x average price per client",
            "inputs": {"price_per_client": price_per_unit, "client_count": unit_count},
            "monthly_scenarios": scenario_range(monthly),
        }

    # digital / general — same shape as the existing subscription calculator's core two inputs,
    # just surfaced here as a plain, disclosed formula rather than a 12-month growth simulation.
    missing = [
        name
        for value, name in (
            (price_per_unit, "price per customer"),
            (unit_count, "customer count"),
        )
        if value is None
    ]
    if missing:
        return {
            "available": False,
            "formula_description": "monthly revenue = customers x price per customer",
            "missing_inputs": missing,
            "message": f"Add {', '.join(missing)} to unlock your revenue scenario.",
        }
    monthly = price_per_unit * unit_count
    return {
        "available": True,
        "formula_description": "monthly revenue = customers x price per customer",
        "inputs": {"price_per_customer": price_per_unit, "customer_count": unit_count},
        "monthly_scenarios": scenario_range(monthly),
    }
