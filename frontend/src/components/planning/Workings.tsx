import type { ReactNode } from "react";
import { useLanguage } from "../../context/LanguageContext";
import type { FinanceResult } from "../../types/planning";
import { inr } from "./ui";

const share = (x: number) => `${Math.round(x * 1000) / 10}%`;
const money = (n: number) => `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

/** What one sale is made of: price, its own cost, fees and what is left. The parts add up. */
export function UnitBreakdown({ result }: { result: FinanceResult }) {
  const { t } = useLanguage();
  const u = result.unit_economics;
  if (!u) return null;
  const left = u.contribution_per_unit;
  const rows: [string, number, string][] = [[t("Its own cost"), u.variable_cost_per_unit, "bg-[var(--chart-3)]"]];
  if (u.fee_per_unit) rows.push([`${t("Payment and other fees")} (${share(u.fee_share)})`, u.fee_per_unit, "bg-[var(--chart-1)]"]);
  rows.push([t(left < 0 ? "Lost on each one" : "Left for rent, wages and profit"), left, left < 0 ? "bg-forge-risk" : "bg-[var(--chart-2)]"]);
  return (
    <div>
      <div aria-hidden="true" className="flex h-3 gap-0.5 overflow-hidden rounded-full">
        {rows.map(([label, value, tone]) => <span key={label} className={tone} style={{ width: `${(Math.max(value, 0) / Math.max(u.price_per_unit, u.variable_cost_per_unit)) * 100}%` }} />)}
      </div>
      <dl className="mt-3 text-forge-1">
        <div className="flex justify-between gap-4 pb-1.5 font-semibold text-forge-text"><dt>{t("Price")}</dt><dd className="tabular-nums">{money(u.price_per_unit)}</dd></div>
        {rows.map(([label, value, tone], i) => (
          <div key={label} className={`flex justify-between gap-4 py-1.5 ${i === rows.length - 1 ? "border-t border-forge-text/20 font-semibold text-forge-text" : "text-forge-text-secondary"}`}>
            <dt className="flex items-center gap-2"><span aria-hidden="true" className={`h-2 w-2 rounded-full ${tone}`} />{label}</dt>
            <dd className="tabular-nums">{i === rows.length - 1 ? money(value) : `− ${money(value)}`}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/** Every headline figure as the sum that produced it, with the founder's own numbers in it. */
export function Workings({ result }: { result: FinanceResult }) {
  const { t } = useLanguage();
  const { capital: c, unit_economics: u, break_even: be, assumptions: a, steady_month: m, planned_units: units } = result;
  if (!a) return null;
  const fixed = c.monthly_fixed_costs ?? 0;
  const cautious = a.scenario_factors.conservative;
  const running = u && units ? units * cautious * (u.variable_cost_per_unit + u.fee_per_unit) : 0;
  const rows: [string, ReactNode, string][] = [
    [t("Set-up"), t("the sum of your one-time costs"), inr(c.one_time_costs)],
    [t("Working capital"), `${a.working_capital_months} ${t(a.working_capital_months === 1 ? "month" : "months")} × (${inr(fixed)} ${t("fixed")} + ${inr(running)} ${t("for making the sales, at the cautious level")} (${share(cautious)}))`, inr(c.working_capital)],
    [t("Emergency reserve"), `${a.emergency_reserve_months} ${t(a.emergency_reserve_months === 1 ? "month" : "months")} × ${inr(fixed)} ${t("fixed")}`, inr(c.emergency_reserve)],
    [t("Capital needed"), t("the three together"), inr(c.total)],
  ];
  if (be?.available && u) rows.push([t("Break-even"), `${inr(fixed)} ÷ ${money(u.contribution_per_unit)}, ${t("rounded up")}`, `${(be.units_per_month ?? 0).toLocaleString("en-IN")} ${t(result.words?.volume ?? "sales a month")}`]);
  if (m && units && u) rows.push([t("A settled month"), `${units.toLocaleString("en-IN")} × ${money(u.price_per_unit)} − ${inr(m.variable_costs)} − ${inr(m.fixed_costs)}`, `${inr(m.left)} ${t("before tax")}`]);
  return (
    <div className="space-y-3">
      <dl className="divide-y divide-forge-text/10 text-forge-1">
        {rows.map(([name, how, value]) => (
          <div key={name} className="grid gap-x-4 py-2 sm:grid-cols-[9rem_minmax(0,1fr)_auto] print:grid-cols-[minmax(0,1fr)_auto] print:py-1.5">
            <dt className="font-semibold text-forge-text">{name}</dt>
            <dd className="text-forge-text-secondary print:order-last print:col-span-2 print:text-[9pt]">{how}</dd>
            <dd className="font-semibold tabular-nums text-forge-text sm:text-right">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="text-forge-1 text-forge-text-secondary">
        {t("Assumed: sales start at {start} of the plan and reach it after {ramp} months. The cautious case sells {low} of the plan, the optimistic one {high}. Growth after that: {growth} a month. Tax: {tax} of profit.", {
          start: share(a.start_fraction), ramp: a.ramp_months, low: share(a.scenario_factors.conservative), high: share(a.scenario_factors.optimistic), growth: share(a.monthly_growth), tax: share(a.tax_rate),
        })}
        {result.words?.model === "subscription" && ` ${t("Customers who start are assumed to stay.")}`}
      </p>
    </div>
  );
}
