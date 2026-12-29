import { useCallback, useEffect, useRef, useState } from "react";
import * as api from "../../services/api";
import { Button } from "../../primitives/Button";
import { Figure, Panel, Pill } from "../../primitives/Workspace";
import { useLanguage } from "../../context/LanguageContext";
import type { OptionKind, ProcurementDocument, ProcurementItem, ProcurementOption, ProcurementResult } from "../../types/planning";
import { Field, Notice, describeError, downloadText, inputClass, inr, toCsv } from "./ui";

const newOption = (): ProcurementOption => ({ kind: "new", unit_price: 0, deposit: 0, delivery: 0, supplier: "", source: "estimate" });
/** Rows shown before "Show all": long lists open on what still needs a price. */
const FIRST_ROWS = 8;
const newItem = (): ProcurementItem => ({ name: "", quantity: 1, essential: true, options: [newOption()], chosen: null });

type Costed = ProcurementResult["items"][number];

/** The option whose price an item's own line shows: the one the totals use, else the first. */
function shownOption(item: ProcurementItem, costed?: Costed): number {
  const kind = item.chosen ?? costed?.chosen?.kind;
  const same = item.options.map((o, k) => ({ o, k })).filter(({ o }) => o.kind === kind);
  const priced = same.filter(({ o }) => o.unit_price > 0).sort((a, b) => a.o.unit_price * item.quantity + a.o.delivery - b.o.unit_price * item.quantity - b.o.delivery);
  return (priced[0] ?? same[0])?.k ?? 0;
}

export function ProcurementPanel({ startupId, canWrite: mayWrite }: { startupId: string; canWrite: boolean }) {
  const { t } = useLanguage();
  const [doc, setDoc] = useState<ProcurementDocument>({ items: [], horizon_months: 12 });
  const [result, setResult] = useState<ProcurementResult | null>(null);
  // Editing before the saved plan arrives would be overwritten by it.
  const canWrite = mayWrite && result !== null;
  const [saved, setSaved] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  // Saved items fold to one line, where the price can be typed; a newly added item opens.
  const [closed, setClosed] = useState<Set<number>>(new Set());
  // Fixed when the list loads, so a row does not jump away while its price is typed.
  const [first, setFirst] = useState<Set<number> | null>(null);
  const fold = (i: number, shut: boolean) =>
    setClosed((prev) => (prev.has(i) === shut ? prev : new Set(shut ? [...prev, i] : [...prev].filter((x) => x !== i))));

  // Only the newest load may write, so a slow earlier reply cannot overwrite what was typed since.
  const newest = useRef(0);
  const load = useCallback(async () => {
    const mine = ++newest.current;
    try {
      const view = await api.getProcurement(startupId);
      if (mine !== newest.current) return;
      loaded.current = view.document;
      setDoc(view.document);
      setClosed(new Set(view.document.items.keys()));
      setResult(view.result);
      const unpriced = view.document.items.map((it) => !it.options.some((o) => o.unit_price > 0));
      const order = [...unpriced.keys()].sort((a, b) => Number(unpriced[b]) - Number(unpriced[a]) || a - b);
      setFirst(order.length > FIRST_ROWS ? new Set(order.slice(0, FIRST_ROWS)) : null);
      setSaved(view.saved?.version ?? null);
    } catch (e) {
      setError(describeError(e));
    }
  }, [startupId]);
  useEffect(() => void load(), [load]);

  // The totals follow what is typed, after a short pause. A half-typed row keeps the last totals.
  const loaded = useRef(doc);
  useEffect(() => {
    if (loaded.current === doc) return;
    const timer = window.setTimeout(() => {
      api.calculateProcurement(startupId, doc).then((r) => setResult(r.result), () => undefined);
    }, 700);
    return () => window.clearTimeout(timer);
  }, [doc, startupId]);
  const dirty = loaded.current !== doc;

  const setItem = (i: number, patch: Partial<ProcurementItem>) =>
    setDoc((d) => ({ ...d, items: d.items.map((it, j) => (j === i ? { ...it, ...patch } : it)) }));
  const setOption = (i: number, k: number, patch: Partial<ProcurementOption>) =>
    setItem(i, { options: doc.items[i].options.map((o, j) => (j === k ? { ...o, ...patch } : o)) });

  /** The price on the item's own line belongs to its chosen option, or starts a first one. */
  const setPrice = (i: number, unit_price: number) => {
    const { options } = doc.items[i];
    if (!options.length) return setItem(i, { options: [{ ...newOption(), unit_price }] });
    setOption(i, shownOption(doc.items[i], result?.items[i]), { unit_price });
  };

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const view = await api.saveProcurement(startupId, doc, saved ?? 0);
      loaded.current = view.document;
      setDoc(view.document);
      setResult(view.result);
      setSaved(view.saved?.version ?? null);
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  }

  function exportCsv() {
    downloadText("procurement.csv", toCsv([
      ["Item", "Quantity", "Essential", "Option", "Supplier", "Price source", "Unit price (INR)", "Delivery or deposit (INR)", "Up front (INR)", "Per month (INR)"],
      ...doc.items.map((it, i) => {
        const costed = result?.items[i];
        const o = costed?.chosen ? it.options[shownOption(it, costed)] : undefined;
        return [it.name, it.quantity, it.essential ? "yes" : "no", o?.kind ?? "needs a price", o?.supplier, o?.source, o?.unit_price, o && (o.kind === "rent" ? o.deposit + o.delivery : o.delivery), costed?.chosen?.upfront, costed?.chosen?.monthly];
      }),
    ]), "text/csv");
  }

  /** The server adds one purchase task per saved item the launch plan does not already have. */
  async function addPurchaseTasks() {
    setError(null);
    setNotice(null);
    if (!window.confirm(t("Add a purchase task for each item the launch plan does not have yet?"))) return;
    try {
      const { added } = await api.addPurchaseTasks(startupId);
      setNotice(added.length ? `${added.length} ${t("purchase task(s) added to the launch plan.")}` : t("Every item already has a purchase task."));
    } catch (e) {
      setError(describeError(e));
    }
  }

  const chosen = result?.items.filter((r) => r.chosen) ?? [];
  return (
    <section aria-labelledby="procurement-heading" className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0 flex-1 basis-72">
          <h2 id="procurement-heading" className="text-forge-4 font-semibold tracking-tight text-forge-text lg:sr-only">{t("Procurement")}</h2>
          <p className="text-forge-1 text-forge-text-tertiary">
            {t("List what you need and the prices you were quoted or expect. The totals feed Finance.")}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span role="status" className="text-forge-1 text-forge-text-tertiary">{dirty ? t("Unsaved changes") : saved ? `${t("Saved version")} ${saved}` : ""}</span>
          <Button variant="secondary" type="button" disabled={!doc.items.length || dirty} onClick={exportCsv}>{t("Export list (CSV)")}</Button>
          {canWrite && <Button variant="secondary" type="button" disabled={!doc.items.length || dirty} onClick={() => void addPurchaseTasks()}>{t("Add purchase tasks to the launch plan")}</Button>}
          {canWrite && <Button type="button" onClick={save} disabled={busy || !dirty}>{t("Save this version")}</Button>}
        </div>
      </div>
      {notice && <p role="status" className="text-forge-2 text-forge-text-secondary">{notice}</p>}
      {error && <Notice tone="error">{error}</Notice>}
      {result && (
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-live="polite">
          <Figure value={inr(result.totals.one_time)} label={t("Up front")} />
          <Figure value={inr(result.totals.monthly)} label={t("Equipment rent per month")} />
          <Figure value={inr(result.totals.essential_one_time)} label={t("Essential items")} />
          <Figure value={inr(result.totals.optional_one_time)} label={t("Optional items")} />
        </dl>
      )}
      {result && result.totals.delivery + result.totals.deposit > 0 && (
        <p className="text-forge-1 text-forge-text-secondary">
          {t("Up front")}: {inr(result.totals.goods)} {t("for the items")}
          {result.totals.delivery > 0 && ` + ${inr(result.totals.delivery)} ${t("delivery and installation")}`}
          {result.totals.deposit > 0 && ` + ${inr(result.totals.deposit)} ${t("rental deposits")}`} = {inr(result.totals.one_time)}. {t("Rent for your premises belongs in Finance.")}
        </p>
      )}
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
      <div className="space-y-2">
        {result && doc.items.length === 0 && (
          <p className="rounded-forge-md border border-dashed border-forge-text/[.16] px-4 py-8 text-center text-forge-2 text-forge-text-secondary">
            {t("Nothing to buy yet. Add an item, or approve equipment in the Design studio and it appears here.")}
          </p>
        )}
        {doc.items.map((item, i) => (
          <div key={i} className={first && !first.has(i) ? "hidden" : "relative"}>
          <details open={!closed.has(i)} onToggle={(e) => fold(i, !e.currentTarget.open)} className="group space-y-3 rounded-forge-lg metal-panel px-4 py-1 open:pb-4">
            <summary className="flex min-h-[48px] cursor-pointer items-center pr-44 text-forge-2 text-forge-text sm:pr-80">
              <span className="flex min-w-0 items-center gap-3">
                <span aria-hidden="true" className="text-forge-accent transition-transform group-open:rotate-90">›</span>
                <span className="truncate font-medium">{item.name || `${t("Item")} ${i + 1}`}</span>
                {!item.essential && <Pill>{t("Optional")}</Pill>}
              </span>
            </summary>
            <div className="grid grid-cols-[1fr_5rem_auto_auto] items-end gap-2">
              <Field label={t("Item")}>
                <input className={inputClass} disabled={!canWrite} value={item.name} onChange={(e) => setItem(i, { name: e.target.value })} />
              </Field>
              <Field label={t("Quantity")}>
                <input type="number" min={1} className={inputClass} disabled={!canWrite} value={item.quantity} onChange={(e) => setItem(i, { quantity: Number(e.target.value) })} />
              </Field>
              <label className="flex items-center gap-1 pb-2 text-forge-1 text-forge-text">
                <input type="checkbox" disabled={!canWrite} checked={item.essential} onChange={(e) => setItem(i, { essential: e.target.checked })} />
                {t("Essential")}
              </label>
              <Button variant="ghost" type="button" disabled={!canWrite} onClick={() => { setFirst(null); setDoc((d) => ({ ...d, items: d.items.filter((_, j) => j !== i) })); setClosed((prev) => new Set([...prev].filter((x) => x !== i).map((x) => (x > i ? x - 1 : x)))); }}>{t("Remove item")}</Button>
            </div>
            {item.options.map((o, k) => (
              <div key={k} className="grid grid-cols-2 items-end gap-2 sm:grid-cols-[1.1fr_1fr_1fr_1.1fr_1.3fr_auto]">
                <Field label={t("Way to get it")} hideLabel={k > 0}>
                  <select className={inputClass} disabled={!canWrite} value={o.kind} onChange={(e) => setOption(i, k, { kind: e.target.value as OptionKind })}>
                    <option value="new">{t("Buy new")}</option>
                    <option value="used">{t("Buy used")}</option>
                    <option value="rent">{t("Rent")}</option>
                  </select>
                </Field>
                <Field label={o.kind === "rent" ? t("Rent per unit per month (₹)") : t("Price per unit (₹)")} hideLabel={k > 0}>
                  <input type="number" min={0} className={inputClass} disabled={!canWrite} value={o.unit_price} onChange={(e) => setOption(i, k, { unit_price: Number(e.target.value) })} />
                </Field>
                <Field label={o.kind === "rent" ? t("Deposit (₹)") : t("Delivery (₹)")} hideLabel={k > 0}>
                  <input
                    type="number"
                    min={0}
                    className={inputClass}
                    disabled={!canWrite}
                    value={o.kind === "rent" ? o.deposit : o.delivery}
                    onChange={(e) => setOption(i, k, o.kind === "rent" ? { deposit: Number(e.target.value) } : { delivery: Number(e.target.value) })}
                  />
                </Field>
                {o.kind === "rent" && (
                  <Field label={t("Delivery (₹)")}>
                    <input type="number" min={0} className={inputClass} disabled={!canWrite} value={o.delivery} onChange={(e) => setOption(i, k, { delivery: Number(e.target.value) })} />
                  </Field>
                )}
                <Field label={t("Price is")} hideLabel={k > 0}>
                  <select className={inputClass} disabled={!canWrite} value={o.source} onChange={(e) => setOption(i, k, { source: e.target.value as ProcurementOption["source"] })}>
                    <option value="estimate">{t("My estimate")}</option>
                    <option value="quote">{t("Supplier quote")}</option>
                    <option value="user_entered">{t("My figure")}</option>
                  </select>
                </Field>
                <Field label={t("Supplier")} hideLabel={k > 0}>
                  <input className={inputClass} disabled={!canWrite} maxLength={120} value={o.supplier} onChange={(e) => setOption(i, k, { supplier: e.target.value })} />
                </Field>
                <Button variant="ghost" type="button" disabled={!canWrite} onClick={() => setItem(i, { options: item.options.filter((_, j) => j !== k) })} aria-label={t("Remove this option")}>✕</Button>
              </div>
            ))}
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" type="button" disabled={!canWrite || item.options.length >= 6} onClick={() => setItem(i, { options: [...item.options, newOption()] })}>{t("Add an option")}</Button>
              {item.options.length > 1 && (
                <label className="flex items-center gap-2 text-forge-1 text-forge-text-secondary">{t("Use in the totals")}
                  <select className={`${inputClass} !w-auto`} disabled={!canWrite} value={item.chosen ?? ""} onChange={(e) => setItem(i, { chosen: (e.target.value || null) as OptionKind | null })}>
                    <option value="">{t("Lowest total cost")}</option>
                    {[...new Set(item.options.map((o) => o.kind))].map((kind) => <option key={kind} value={kind}>{t(kind === "new" ? "Buy new" : kind === "used" ? "Buy used" : "Rent")}</option>)}
                  </select>
                </label>
              )}
            </div>
          </details>
          <div className="absolute right-4 top-1.5 flex items-center gap-2 text-forge-2 tabular-nums text-forge-text">
            <span className="text-forge-text-tertiary">{item.quantity} × ₹</span>
            <input
              type="number"
              min={0}
              aria-label={`${t("Price of one")}: ${item.name || `${t("Item")} ${i + 1}`}`}
              placeholder={t("price")}
              className={`${inputClass} !w-24 !px-2 text-right sm:!w-28`}
              disabled={!canWrite}
              value={item.options[shownOption(item, result?.items[i])]?.unit_price || ""}
              onChange={(e) => setPrice(i, Math.max(0, Number(e.target.value)))}
            />
            <Subtotal costed={result?.items[i]} />
          </div>
          </div>
        ))}
        {first && doc.items.length > first.size && (
          <Button variant="ghost" type="button" onClick={() => setFirst(null)}>{t("Show all")} ({doc.items.length})</Button>
        )}
        <div className="flex flex-wrap items-end justify-between gap-3 pt-2">
          <Button variant="secondary" type="button" disabled={!canWrite} onClick={() => { setFirst(null); setDoc((d) => ({ ...d, items: [...d.items, newItem()] })); }}>{t("Add an item")}</Button>
          <Field label={t("Compare over (months)")}>
            <input type="number" min={1} max={60} className={`${inputClass} w-24`} disabled={!canWrite} value={doc.horizon_months} onChange={(e) => setDoc({ ...doc, horizon_months: Number(e.target.value) })} />
          </Field>
        </div>
      </div>
      {result && (
        <div className="space-y-4 lg:sticky lg:top-6" aria-live="polite">
          {result.needs_a_quote.length > 0 && <Notice tone="warn">{t("Needs a price")}: {result.needs_a_quote.slice(0, 4).join(", ")}{result.needs_a_quote.length > 4 ? ` +${result.needs_a_quote.length - 4}` : ""}.</Notice>}
          {chosen.length > 0 && <Panel title={t("Where the money goes")}><UpfrontBars rows={chosen} /></Panel>}
          {chosen.some((r) => r.rent_vs_buy) && (
            <Panel title={t("Rent or buy")}>
              <ul className="space-y-2 text-forge-1 text-forge-text-secondary">
                {chosen.filter((r) => r.rent_vs_buy).map((r) => (
                  <li key={r.name}><strong className="text-forge-text">{r.name}</strong>: {r.rent_vs_buy!.reading}</li>
                ))}
              </ul>
            </Panel>
          )}
          <p className="text-forge-1 text-forge-text-tertiary">{result.note}</p>
        </div>
      )}
      </div>
    </section>
  );
}

/** What an item adds to the plan, from the server's own costing: delivery and deposit included. */
function Subtotal({ costed }: { costed?: Costed }) {
  const { t } = useLanguage();
  const c = costed?.chosen;
  return (
    <span className={`hidden w-28 text-right sm:inline ${c ? "" : "text-forge-notsure"}`}>
      {!c ? t("Needs a price") : c.monthly ? `${inr(c.monthly)} / ${t("month")}` : inr(c.upfront)}
    </span>
  );
}

/** Each chosen item's up-front cost as a share of the largest, so the heavy items stand out. */
function UpfrontBars({ rows }: { rows: ProcurementResult["items"] }) {
  const { t } = useLanguage();
  const [all, setAll] = useState(false);
  const top = Math.max(1, ...rows.map((r) => r.chosen!.upfront));
  const ranked = [...rows].sort((a, b) => b.chosen!.upfront - a.chosen!.upfront);
  return (
    <>
    <ul className="space-y-1.5" aria-label={t("Up-front cost by item")}>
      {(all ? ranked : ranked.slice(0, 5)).map((r) => (
        <li key={r.name} className="grid grid-cols-[minmax(0,8rem)_1fr_auto] items-center gap-2 text-forge-1">
          <span className="truncate text-forge-text-secondary" title={`${t(r.chosen!.kind)} · ${t(r.chosen_by === "the person" ? "your choice" : "lowest total cost")}`}>{r.name} <span className="text-forge-text-tertiary">· {t(r.chosen!.kind)}</span></span>
          <span className="h-2 rounded-full bg-forge-text/[.08]">
            <span className="block h-2 rounded-full bg-[var(--chart-1)]" style={{ width: `${(r.chosen!.upfront / top) * 100}%` }} />
          </span>
          <span className="text-forge-text">{inr(r.chosen!.upfront)}</span>
        </li>
      ))}
    </ul>
    {ranked.length > 5 && <Button variant="ghost" type="button" aria-expanded={all} onClick={() => setAll(!all)}>{all ? t("Show fewer") : `${t("Show all")} (${ranked.length})`}</Button>}
    </>
  );
}
