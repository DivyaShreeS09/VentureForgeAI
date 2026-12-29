import { useCallback, useEffect, useRef, useState } from "react";
import * as api from "../../services/api";
import { Button } from "../../primitives/Button";
import { useLanguage } from "../../context/LanguageContext";
import { budgetWords } from "../../discovery/questions";
import { useGuide } from "../../hooks/useGuide";
import type { CostLine, FinanceDocument, FinanceInputs, FinanceResult, VersionInfo } from "../../types/planning";
import { CashChart } from "./CashChart";
import { UnitBreakdown, Workings } from "./Workings";
import { Loading, Figure, Meter, Panel } from "../../primitives/Workspace";
import { Field, Notice, NumberInput, describeError, downloadText, inputClass, inr, toCsv, shortDate } from "./ui";

const EMPTY: FinanceInputs = {
  revenue_model: "sale",
  sold_as: "",
  one_time_costs: [],
  monthly_fixed_costs: [],
  price_per_unit: null,
  variable_cost_per_unit: 0,
  units_per_month: null,
  opening_cash: 0,
  working_capital_months: 2,
  emergency_reserve_months: 1,
  tax_rate: 0,
  horizon_months: 12,
  ramp_months: 3,
  start_fraction: 0.4,
  monthly_growth: 0,
  other_variable_share: 0,
};

const SCENARIOS = ["conservative", "expected", "optimistic"] as const;

function LineEditor({
  title,
  lines,
  onChange,
  disabled,
}: {
  title: string;
  lines: CostLine[];
  onChange: (lines: CostLine[]) => void;
  disabled: boolean;
}) {
  const { t } = useLanguage();
  const set = (i: number, patch: Partial<CostLine>) => onChange(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  return (
    <fieldset className="space-y-2">
      <legend className="text-forge-2 text-forge-text">{title}</legend>
      {lines.map((line, i) => (
        <div key={i} className="grid grid-cols-[minmax(0,1fr)_8rem_2.25rem] items-center gap-x-2 gap-y-1 border-b border-forge-text/[.08] pb-3">
          <div className="col-span-3"><Field label={t("Item")} hideLabel>
            <input className={inputClass} placeholder={t("Item")} disabled={disabled} value={line.name} onChange={(e) => set(i, { name: e.target.value })} />
          </Field></div>
          <label className="text-forge-1 text-forge-text-tertiary">
            <span className="sr-only">{t("Source")}: {line.name}</span>
            <select className="min-h-[44px] w-full bg-transparent disabled:opacity-60" disabled={disabled} value={line.source} onChange={(e) => set(i, { source: e.target.value as CostLine["source"] })}>
              <option value="user_entered">{t("My figure")}</option>
              <option value="estimate">{t("My estimate")}</option>
              <option value="quote">{t("Supplier quote")}</option>
            </select>
          </label>
          <Field label={`${t("Amount (₹)")}: ${line.name}`} hideLabel>
            <input type="number" min={0} className={`${inputClass} text-right tabular-nums`} placeholder="₹" disabled={disabled} value={line.amount || ""} onChange={(e) => set(i, { amount: Number(e.target.value) })} />
          </Field>
          <button type="button" disabled={disabled} className="min-h-[44px] text-forge-text-tertiary hover:text-forge-text disabled:opacity-50" onClick={() => onChange(lines.filter((_, j) => j !== i))} aria-label={`${t("Remove")} ${line.name || t("item")}`}>✕</button>
        </div>
      ))}
      <Button variant="secondary" type="button" disabled={disabled} onClick={() => onChange([...lines, { name: "", amount: 0, essential: true, source: "user_entered" }])}>
        {t("Add a line")}
      </Button>
    </fieldset>
  );
}

/** The four figures a founder asks for first. */
function KeyFigures({ result }: { result: FinanceResult }) {
  const { t } = useLanguage();
  const c = result.capital;
  const gap = c.surplus_or_shortfall;
  return (
    <dl className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <Figure label={t(c.provisional ? "Needed so far" : "Capital needed")} value={inr(c.total)} note={c.provisional ? t("Provisional: some costs are not entered") : `${inr(c.one_time_costs)} ${t("up front")}`} />
      {c.available === null || gap === null ? (
        <div className="col-span-1 xl:col-span-2"><Figure label={t("Funds available")} value={t("Funding not yet confirmed")} note={t("Enter the money you have, even if it is 0.")} /></div>
      ) : (
        <>
          <Figure label={t("Funds available")} value={inr(c.available)} note={c.total > 0 ? `${Math.round((c.available / c.total) * 100)}% ${t("covered")}` : undefined} />
          <Figure label={gap < 0 ? t("Shortfall") : t("Left over")} value={inr(Math.abs(gap))} tone={gap < 0 ? "text-forge-risk" : "text-forge-confirmed"} />
        </>
      )}
      <Figure
        label={t("Break-even")}
        value={result.break_even?.available ? (result.break_even.units_per_month ?? 0).toLocaleString("en-IN") : "—"}
        note={result.break_even?.available ? `${t(result.words?.volume ?? "sales a month")} (≈ ${inr(result.break_even.revenue_per_month ?? 0)})` : result.break_even?.reason && t(result.break_even.reason)}
      />
    </dl>
  );
}

function Results({ result }: { result: FinanceResult }) {
  const { t } = useLanguage();
  const c = result.capital;
  const flow = result.cash_flow;
  const monthEnds = (s: (typeof SCENARIOS)[number]) => flow![s].months.map((m) => m.cash_at_end);
  return (
    <div className="space-y-4" aria-live="polite">
      {result.missing_inputs.length > 0 && (
        <Notice tone="warn">{t("Still needed for a full picture")}: {result.missing_inputs.join(", ")}.</Notice>
      )}
      {flow && (
        <Panel title={t("Cash at the end of each month, in three planning scenarios")}>
          <CashChart series={Object.fromEntries(SCENARIOS.map((s) => [s, monthEnds(s)]))} />
          {result.capital.available === null && <p className="mt-2 text-forge-1 text-forge-text-secondary">{t("Funding not yet confirmed, so these lines start at ₹0.")}</p>}
          <dl className="mt-4 grid gap-px overflow-hidden rounded-forge-md bg-forge-text/[.1] sm:grid-cols-3">
            {SCENARIOS.map((s) => {
              const cash = monthEnds(s);
              const end = cash[cash.length - 1];
              return (
                <div key={s} className="bg-forge-surface-1 px-4 py-3">
                  <dt className="text-forge-1 capitalize text-forge-text-tertiary">{t(s)}</dt>
                  <dd className={`text-forge-4 font-semibold tabular-nums ${end < 0 && c.available !== null ? "text-forge-risk" : "text-forge-text"}`}>{inr(end)}</dd>
                  <dd className="text-forge-1 text-forge-text-tertiary">{t("Month")} {cash.length}{c.available !== null && <> · {t("lowest")} {inr(Math.min(...cash))}</>}</dd>
                  {c.available !== null && flow[s].cash_runs_out_in_month !== null && (
                    <dd className="text-forge-1 text-forge-risk">{flow[s].cash_runs_out_in_month === 0 ? t("cash runs out while setting up") : `${t("cash runs out in month")} ${flow[s].cash_runs_out_in_month}`}</dd>
                  )}
                </div>
              );
            })}
          </dl>
          <details className="mt-3">
            <summary className="min-h-[44px] cursor-pointer py-2 text-forge-2 text-forge-text">{t("Month-by-month table")}</summary>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-forge-1 tabular-nums">
                <caption className="sr-only">{t("Cash at the end of each month, in three planning scenarios")}</caption>
                <thead>
                  <tr className="text-forge-text-tertiary">
                    <th scope="col" className="py-1 pr-3">{t("Month")}</th>
                    {SCENARIOS.map((s) => <th key={s} scope="col" className="py-1 pr-3 capitalize">{t(s)}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {flow.expected.months.map((m, i) => (
                    <tr key={m.month} className="border-t border-forge-text/[.08]">
                      <th scope="row" className="py-1 pr-3 font-normal">{m.month}</th>
                      {SCENARIOS.map((s) => {
                        const cash = flow[s].months[i].cash_at_end;
                        return <td key={s} className={`py-1 pr-3 ${cash < 0 && c.available !== null ? "text-forge-risk" : ""}`}>{inr(cash)}</td>;
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </Panel>
      )}
      <Panel title={t("What the capital is for")}>
        <Meter
          label={t("Capital needed")}
          parts={[
            { label: t("Setup (one-time)"), value: c.one_time_costs, display: inr(c.one_time_costs) },
            { label: t("Working capital"), value: c.working_capital, display: inr(c.working_capital) },
            { label: t("Emergency reserve"), value: c.emergency_reserve, display: inr(c.emergency_reserve) },
          ]}
        />
        {result.procurement_included && (
          <p className="mt-3 text-forge-1 text-forge-text-secondary">
            {t("Includes your chosen procurement options")}: {inr(result.procurement_included.one_time)} {t("up front")}, {inr(result.procurement_included.monthly)} {t("a month")}.
            {result.procurement_included.for_one_unit && ` ${t("Parts from the product design are for one product. Enter what each further one costs to make under its own cost.")}`}
            {result.procurement_included.needs_a_quote.length > 0 && ` ${t("Still needs a price")}: ${result.procurement_included.needs_a_quote.join(", ")}.`}
          </p>
        )}
      </Panel>
      {result.unit_economics && (
        <Panel title={t(result.words?.model === "subscription" ? "What one customer pays for, each month" : "What one sale is made of")}><UnitBreakdown result={result} /></Panel>
      )}
      <details className="rounded-forge-lg metal-panel px-5">
        <summary className="min-h-[52px] cursor-pointer py-3.5 text-forge-2 font-semibold text-forge-text">{t("How each figure is worked out")}</summary>
        <div className="pb-5"><Workings result={result} /></div>
      </details>
      {result.fit_to_budget && ((result.fit_to_budget.short_by ?? 0) > 0 || result.fit_to_budget.steps.length > 0) && (
        <Panel title={t("Ways to close the gap")}>
          {(result.fit_to_budget.reduce_first ?? []).length > 0 && (
            <>
              <p className="text-forge-2 font-semibold text-forge-text">{t("First: make the largest set-up costs smaller")}</p>
              <p className="text-forge-1 text-forge-text-secondary">{t("Ask for a used, rented or smaller version, or leave it out of a first trial. No saving is assumed until you have a price.")}</p>
              <ul className="mb-4 mt-2 divide-y divide-forge-text/[.08] text-forge-2">
                {result.fit_to_budget.reduce_first!.map((x) => <li key={x.name} className="flex justify-between gap-4 py-2"><span>{x.name}</span><span className="tabular-nums">{inr(x.amount)}</span></li>)}
              </ul>
            </>
          )}
          {result.fit_to_budget.steps.length > 0 && <p className="text-forge-2 font-semibold text-forge-text">{t("Last: postpone or hold less")}</p>}
          <ul className="divide-y divide-forge-text/[.08] text-forge-2 text-forge-text-secondary">
            {result.fit_to_budget.steps.map((s) => (
              <li key={s.action} className="flex flex-wrap justify-between gap-x-4 py-2">
                <span>{s.action}{s.reduces_safety_margin ? ` (${t("reduces your safety margin")})` : ""}</span>
                <span className="tabular-nums text-forge-text">{t("saves")} {inr(s.saves)}</span>
              </li>
            ))}
          </ul>
          {result.fit_to_budget.still_short_by > 0 && (
            <p className="mt-2 text-forge-1 text-forge-risk">{t("Still short by")} {inr(result.fit_to_budget.still_short_by)}.</p>
          )}
        </Panel>
      )}
      <p className="text-forge-1 text-forge-text-tertiary">{result.cost_sources.note}</p>
    </div>
  );
}

/** The calculated figures as a spreadsheet: the same numbers the page shows, nothing added. */
function exportFigures(r: FinanceResult) {
  const rows: (string | number | null | undefined)[][] = [
    ["Figure", "Amount (INR)"],
    ["Startup costs", r.capital.one_time_costs],
    ["Working capital", r.capital.working_capital],
    ["Emergency reserve", r.capital.emergency_reserve],
    ["Capital needed", r.capital.total],
    ["Price of one", r.unit_economics?.price_per_unit],
    ["Own cost of one", r.unit_economics?.variable_cost_per_unit],
    ["Payment and other fees on one", r.unit_economics?.fee_per_unit],
    ["Left from one", r.unit_economics?.contribution_per_unit],
    ["Money available", r.capital.available],
    ["Surplus or shortfall", r.capital.surplus_or_shortfall],
    ["Break-even units per month", r.break_even?.units_per_month],
    ["Break-even revenue per month", r.break_even?.revenue_per_month],
  ];
  for (const [name, flow] of Object.entries(r.cash_flow ?? {})) {
    rows.push([], [`Cash at the end of each month: ${name} scenario`], ["Month", "Cash (INR)"]);
    flow.months.forEach((m, i) => rows.push([i + 1, m.cash_at_end]));
  }
  downloadText("finance-figures.csv", toCsv(rows), "text/csv");
}

export function FinancePanel({ startupId, canWrite: mayWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [doc, setDoc] = useState<FinanceDocument>({ inputs: EMPTY, include_procurement: true });
  const [result, setResult] = useState<FinanceResult | null>(null);
  const said = useGuide(startupId)?.discovery?.budget ?? null;
  const budget = budgetWords(said) ? said : null;
  // Editing before the saved plan arrives would be overwritten by it.
  const canWrite = mayWrite && result !== null;
  const [versions, setVersions] = useState<VersionInfo[]>([]);
  const [saved, setSaved] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Only the newest load may write, so a slow earlier reply cannot overwrite what was typed since.
  const newest = useRef(0);
  const load = useCallback(async () => {
    const mine = ++newest.current;
    try {
      const view = await api.getFinance(startupId);
      if (mine !== newest.current) return;
      setDoc({ ...view.document, inputs: { ...EMPTY, ...view.document.inputs } });
      setResult(view.result);
      setVersions(view.versions);
      setSaved(view.saved?.version ?? null);
    } catch (e) {
      setError(describeError(e));
    }
  }, [startupId]);
  useEffect(() => void load(), [load]);

  const set = (patch: Partial<FinanceInputs>) => {
    setDoc((d) => ({ ...d, inputs: { ...d.inputs, ...patch } }));
    setEdits((n) => n + 1);
  };
  // The figures follow what is typed: a short pause after the last edit, then the same calculation
  // a save runs. Nothing is saved until Save.
  const [edits, setEdits] = useState(0);
  const latest = useRef(doc);
  latest.current = doc;
  useEffect(() => {
    if (edits === 0) return;
    const timer = window.setTimeout(() => {
      api.calculateFinance(startupId, latest.current).then((r) => setResult(r.result), (e) => setError(describeError(e)));
    }, 700);
    return () => window.clearTimeout(timer);
  }, [edits, startupId]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  }
  const save = () =>
    run(async () => {
      const view = await api.saveFinance(startupId, doc, saved ?? 0);
      setResult(view.result);
      setVersions(view.versions);
      setSaved(view.saved?.version ?? null);
    });
  const restore = (version: number) =>
    run(async () => {
      const view = await api.restoreFinance(startupId, version);
      setDoc({ ...view.document, inputs: { ...EMPTY, ...view.document.inputs } });
      setResult(view.result);
      setVersions(view.versions);
      setSaved(view.saved?.version ?? null);
    });

  const i = doc.inputs;
  return (
    <section aria-labelledby="finance-heading" className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-2xl">
          <h2 id="finance-heading" className="text-forge-4 font-semibold tracking-tight text-forge-text lg:sr-only">{t("Finance")}</h2>
          <p className="text-forge-1 text-forge-text-tertiary">
            {t("Enter your figures and the results follow. They are planning figures, not a forecast.")}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {saved && <span className="text-forge-1 text-forge-text-tertiary">{t("Saved version")} {saved}</span>}
          <Button variant="secondary" type="button" disabled={!result} onClick={() => result && exportFigures(result)}>{t("Export figures (CSV)")}</Button>
          {canWrite && <Button type="button" onClick={save} disabled={busy}>{t("Save this version")}</Button>}
        </div>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {(result?.procurement_included?.counted_twice ?? []).map((d) => (
        <Notice key={d.cost + d.item} tone="warn">
          {t("“{cost}” in your costs looks the same as “{item}” in Procurement, so it may be counted twice.", d)}
          {canWrite && <button type="button" className="ml-2 min-h-[44px] font-medium text-forge-text underline underline-offset-4" onClick={() => set({ one_time_costs: i.one_time_costs.filter((l) => l.name !== d.cost), monthly_fixed_costs: i.monthly_fixed_costs.filter((l) => l.name !== d.cost) })}>{t("Keep only the Procurement one")}</button>}
        </Notice>
      ))}
      {result && <KeyFigures result={result} />}
      <div className="grid min-w-0 items-start gap-5 lg:grid-cols-[minmax(0,24rem)_minmax(0,1fr)]">
        <div className="space-y-4">
          <Panel title={t("Pricing and volume")}>
            <div className="space-y-3">
              <div className="grid grid-cols-2 items-end gap-3">
                <Field label={t("How you earn")}>
                  <select className={`${inputClass} min-h-[42px]`} disabled={!canWrite} value={i.revenue_model ?? "sale"} onChange={(e) => set({ revenue_model: e.target.value as FinanceInputs["revenue_model"] })}>
                    <option value="sale">{t("Selling items")}</option>
                    <option value="subscription">{t("Monthly subscription")}</option>
                    <option value="service">{t("Paid jobs")}</option>
                  </select>
                </Field>
                <Field label={t("What do you count?")}>
                  <input className={inputClass} disabled={!canWrite} maxLength={40} placeholder={t(i.revenue_model === "subscription" ? "customers" : i.revenue_model === "service" ? "jobs" : "sales")} value={i.sold_as ?? ""} onChange={(e) => set({ sold_as: e.target.value })} />
                </Field>
              </div>
              <NumberInput label={t(i.revenue_model === "subscription" ? "Price per customer per month (₹)" : "Price per sale (₹)")} value={i.price_per_unit} onChange={(v) => set({ price_per_unit: v })} disabled={!canWrite} />
              <NumberInput label={t(i.revenue_model === "subscription" ? "Cost of serving one customer a month (₹)" : "Cost to make one sale (₹)")} value={i.variable_cost_per_unit} onChange={(v) => set({ variable_cost_per_unit: v ?? 0 })} disabled={!canWrite} />
              <NumberInput label={t("Payment and other fees (% of price)")} hint={t("Card, app or commission charges taken from every sale. Use 0 if there are none.")} value={Math.round(i.other_variable_share * 10000) / 100} onChange={(v) => set({ other_variable_share: Math.min(v ?? 0, 90) / 100 })} disabled={!canWrite} />
              <NumberInput label={t(i.revenue_model === "subscription" ? "Paying customers once running" : "Sales per month once running")} value={i.units_per_month} onChange={(v) => set({ units_per_month: v })} disabled={!canWrite} />
            </div>
          </Panel>
          <Panel title={t("Funding and reserves")}>
            <div className="space-y-3">
              <NumberInput label={t("Money you have (₹)")} value={i.opening_cash > 0 || i.opening_cash_confirmed ? i.opening_cash : null} onChange={(v) => set({ opening_cash: v ?? 0, opening_cash_confirmed: v !== null })} disabled={!canWrite} />
              {budget && (
                <p className="text-forge-1 text-forge-text-secondary">
                  {t("Startup budget you gave")}: {t(budgetWords(budget))}. {t("This is a limit, not money you have confirmed.")}
                  {budget.kind === "amount" && budget.currency === "INR" && canWrite && i.opening_cash === 0 && !i.opening_cash_confirmed && <button type="button" className="ml-1 min-h-[44px] text-forge-accent underline underline-offset-4" onClick={() => set({ opening_cash: budget.minimum ?? 0 })}>{t("I have this money")}</button>}
                </p>
              )}
              <div className="grid grid-cols-2 items-end gap-3">
                <NumberInput label={t("Months of working capital")} value={i.working_capital_months} onChange={(v) => set({ working_capital_months: v ?? 0 })} disabled={!canWrite} />
                <NumberInput label={t("Months of emergency reserve")} value={i.emergency_reserve_months} onChange={(v) => set({ emergency_reserve_months: v ?? 0 })} disabled={!canWrite} />
              </div>
            </div>
          </Panel>
          <Panel><LineEditor title={t("One-time costs")} lines={i.one_time_costs} onChange={(l) => set({ one_time_costs: l })} disabled={!canWrite} /></Panel>
          <Panel><LineEditor title={t("Fixed monthly costs")} lines={i.monthly_fixed_costs} onChange={(l) => set({ monthly_fixed_costs: l })} disabled={!canWrite} /></Panel>
          <label className="flex min-h-[44px] items-center gap-2 text-forge-2 text-forge-text">
            <input type="checkbox" checked={doc.include_procurement} onChange={(e) => { setDoc({ ...doc, include_procurement: e.target.checked }); setEdits((n) => n + 1); }} disabled={!canWrite} />
            {t("Add my chosen procurement options")}
          </label>
          {versions.length > 1 && canWrite && (
            <details>
              <summary className="min-h-[44px] cursor-pointer py-2 text-forge-2 text-forge-text">{t("Earlier versions")}</summary>
              <ul className="space-y-1 text-forge-1 text-forge-text-secondary">
                {versions.slice(1).map((v) => (
                  <li key={v.version} className="flex items-center justify-between gap-2">
                    <span>v{v.version} · {shortDate(v.created_at)} · {v.summary.slice(0, 70)}</span>
                    <Button variant="ghost" type="button" onClick={() => restore(v.version)} disabled={busy}>{t("Restore")}</Button>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
        <div className="min-w-0">{result ? <Results result={result} /> : <Loading />}</div>
      </div>
    </section>
  );
}
