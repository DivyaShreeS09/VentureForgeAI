import type { RevenueScenario } from "../types/api";

/** The same arithmetic as backend/app/ml/revenue_scenario.py, so an edited assumption updates at
 * once. A preview only: nothing is saved. Growth varies by plus or minus 30 points, not a
 * factor, so the scenarios keep their order when growth is negative. */

const SCENARIO_GROWTH_DELTA_FRACTION = 0.3;
const PROJECTION_MONTHS = 12;

function scenarioGrowthRate(baseRatePct: number, scenario: "conservative" | "base" | "optimistic"): number {
  const delta = Math.abs(baseRatePct) * SCENARIO_GROWTH_DELTA_FRACTION;
  if (scenario === "conservative") return baseRatePct - delta;
  if (scenario === "optimistic") return baseRatePct + delta;
  return baseRatePct;
}

export function recalculateScenarios(
  pricePerCustomerUsd: number,
  initialCustomers: number,
  monthlyGrowthRatePct: number,
  grossMarginPct: number,
): { conservative: RevenueScenario; base: RevenueScenario; optimistic: RevenueScenario } {
  const margin = grossMarginPct / 100;
  const build = (scenario: "conservative" | "base" | "optimistic"): RevenueScenario => {
    const growthRate = scenarioGrowthRate(monthlyGrowthRatePct, scenario) / 100;
    let customers = initialCustomers;
    let annualRevenue = 0;
    let lastMonthlyRevenue = 0;
    for (let i = 0; i < PROJECTION_MONTHS; i++) {
      lastMonthlyRevenue = customers * pricePerCustomerUsd;
      annualRevenue += lastMonthlyRevenue;
      customers = customers * (1 + growthRate);
    }
    return {
      annual_revenue_usd: Math.round(annualRevenue * 100) / 100,
      annual_gross_profit_usd: Math.round(annualRevenue * margin * 100) / 100,
      month_12_customers: Math.round(customers * 10) / 10,
      month_12_monthly_revenue_usd: Math.round(lastMonthlyRevenue * 100) / 100,
    };
  };
  return { conservative: build("conservative"), base: build("base"), optimistic: build("optimistic") };
}
