import { GlassCard } from "../../primitives/GlassCard";
import type { BusinessPlan } from "../../types/api";

function formatMoney(amount: number, currency: string | null): string {
  const suffix = currency ? ` ${currency}` : "";
  return `${amount.toLocaleString(undefined, { maximumFractionDigits: 2 })}${suffix}`;
}

const FEASIBILITY_LABEL: Record<BusinessPlan["money_plan"]["launch_feasibility"], string> = {
  enough_info: "Enough information to assess",
  lean_pilot_recommended: "Likely better suited to a lean pilot",
  needs_more_cost_info: "Full launch requires more cost information",
};

/** Product Architecture Correction — Section 3: "What does this cost, and what could it
 * realistically make?" Replaces the old subscription-model revenue calculator (still available
 * further down in Advanced Insights, for ventures it actually fits) with a transparent formula
 * built only from what the founder actually typed, and a budget allocation explicitly labeled as
 * a planning scenario — never a researched cost, never a silently "recommended budget."
 * See backend/app/analysis/business_plan.py. */
export function MoneyPlan({ plan }: { plan: BusinessPlan }) {
  const { money_plan } = plan;
  const { available_capital, budget_allocation, revenue_formula, break_even } = money_plan;


  return (
    <section id="section-money-plan" className="mx-auto w-full max-w-[1100px] scroll-mt-16 px-6 py-8 forge-sm:px-10">
      <p className="forge-eyebrow text-forge-gold">
        Money Plan
        <span className="forge-section-accent text-forge-gold" aria-hidden="true" />
      </p>
      <h2 className="forge-section-title mt-3 max-w-[32ch] text-balance font-forge-sans text-forge-5 font-bold leading-[1.25]">
        What this could realistically cost and make
      </h2>

      <div className="mt-6 grid grid-cols-1 gap-6 forge-lg:grid-cols-2">
        <GlassCard interactive glow="accent" topAccent className="p-6">
          <p className="forge-eyebrow text-forge-gold">Available to start</p>
          <p className="forge-metric forge-money-glow mt-2 font-forge-sans text-forge-6 font-bold">
            {available_capital.amount != null ? formatMoney(available_capital.amount, available_capital.currency) : "Not provided"}
          </p>
          {/* "Can this support a full launch?" read oddly for an already-
              established business (confirmed live) — this neutral phrasing works whether the
              founder is pre-launch or already running, since `launch_feasibility_text` itself
              already gives the stage-appropriate detail either way. */}
          <p className="mt-4 text-forge-1 uppercase tracking-[0.1em] text-forge-helper">Does this budget fit?</p>
          <p className="forge-card-title mt-1">{FEASIBILITY_LABEL[money_plan.launch_feasibility]}</p>
          <p className="forge-body mt-2 text-forge-2">{money_plan.launch_feasibility_text}</p>
        </GlassCard>

        <GlassCard className="p-6">
          <p className="forge-eyebrow text-forge-gold">Budget allocation</p>
          {budget_allocation.available ? (
            <>
              <div className="mt-4 flex flex-col gap-3">
                {budget_allocation.categories.map((cat) => {
                  return (
                    <div key={cat.name}>
                      <div className="flex items-baseline justify-between text-forge-2">
                        <span className="forge-body">{cat.name}</span>
                        <span className="forge-metric forge-money font-medium">
                          {cat.pct}% · {formatMoney(cat.amount, budget_allocation.currency)}
                        </span>
                      </div>
                      <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-forge-text/[.08]">
                        <div className="h-full rounded-full bg-forge-accent-2" style={{ width: `${cat.pct}%` }} />
                      </div>
                      {cat.buy_items && cat.buy_items.length > 0 && (
                        <div className="mt-2 flex flex-col gap-2">
                          <p className="text-forge-1 font-semibold uppercase tracking-[0.08em] text-forge-text">What to actually buy</p>
                          <ul className="flex flex-col gap-1.5">
                            {cat.buy_items.map((item) => {
                              return (
                                <li key={item.item} className="rounded-lg border border-forge-text/[.08] p-2.5">
                                  <div className="flex items-start justify-between gap-2">
                                    <span className="forge-body text-forge-2">{item.item}</span>
                                    <span
                                      className={`shrink-0 rounded-full border px-2 py-0.5 text-[0.65rem] uppercase tracking-wide ${
                                        item.priority === "Essential"
                                          ? "border-forge-gold/40 text-forge-gold"
                                          : "border-forge-surface-border text-forge-helper"
                                      }`}
                                    >
                                      {item.priority}
                                    </span>
                                  </div>
                                  <p className="forge-muted mt-1 text-forge-1">{item.why}</p>
                                </li>
                              );
                            })}
                          </ul>
                        </div>
                      )}
                      {cat.why && <p className="forge-muted mt-2 text-forge-1">{cat.why}</p>}
                    </div>
                  );
                })}
              </div>
              <p className="forge-muted mt-4 text-forge-1">{budget_allocation.note}</p>
              {budget_allocation.assumption_note && (
                <p className="forge-muted mt-2 text-forge-1 italic">{budget_allocation.assumption_note}</p>
              )}
            </>
          ) : (
            <>
              <p className="forge-body mt-3 text-forge-2">{budget_allocation.reason}</p>
              <div className="mt-4 flex flex-col gap-3">
                {(budget_allocation.smallest_starting_plan ?? []).map((tier) => {
                  return (
                    <div key={tier.tier} className="rounded-lg border border-forge-text/[.08] p-3">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="forge-card-title font-semibold">{tier.tier}</span>
                        <span className="forge-metric forge-money font-medium text-forge-gold">{tier.range}</span>
                      </div>
                      <p className="forge-body mt-1 text-forge-2">{tier.description}</p>
                    </div>
                  );
                })}
              </div>
              {budget_allocation.smallest_starting_plan_note && (
                <p className="forge-muted mt-4 text-forge-1">{budget_allocation.smallest_starting_plan_note}</p>
              )}
            </>
          )}
        </GlassCard>
      </div>

      <GlassCard className="mt-6 p-6">
        <p className="forge-eyebrow text-forge-gold">Revenue scenarios</p>
        <p className="forge-muted mt-1 text-forge-1">{revenue_formula.formula_description}</p>
        {revenue_formula.available ? (
          <>
            <div className="mt-4 grid grid-cols-1 gap-4 forge-sm:grid-cols-3">
              {(["conservative", "expected", "strong"] as const).map((key) => (
                <div key={key} className="rounded-lg border border-forge-text/[.08] p-4">
                  <p className="text-forge-1 uppercase tracking-[0.1em] text-forge-helper">{key}</p>
                  <p className="forge-metric forge-money-glow mt-1 font-forge-sans text-forge-4 font-bold">
                    {formatMoney(revenue_formula.monthly_scenarios[key], available_capital.currency)}
                  </p>
                  <p className="forge-muted text-forge-1">per month</p>
                </div>
              ))}
            </div>
            <dl className="forge-muted mt-4 grid grid-cols-2 gap-x-6 gap-y-1 text-forge-1 forge-sm:grid-cols-4">
              {Object.entries(revenue_formula.inputs).map(([key, value]) => (
                <div key={key} className="flex justify-between gap-2">
                  <dt className="capitalize">{key.replaceAll("_", " ")}</dt>
                  <dd className="forge-body font-medium">{value}</dd>
                </div>
              ))}
            </dl>
          </>
        ) : (
          <p className="forge-body mt-3 text-forge-2">{revenue_formula.message}</p>
        )}
      </GlassCard>

      <GlassCard glow="accent-3" className="mt-6 p-6">
        <p className="forge-eyebrow text-forge-cyan">Break-even</p>
        <p className="forge-body mt-2 text-forge-2">{break_even.text}</p>
      </GlassCard>
    </section>
  );
}
