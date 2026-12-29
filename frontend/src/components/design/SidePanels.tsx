import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../../services/api";
import type { Bill, Brief, Catalogue, CatalogueAsset, Issue, ProcurementProposal, Scene, VersionInfo } from "../../types/design";
import type { DesignNeed } from "../../types/product";
import { useLanguage } from "../../context/LanguageContext";
import { Field, describeError, inr, inputClass, quietButton } from "../planning/ui";
import { Examples } from "./StudioStart";

const row = "min-h-[44px] w-full rounded-forge-sm px-2 text-left text-forge-2";

export function Hierarchy({ scene, selectedId, problems, onSelect }: {
  scene: Scene; selectedId: string | null; problems: Set<string>; onSelect: (id: string) => void;
}) {
  const { t } = useLanguage();
  if (!scene.objects.length) return <p className="text-forge-2 text-forge-text-tertiary">{t("The room is empty. Add objects from the library.")}</p>;
  return (
    <ul aria-label={t("Objects")} className="max-h-64 space-y-1 overflow-auto">
      {scene.objects.map((o) => (
        <li key={o.id}>
          <button
            type="button" aria-pressed={o.id === selectedId} onClick={() => onSelect(o.id)}
            className={`${row} ${o.id === selectedId ? "bg-forge-accent/15 text-forge-text" : "text-forge-text-secondary"}`}
          >
            {o.label || o.asset}{problems.has(o.id) && <span className="ml-2 text-forge-risk" aria-label={t("has a problem")}>⚠</span>}
          </button>
        </li>
      ))}
    </ul>
  );
}

export function AssetLibrary({ catalogue, readOnly, onAdd }: {
  catalogue: Catalogue | null; readOnly: boolean; onAdd: (a: CatalogueAsset) => void;
}) {
  const { t } = useLanguage();
  const [query, setQuery] = useState("");
  if (!catalogue) return <p className="text-forge-2 text-forge-text-tertiary">{t("Library unavailable.")}</p>;
  const q = query.trim().toLowerCase();
  const shown = catalogue.assets.filter((a) => !q || `${a.label} ${a.kind}`.toLowerCase().includes(q));
  const kinds = [...new Set(shown.map((a) => a.kind))];
  return (
    <div className="space-y-3">
      <input
        type="search"
        aria-label={t("Search objects")}
        placeholder={t("Search objects")}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        className="min-h-[44px] w-full rounded-forge-md border border-forge-text/[.12] bg-transparent px-3 text-forge-2 text-forge-text"
      />
      {q && !shown.length && <p className="text-forge-2 text-forge-text-tertiary">{t("Nothing matches.")}</p>}
      {kinds.map((k) => (
        <div key={k}>
          <h4 className="mb-1 text-forge-1 font-semibold text-forge-accent first-letter:uppercase">{t(k)}</h4>
          <ul className="space-y-1">
            {shown.filter((a) => a.kind === k).map((a) => (
              <li key={a.id}>
                <button type="button" disabled={readOnly} onClick={() => onAdd(a)} className={`${row} flex items-center gap-3 text-forge-text-secondary hover:bg-forge-text/[.07] hover:text-forge-text disabled:opacity-50`}>
                  <span aria-hidden="true" className="h-7 w-7 shrink-0 rounded-forge-sm border border-forge-text/20" style={{ background: a.color }} />
                  <span className="min-w-0 leading-tight"><span className="sr-only">{t("Add")} </span>{a.label}<span className="block text-forge-1 text-forge-text-tertiary">{a.w} × {a.d} × {a.h} m</span></span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="text-forge-1 text-forge-text-tertiary">{catalogue.note}</p>
    </div>
  );
}

export function IssueList({ issues, none = "No layout conflicts detected." }: { issues: Issue[]; none?: string }) {
  const { t } = useLanguage();
  if (!issues.length) return <p className="text-forge-2 text-forge-text-secondary" role="status">{t(none)}</p>;
  return (
    <ul role="status" className="space-y-1 text-forge-2">
      {issues.map((i, n) => (
        <li key={n} className={i.severity === "error" ? "text-forge-risk" : "text-forge-notsure"}>
          {i.severity === "error" ? "⚠ " : "ⓘ "}{i.message}
        </li>
      ))}
    </ul>
  );
}

export const NEED_STATE = { modelled: "In the design", on_list: "On the purchase list", missing: "Not in the plan yet", to_test: "To be tested" };

/** What a drawing alone does not give: parts, protections and tests it still needs. */
export function NeedList({ needs }: { needs: DesignNeed[] }) {
  const { t } = useLanguage();
  return (
    <ul className="space-y-3 text-forge-2">
      {needs.map((n) => (
        <li key={n.name}>
          <div className="flex items-baseline justify-between gap-3">
            <span className="font-medium">{t(n.name)}</span>
            <span className={`shrink-0 text-forge-1 ${n.state === "missing" ? "text-forge-notsure" : "text-forge-text-secondary"}`}>{t(NEED_STATE[n.state])}</span>
          </div>
          {n.why && <p className="text-forge-1 text-forge-text-tertiary">{t(n.why)}</p>}
        </li>
      ))}
    </ul>
  );
}

export function BillPanel({ bill }: { bill: Bill | null }) {
  const { t } = useLanguage();
  if (!bill) return <p className="text-forge-2 text-forge-text-tertiary">{t("Save a design to see its bill of materials.")}</p>;
  return (
    <div className="space-y-2 text-forge-2">
      <table className="w-full text-left">
        <thead className="text-forge-1 text-forge-text-tertiary"><tr><th>{t("Item")}</th><th>{t("Qty")}</th><th className="pl-2 text-right">{t("Each")}</th><th className="pl-2 text-right">{t("Total")}</th></tr></thead>
        <tbody>
          {bill.lines.map((l, i) => (
            <tr key={i} className="border-t border-forge-text/[.08]">
              <td>{l.label}{l.source && <span className="ml-1 text-forge-1 text-forge-text-tertiary">({l.source.replace("_", " ")})</span>}</td>
              <td>{l.quantity}</td>
              <td className="pl-2 text-right">{l.unit_cost === null ? "—" : inr(l.unit_cost)}</td>
              <td className="pl-2 text-right">{l.total === null ? "—" : inr(l.total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-forge-text">{t("Priced so far")}: <strong>{inr(bill.priced_total)}</strong>{bill.money_available !== null && <> {t("of")} {inr(bill.money_available)} {t("available")}</>}</p>
      {bill.over_budget && <p role="alert" className="text-forge-risk">{t("The priced items already exceed the money in your finance plan.")}</p>}
      {bill.unpriced.length > 0 && <p className="text-forge-notsure">{t("No price yet")}: {bill.unpriced.join(", ")}.</p>}
      {bill.unlinked.length > 0 && <p className="text-forge-text-secondary">{t("Not linked to a procurement item")}: {bill.unlinked.map((u) => `${u.label} ×${u.quantity}`).join(", ")}.</p>}
      {bill.quantity_mismatches.map((m) => <p key={m.item} className="text-forge-notsure">{m.item}: {m.in_scene} {t("in the design")}, {m.in_procurement} {t("in procurement")}.</p>)}
      <p className="text-forge-1 text-forge-text-tertiary">{bill.note}</p>
    </div>
  );
}

export function Versions({ versions, current, disabled, onRestore }: {
  versions: VersionInfo[]; current: number | undefined; disabled: boolean; onRestore: (v: number) => void;
}) {
  const { t } = useLanguage();
  if (!versions.length) return <p className="text-forge-2 text-forge-text-tertiary">{t("No saved versions yet.")}</p>;
  return (
    <ul className="max-h-48 space-y-1 overflow-auto text-forge-2">
      {versions.map((v) => (
        <li key={v.version} className="flex items-center justify-between gap-2">
          <span>v{v.version} · {v.summary} <span className="text-forge-1 text-forge-text-tertiary">{new Date(v.created_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</span></span>
          {v.version === current ? <span className="text-forge-1 text-forge-text-tertiary">{t("current")}</span>
            : <button type="button" disabled={disabled} className="min-h-[44px] px-2 underline disabled:opacity-50" onClick={() => onRestore(v.version)}>{t("Restore")}</button>}
        </li>
      ))}
    </ul>
  );
}

const GUEST_VENUES = ["cafe", "bakery", "restaurant"];
const AREAS = [["lounge", "Lounge corner"], ["window_bar", "Window bar"], ["shared_table", "Shared table"], ["greenery", "Plants"]] as const;
const VENUES = ["office", "retail", "workshop", "clinic", "classroom", "restaurant", "cafe", "bakery", "generic"];

export function AiPanel({ hasScene, busy, readOnly, onText, onBrief }: {
  hasScene: boolean; busy: boolean; readOnly: boolean;
  onText: (text: string) => void; onBrief: (brief: Brief) => void;
}) {
  const { t } = useLanguage();
  const [text, setText] = useState("");
  const [brief, setBrief] = useState<Brief>({ venue: "office", width_m: 8, depth_m: 6, seats: 8, kitchen: false, min_aisle_m: 0.8 });
  const [areas, setAreas] = useState<string[]>([]);
  return (
    <div className="space-y-4">
      <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) onText(text.trim()); }} className="space-y-3">
        {!hasScene && <Examples items={["A 1,100 square foot café for 30 with a lounge corner, window bar and plants", "A two-room clinic with a waiting area", "A clothing shop with display racks and a cash desk"]} onPick={setText} />}
        <Field label={hasScene ? t("Ask for a change") : t("Describe the space")} hint={hasScene ? t("For example: move the counter near the entrance.") : t("For example: a 900 square foot workspace with 12 desks and a meeting table.")}>
          <textarea className={inputClass} rows={3} maxLength={hasScene ? 500 : 1000} disabled={readOnly || busy} value={text} onChange={(e) => setText(e.target.value)} />
        </Field>
        <button type="submit" disabled={readOnly || busy || !text.trim()} className="min-h-[44px] rounded-forge-md metal-gold px-4 text-forge-2 disabled:opacity-50">
          {busy ? t("Working…") : hasScene ? t("Suggest a change") : t("Suggest a layout")}
        </button>
        <p className="text-forge-1 text-forge-text-tertiary">{t("Suggestions are checked and shown as a preview. Nothing is saved until you approve it.")}</p>
      </form>
      <details>
        <summary className="min-h-[44px] cursor-pointer py-3 text-forge-2 text-forge-text">{t("Or fill in the basics")}</summary>
        <form onSubmit={(e) => { e.preventDefault(); onBrief({ ...brief, include: GUEST_VENUES.includes(brief.venue) ? areas : [] }); }} className="grid grid-cols-2 gap-2">
          <Field label={t("Kind of space")}>
            <select className={inputClass} disabled={readOnly || busy} value={brief.venue} onChange={(e) => setBrief({ ...brief, venue: e.target.value })}>
              {VENUES.map((v) => <option key={v} value={v}>{t(v)}</option>)}
            </select>
          </Field>
          <Field label={t("Seats")}><input type="number" min={0} max={100} className={inputClass} disabled={readOnly || busy} value={brief.seats} onChange={(e) => setBrief({ ...brief, seats: Number(e.target.value) })} /></Field>
          <Field label={t("Width (m)")}><input type="number" min={2} max={40} step={0.5} className={inputClass} disabled={readOnly || busy} value={brief.width_m ?? ""} onChange={(e) => setBrief({ ...brief, width_m: Number(e.target.value) })} /></Field>
          <Field label={t("Depth (m)")}><input type="number" min={2} max={40} step={0.5} className={inputClass} disabled={readOnly || busy} value={brief.depth_m ?? ""} onChange={(e) => setBrief({ ...brief, depth_m: Number(e.target.value) })} /></Field>
          <label className="col-span-2 flex min-h-[44px] items-center gap-2 text-forge-2"><input type="checkbox" disabled={readOnly || busy} checked={brief.kitchen} onChange={(e) => setBrief({ ...brief, kitchen: e.target.checked })} />{t("Food is prepared here")}</label>
          {GUEST_VENUES.includes(brief.venue) && (
            <fieldset className="col-span-2 grid grid-cols-2 text-forge-2">
              <legend className="text-forge-text-secondary">{t("Areas for guests")}</legend>
              {AREAS.map(([id, label]) => (
                <label key={id} className="flex min-h-[44px] items-center gap-2">
                  <input type="checkbox" disabled={readOnly || busy} checked={areas.includes(id)} onChange={(e) => setAreas(e.target.checked ? [...areas, id] : areas.filter((a) => a !== id))} />
                  {t(label)}
                </label>
              ))}
            </fieldset>
          )}
          <button type="submit" disabled={readOnly || busy} className={`${quietButton} col-span-2`}>{hasScene ? t("Propose a new layout (keeps your own objects)") : t("Propose a layout")}</button>
        </form>
      </details>
    </div>
  );
}

/** The procurement changes the saved design would make. Each is ticked by the person; nothing
 * is written until Apply, and prices already in the procurement plan are never replaced. */
export function ProcurementUpdate({ startupId, scene, version, canWrite, source = "space" }: {
  startupId: string; scene: boolean; version: number | undefined; canWrite: boolean; source?: api.DesignSource;
}) {
  const { t } = useLanguage();
  const [proposal, setProposal] = useState<ProcurementProposal | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [tasks, setTasks] = useState(true);

  useEffect(() => {
    if (!scene) return;
    let live = true;
    void api.getDesignProcurement(startupId, source).then((p) => {
      if (!live) return;
      setProposal(p);
      setPicked(new Set(p.changes.filter((c) => c.action !== "unchanged").map((c) => c.item)));
    }, () => undefined);
    return () => { live = false; };
  }, [startupId, scene, version, source]);

  if (!proposal) return null;
  const open = proposal.changes.filter((c) => c.action !== "unchanged");
  const apply = async () => {
    setBusy(true);
    try {
      const next = await api.applyDesignProcurement(startupId, proposal.procurement_version, [...picked], source, tasks);
      setProposal(next);
      setPicked(new Set());
      setMessage(t("Procurement plan updated as a new version.") + (next.tasks_added.length ? ` ${next.tasks_added.length} ${t("purchase task(s) added to the launch plan.")}` : ""));
    } catch (e) {
      setMessage(describeError(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="mt-3 space-y-2 border-t border-forge-text/[.08] pt-3 text-forge-2">
      <p className="text-forge-text">{t("Update the procurement plan from this design")}</p>
      {open.length === 0 ? (
        <p className="text-forge-text-tertiary">{t("The procurement plan already matches the design.")}</p>
      ) : (
        <ul className="space-y-1">
          {open.map((c) => (
            <li key={c.item}>
              <label className="flex min-h-[44px] items-start gap-2">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={picked.has(c.item)}
                  disabled={!canWrite}
                  onChange={(e) => {
                    const next = new Set(picked);
                    if (e.target.checked) next.add(c.item); else next.delete(c.item);
                    setPicked(next);
                  }}
                />
                <span>
                  <strong>{c.item}</strong>:{" "}
                  {c.action === "remove" ? t("no longer in the design; take it off the list") : c.action === "add" ? `${t("add")} ×${c.scene_quantity}` : c.saved_quantity === c.scene_quantity ? t("its size changed; check that its price still holds") : `${t("quantity")} ${c.saved_quantity} → ${c.scene_quantity}`}
                  {c.unit_price !== null && c.action === "add" && ` · ${inr(c.unit_price)} ${t("each")} (${(c.price_source ?? "").replace("_", " ")})`}
                  {c.missing_price && c.action === "add" && <span className="text-forge-notsure"> · {c.conflicting_prices ? t("prices differ between objects; none proposed") : t("no price yet")}</span>}
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
      {canWrite && open.length > 0 && (
        <label className="flex min-h-[44px] items-center gap-2">
          <input type="checkbox" checked={tasks} onChange={(e) => setTasks(e.target.checked)} />
          {t("Also add a purchase task to the launch plan for each change (never repeated)")}
        </label>
      )}
      {canWrite && open.length > 0 && (
        <button type="button" className={quietButton} disabled={busy || picked.size === 0} onClick={() => void apply()}>
          {t("Apply selected changes")}
        </button>
      )}
      {message && <p role="status">{message}</p>}
      {message.startsWith(t("Procurement plan updated as a new version.")) && (
        <p className="flex flex-wrap gap-3">
          <Link className="underline" to={`/ventures/${startupId}/plan?tab=finance`}>{t("See the new total in Finance")}</Link>
          <Link className="underline" to={`/ventures/${startupId}/plan?tab=procurement`}>{t("Add purchase tasks in Procurement")}</Link>
          <Link className="underline" to={`/ventures/${startupId}/plan?tab=checkup`}>{t("See the checkup")}</Link>
        </p>
      )}
      <p className="text-forge-1 text-forge-text-tertiary">{proposal.note}</p>
    </div>
  );
}
