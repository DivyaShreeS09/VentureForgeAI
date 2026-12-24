"""Deterministic revenue scenario calculator — NOT a trained ML model."""

from __future__ import annotations

from app.ml.revenue_defaults import (
    REVENUE_DEFAULTS_VERSION,
    resolve_default_assumptions,
)

SCENARIO_ENGINE_VERSION = "v2-deterministic-with-defaults"

# Conservative/base/optimistic offsets applied as an additive delta around the resolved growth
# rate (not a multiplier) — a multiplier inverts scenario ordering for a negative growth rate
# (e.g. 0.7x of -10% is *less* negative than 1.3x of -10%), which would violate
# conservative <= base <= optimistic. An additive +/-30% delta preserves that ordering regardless
# of the growth rate's sign.
_SCENARIO_GROWTH_DELTA_FRACTION = 0.3
PROJECTION_MONTHS = 12

_DEFAULT_CURRENCY = "INR"

_NON_PRICE_FIELD_UNITS = {
    "initial_customers": "customers",
    "monthly_growth_rate_pct": "%/month",
    "gross_margin_pct": "%",
}


def _field_unit(field: str, currency: str) -> str:
    if field == "price_per_customer_usd":
        return f"{currency}/month"
    return _NON_PRICE_FIELD_UNITS[field]


_USER_SUPPLIED_EXPLANATION = "Founder-supplied assumption."

# Every field except growth rate must be non-negative — a negative price, customer count, or
# margin is never meaningful. `monthly_growth_rate_pct` is the one explicitly documented field
# where the scenario model supports contraction (a shrinking customer base), bounded at -100%
# (losing the entire customer base in a month) — see RevenueAssumptionsPatchRequest's matching
# `ge=-100` bound, which is the single source of truth for this limit.
_FIELD_MIN_VALUE = {
    "price_per_customer_usd": 0.0,
    "initial_customers": 0,
    "monthly_growth_rate_pct": -100.0,
    "gross_margin_pct": 0.0,
}


def _scenario_growth_rate(base_rate: float, scenario: str) -> float:
    delta = abs(base_rate) * _SCENARIO_GROWTH_DELTA_FRACTION
    if scenario == "conservative":
        return base_rate - delta
    if scenario == "optimistic":
        return base_rate + delta
    return base_rate


def _resolve_field(
    field: str,
    user_value: float | int | None,
    default_value: float | int,
    default_explanation: str,
    currency: str,
) -> dict:
    """Resolve field."""
    if user_value is not None and user_value >= _FIELD_MIN_VALUE[field]:
        return {
            "value": user_value,
            "unit": _field_unit(field, currency),
            "assumption_source": "user_supplied",
            "explanation": _USER_SUPPLIED_EXPLANATION,
            "editable": True,
        }
    return {
        "value": default_value,
        "unit": _field_unit(field, currency),
        "assumption_source": "suggested_default",
        "explanation": default_explanation,
        "editable": True,
    }


def estimate_revenue_scenario(
    price_per_customer_usd: float | None,
    initial_customers: int | None,
    monthly_growth_rate_pct: float | None,
    gross_margin_pct: float | None,
    primary_domain: str | None = None,
    model_category_label: str | None = None,
    recurring_revenue_assumption_appropriate: bool | None = None,
    business_archetype: dict | None = None,
    founder_currency: str | None = None,
) -> dict:
    """Always project a 12-month conservative/base/optimistic revenue range. Every one of the 4
    assumptions is independently resolved to either the founder's own value or a versioned,
    domain-aware suggested default (app.ml.revenue_defaults) — never fabricated as a fact, always
    labeled and editable in the response.
    """
    defaults, default_basis = resolve_default_assumptions(
        primary_domain, model_category_label, business_archetype
    )
    currency = (founder_currency or _DEFAULT_CURRENCY).upper()

    resolved = {
        "price_per_customer_usd": _resolve_field(
            "price_per_customer_usd",
            price_per_customer_usd,
            defaults["price_per_customer_usd"],
            defaults["explanation"],
            currency,
        ),
        "initial_customers": _resolve_field(
            "initial_customers",
            initial_customers,
            defaults["initial_customers"],
            defaults["explanation"],
            currency,
        ),
        "monthly_growth_rate_pct": _resolve_field(
            "monthly_growth_rate_pct",
            monthly_growth_rate_pct,
            defaults["monthly_growth_rate_pct"],
            defaults["explanation"],
            currency,
        ),
        "gross_margin_pct": _resolve_field(
            "gross_margin_pct",
            gross_margin_pct,
            defaults["gross_margin_pct"],
            defaults["explanation"],
            currency,
        ),
    }
    missing_assumptions = [
        field
        for field, entry in resolved.items()
        if entry["assumption_source"] == "suggested_default"
    ]

    price = resolved["price_per_customer_usd"]["value"]
    customers_start = resolved["initial_customers"]["value"]
    growth_pct = resolved["monthly_growth_rate_pct"]["value"]
    margin = resolved["gross_margin_pct"]["value"] / 100.0

    scenarios: dict[str, dict] = {}
    for scenario_name in ("conservative", "base", "optimistic"):
        scenario_growth = _scenario_growth_rate(growth_pct, scenario_name) / 100.0
        customers = customers_start
        monthly_revenue: list[float] = []
        for _ in range(PROJECTION_MONTHS):
            monthly_revenue.append(customers * price)
            customers = customers * (1 + scenario_growth)

        annual_revenue = sum(monthly_revenue)
        scenarios[scenario_name] = {
            "annual_revenue_usd": round(annual_revenue, 2),
            "annual_gross_profit_usd": round(annual_revenue * margin, 2),
            "month_12_customers": round(customers, 1),
            "month_12_monthly_revenue_usd": round(monthly_revenue[-1], 2),
        }

    financial_model_mismatch = recurring_revenue_assumption_appropriate is False
    if financial_model_mismatch:
        disclaimer = (
            "This is a calculator, not a prediction — it's not based on historical data and it's "
            "not a guarantee of what you'll actually make. These four inputs (a price per customer "
            "per month, a monthly growth rate, a gross margin) assume a recurring, per-customer "
            "revenue model — that assumption doesn't fit this kind of business well. Treat every "
            "number below as illustrative only; the planning inputs that actually matter here — "
            "orders per day, average order value, operating days, fixed monthly costs — aren't "
            "captured by this calculator at all yet. Your Money Plan section below uses the "
            "formula that actually matches this kind of business — treat that one as the primary "
            "number, and this calculator as an optional what-if tool only."
        )
    else:
        disclaimer = (
            "This is a calculator, not a prediction — it's not based on historical data and it's "
            "not a guarantee of what you'll actually make. Every number below is either one you "
            "gave me or a clearly labeled placeholder; look at each field to see which is which. "
            "These four inputs (a price per customer per month, a monthly growth rate, and the "
            "share of each sale you actually keep after costs — gross margin) assume a recurring, "
            "per-customer revenue model. If your business actually makes money a different way — "
            "per transaction, per project, per unit sold, or through how many people pass by a "
            'physical location (footfall) rather than signed-up "customers" — treat these '
            "numbers as illustrative only, and adjust the assumptions to match how you actually "
            "expect to get paid."
        )

    if currency != _DEFAULT_CURRENCY:
        for entry in resolved.values():
            if entry["assumption_source"] == "suggested_default":
                entry["explanation"] += (
                    f" This starting number was picked at an Indian ({_DEFAULT_CURRENCY}) price "
                    f"scale — since this system has no researched pricing benchmark for {currency}, "
                    "treat the scale (not just the number) as a rough placeholder and replace it "
                    "with a real price for your own market as soon as you have one."
                )

    return {
        "engine_version": SCENARIO_ENGINE_VERSION,
        "revenue_defaults_version": REVENUE_DEFAULTS_VERSION,
        "available": True,
        "default_basis": default_basis,
        "missing_assumptions": missing_assumptions,
        "assumptions": resolved,
        "scenarios": scenarios,
        "founder_currency": currency,
        # v1-compat: the old flat `assumptions_used` shape (bare numbers, no provenance) is kept
        # for any existing consumer that reads it directly — see the frontend's RevenueEstimate
        # type, which now prefers `assumptions` but still accepts this.
        "assumptions_used": {
            field: entry["value"] for field, entry in resolved.items()
        },
        "financial_model_mismatch": financial_model_mismatch,
        "disclaimer": disclaimer,
    }
