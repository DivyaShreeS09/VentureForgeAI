import { useMemo, useState } from "react";
import { GlassCard } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";

function formatMoney(amount: number, currency: string | null): string {
  const rounded = Math.round(amount);
  const formatted = currency === "INR" ? rounded.toLocaleString("en-IN") : rounded.toLocaleString(undefined);
  const prefix = currency === "INR" ? "₹" : "";
  const suffix = currency && currency !== "INR" ? ` ${currency}` : "";
  return `${prefix}${formatted}${suffix}`;
}

interface FieldConfig {
  key: string;
  label: string;
  unit?: string;
  min: number;
  max: number;
  step: number;
  defaultValue: number;
}

const TRACK_CONFIG: Record<
  string,
  { volumeLabel: string; formula: string; fields: (inputs: Record<string, number>) => FieldConfig[] }
> = {
  physical_local: {
    volumeLabel: "customers per day",
    formula: "price x customers/day x operating days/month",
    fields: (i) => [
      { key: "price", label: "Average order value", min: 5, max: 2000, step: 5, defaultValue: i.average_order_value ?? 50 },
      { key: "volume", label: "Customers per day", min: 1, max: 500, step: 1, defaultValue: i.customers_per_day ?? 30 },
      { key: "days", label: "Operating days per week", min: 1, max: 7, step: 1, defaultValue: i.operating_days_per_week ?? 6 },
    ],
  },
  ecommerce: {
    volumeLabel: "orders per month",
    formula: "average order value x orders per month",
    fields: (i) => [
      { key: "price", label: "Average order value", min: 5, max: 5000, step: 5, defaultValue: i.average_order_value ?? 800 },
      { key: "volume", label: "Orders per month", min: 1, max: 5000, step: 5, defaultValue: i.orders_per_month ?? 60 },
    ],
  },
  service: {
    volumeLabel: "clients per month",
    formula: "price per client x clients per month",
    fields: (i) => [
      { key: "price", label: "Price per client/session", min: 50, max: 20000, step: 50, defaultValue: i.price_per_client ?? 800 },
      { key: "volume", label: "Clients per month", min: 1, max: 200, step: 1, defaultValue: i.client_count ?? 8 },
    ],
  },
  digital: {
    volumeLabel: "customers",
    formula: "price per customer x customer count",
    fields: (i) => [
      { key: "price", label: "Price per customer/month", min: 10, max: 50000, step: 10, defaultValue: i.price_per_customer ?? 500 },
      { key: "volume", label: "Customer count", min: 1, max: 5000, step: 1, defaultValue: i.customer_count ?? 20 },
    ],
  },
};
TRACK_CONFIG.general = TRACK_CONFIG.service;

const SCENARIO_BAND = 0.2;

export function LiveEstimateCalculator({ plan }: { plan: BusinessPlan }) {
  const config = TRACK_CONFIG[plan.track] ?? TRACK_CONFIG.general;
  const revenueFormula = plan.money_plan.revenue_formula;
  const fields = useMemo(
    () => config.fields(revenueFormula.available ? revenueFormula.inputs : {}),
    [config, revenueFormula],
  );
  const currency = plan.money_plan.available_capital.currency;

  const [values, setValues] = useState<Record<string, number>>(() =>
    Object.fromEntries(fields.map((f) => [f.key, f.defaultValue])),
  );
  const [costPerUnit, setCostPerUnit] = useState(0);
  const [monthlyFixedCosts, setMonthlyFixedCosts] = useState(0);

  const price = values.price ?? 0;
  const volume = values.volume ?? 0;
  const daysMultiplier = plan.track === "physical_local" ? (values.days ?? 6) * 4.33 : 1;
  const effectiveVolume = plan.track === "physical_local" ? volume * daysMultiplier : volume;

  const monthlyRevenue = price * effectiveVolume;

  const scenarios = (["conservative", "expected", "strong"] as const).map((key) => {
    const multiplier = key === "conservative" ? 1 - SCENARIO_BAND : key === "strong" ? 1 + SCENARIO_BAND : 1;
    const revenue = monthlyRevenue * multiplier;
    const scaledVolume = effectiveVolume * multiplier;
    const grossProfit = revenue - costPerUnit * scaledVolume;
    const operatingProfit = grossProfit - monthlyFixedCosts;
    return { key, revenue, grossProfit, operatingProfit };
  });

  const maxRevenue = Math.max(...scenarios.map((s) => s.revenue), 1);

  return (
    <section id="section-live-calculator" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-cyan">Live Estimate Calculator</p>
      <h2 className="forge-section-title mt-3 max-w-[36ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        Change the numbers, see it recalculate instantly
      </h2>
      <p className="forge-muted mt-2 text-forge-1">{config.formula}</p>

      <div className="mt-6 grid grid-cols-1 gap-6 forge-lg:grid-cols-[minmax(0,320px)_1fr]">
        <GlassCard glow="accent-3" className="p-6">
          <p className="forge-eyebrow text-forge-cyan">Your inputs</p>
          <div className="mt-4 space-y-5">
            {fields.map((f) => (
              <div key={f.key}>
                <div className="flex items-baseline justify-between text-forge-2">
                  <label htmlFor={`calc-${f.key}`} className="forge-body">
                    {f.label}
                  </label>
                  <span className={`forge-metric font-medium ${f.key === "price" ? "forge-money" : "text-forge-warm"}`}>
                    {f.key === "price" ? formatMoney(values[f.key] ?? 0, currency) : Math.round(values[f.key] ?? 0)}
                  </span>
                </div>
                <input
                  id={`calc-${f.key}`}
                  type="range"
                  min={f.min}
                  max={f.max}
                  step={f.step}
                  value={values[f.key] ?? f.defaultValue}
                  onChange={(e) => setValues((prev) => ({ ...prev, [f.key]: Number(e.target.value) }))}
                  className="mt-2 w-full accent-forge-accent-2"
                />
              </div>
            ))}

            <div className="border-t border-forge-text/[.08] pt-4">
              <div className="flex items-baseline justify-between text-forge-2">
                <label htmlFor="calc-cost-per-unit" className="forge-body">
                  Cost per {config.volumeLabel === "customers per day" ? "sale" : "unit"} (optional)
                </label>
                <span className="forge-metric forge-money font-medium">{formatMoney(costPerUnit, currency)}</span>
              </div>
              <input
                id="calc-cost-per-unit"
                type="range"
                min={0}
                max={Math.max(price, 100)}
                step={Math.max(1, Math.round(price / 100))}
                value={costPerUnit}
                onChange={(e) => setCostPerUnit(Number(e.target.value))}
                className="mt-2 w-full accent-forge-accent-2"
              />
            </div>

            <div>
              <div className="flex items-baseline justify-between text-forge-2">
                <label htmlFor="calc-fixed-costs" className="forge-body">
                  Other monthly fixed costs (optional)
                </label>
                <span className="forge-metric forge-money font-medium">{formatMoney(monthlyFixedCosts, currency)}</span>
              </div>
              <input
                id="calc-fixed-costs"
                type="range"
                min={0}
                max={Math.max(monthlyRevenue, 1000)}
                step={Math.max(1, Math.round(monthlyRevenue / 100))}
                value={monthlyFixedCosts}
                onChange={(e) => setMonthlyFixedCosts(Number(e.target.value))}
                className="mt-2 w-full accent-forge-accent-2"
              />
            </div>
          </div>
          <p className="forge-muted mt-4 text-forge-1">
            Cost fields are optional planning inputs you're entering here, not researched figures — leave them at 0 to see revenue only.
          </p>
        </GlassCard>

        <GlassCard interactive glow="accent" topAccent className="p-6">
          <p className="forge-eyebrow text-forge-gold">Result</p>
          <div className="mt-4 grid grid-cols-1 gap-4 forge-sm:grid-cols-3">
            {scenarios.map((s) => (
              <div key={s.key} className="rounded-lg border border-forge-text/[.08] p-4">
                <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">{s.key}</p>
                <p className="forge-metric forge-money-glow mt-1 font-forge-sans text-forge-5 font-bold">{formatMoney(s.revenue, currency)}</p>
                <p className="forge-muted text-forge-1">revenue / month</p>
                {(costPerUnit > 0 || monthlyFixedCosts > 0) && (
                  <>
                    <p className="forge-metric forge-positive mt-2 text-forge-2 font-medium">{formatMoney(s.grossProfit, currency)}</p>
                    <p className="forge-muted text-forge-1">gross profit</p>
                    <p className="forge-metric forge-validation mt-2 text-forge-2 font-medium">{formatMoney(s.operatingProfit, currency)}</p>
                    <p className="forge-muted text-forge-1">operating profit</p>
                  </>
                )}
                <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-forge-text/[.08]">
                  <div
                    className="h-full rounded-full bg-forge-accent-2 transition-[width] duration-200"
                    style={{ width: `${Math.max(2, (s.revenue / maxRevenue) * 100)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </GlassCard>
      </div>
    </section>
  );
}
