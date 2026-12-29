import { Icon } from "../../primitives/Icon";
import { useState } from "react";
import { useLanguage } from "../../context/LanguageContext";
import type { CollectionName, ExecutionDoc, Row } from "../../types/execution";
import { inputClass, inr, quietButton, shortDate } from "../planning/ui";
import { SECTIONS, STATUS_LABEL, blank, headline, removeRow, setCell, type FieldSpec } from "./executionEdit";

type Edit = (change: (doc: ExecutionDoc) => ExecutionDoc) => void;
interface Props { doc: ExecutionDoc; name: CollectionName; readOnly: boolean; edit: Edit }

function Cell({ doc, name, index, field, readOnly, edit }: Props & { index: number; field: FieldSpec }) {
  const { t } = useLanguage();
  const row = doc[name][index] as Row;
  const value = row[field.key];
  const set = (raw: string | string[]) => edit((d) => setCell(d, name, index, field.key, raw, field.kind));
  if (field.kind === "tasks") {
    const chosen = (value as string[] | null) ?? [];
    const others = doc.tasks.filter((x) => x.id !== row.id);
    return (
      <fieldset className="text-forge-1 text-forge-text-secondary sm:col-span-2 lg:col-span-3">
        <legend className="mb-1">{t(field.label)}</legend>
        {others.length === 0 ? <p className="text-forge-text-tertiary">{t("There are no other tasks yet.")}</p> : (
          <div className="grid max-h-40 gap-x-4 overflow-auto rounded-forge-sm border border-forge-text/20 px-3 sm:grid-cols-2">
            {others.map((x) => (
              <label key={String(x.id)} className="flex min-h-[40px] items-center gap-2">
                <input type="checkbox" disabled={readOnly} checked={chosen.includes(String(x.id))}
                  onChange={(e) => set(e.target.checked ? [...chosen, String(x.id)] : chosen.filter((c) => c !== x.id))} />
                {String(x.title)}
              </label>
            ))}
          </div>
        )}
      </fieldset>
    );
  }
  const options = field.kind === "milestone"
    ? [{ id: "", label: t("None") }, ...doc.milestones.map((m) => ({ id: String(m.id), label: String(m.title) }))]
    : field.options?.map((o) => ({ id: o, label: t(STATUS_LABEL[o] ?? (o || "—")) }));
  const shown = value === null || value === undefined ? "" : String(value);
  return (
    <label className={`text-forge-1 text-forge-text-secondary ${field.wide ? "sm:col-span-2 lg:col-span-3" : ""}`}>{t(field.label)}
      {options ? (
        <select className={inputClass} disabled={readOnly} value={shown} onChange={(e) => set(e.target.value)}>
          {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
      ) : (
        <input className={inputClass} readOnly={readOnly} type={field.kind ?? "text"} value={shown} onChange={(e) => set(e.target.value)} />
      )}
    </label>
  );
}

/** Every field of one record, opened from its card or row. */
export function RecordForm({ index, onClose, ...props }: Props & { index: number; onClose: () => void }) {
  const { t } = useLanguage();
  const { doc, name, readOnly, edit } = props;
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {SECTIONS[name].fields.map((f) => <Cell key={f.key} {...props} index={index} field={f} />)}
      </div>
      <div className="flex flex-wrap justify-between gap-2">
        <button type="button" className={quietButton} onClick={onClose}>{t("Close")}</button>
        {!readOnly && doc[name][index] && (
          <button type="button" className="min-h-[44px] px-3 text-forge-1 text-forge-risk underline" onClick={() => { edit((d) => removeRow(d, name, index)); onClose(); }}>{t("Remove")}</button>
        )}
      </div>
    </div>
  );
}

/** One kind of record as a list of short rows; a row opens in place to be edited. */
export function Records({ doc, name, readOnly, edit }: Props) {
  const { t } = useLanguage();
  const [open, setOpen] = useState<string | null>(null);
  const section = SECTIONS[name];
  const order = name === "risks" ? (r: Row) => -Number(r.likelihood) * Number(r.impact) : name === "actuals" ? (r: Row) => Number(r.month) : null;
  const rows = doc[name].map((row, index) => ({ row, index }));
  // An open row keeps its place, so it does not jump away while its rating is being changed.
  if (order && !open) rows.sort((a, b) => order(a.row) - order(b.row));
  const add = () => {
    const row = blank(name, doc);
    edit((d) => ({ ...d, [name]: [...d[name], row] }));
    setOpen(String(row.id));
  };
  return (
    <section aria-label={t(section.title)} className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-forge-3 font-semibold text-forge-text">{t(section.title)}</h3>
        {!readOnly && <button type="button" className={quietButton} onClick={add}>{t("Add")} {t(section.single)}</button>}
      </div>
      {section.hint && <p className="max-w-[80ch] text-forge-1 text-forge-text-tertiary">{t(section.hint)}</p>}
      {rows.length === 0 && <p className="text-forge-2 text-forge-text-tertiary">{t("None yet.")}</p>}
      <ul className="divide-y divide-forge-text/[.08] rounded-forge-md metal-panel empty:hidden">
        {rows.map(({ row, index }) => {
          const { title, facts } = headline(name, row);
          const date = [row.due, row.on, row.review_on, row.checked_on].find((d) => typeof d === "string" && d) as string | undefined;
          const expanded = open === row.id;
          return (
            <li key={String(row.id)}>
              <button type="button" aria-expanded={expanded} onClick={() => setOpen(expanded ? null : String(row.id))}
                className="flex min-h-[52px] w-full items-center gap-3 px-4 py-2 text-left hover:bg-forge-text/[.04]">
                {name === "risks" && <span className="w-9 shrink-0 rounded-forge-sm bg-forge-text/[.08] py-1 text-center text-forge-2 font-semibold tabular-nums text-forge-text" title={t("Likelihood × impact, as you rated them")}>{Number(row.likelihood) * Number(row.impact)}</span>}
                <span className="min-w-0 flex-1">
                  <span className="block text-forge-2 text-forge-text">{name === "actuals" ? `${t("Month")} ${title}: ${inr(Number(row.revenue))} ${t("in")}, ${inr(Number(row.expenses))} ${t("out")}` : title || t("Not filled in yet")}</span>
                  <span className="block text-forge-1 text-forge-text-tertiary">{[...facts.filter(Boolean).map((f) => t(f!)), date && shortDate(date)].filter(Boolean).join(" · ")}</span>
                </span>
                <Icon name="chevron" className={`h-4 w-4 text-forge-text-tertiary transition-transform ${expanded ? "rotate-180" : ""}`} />
              </button>
              {expanded && <div className="border-t border-forge-text/[.08] p-4"><RecordForm doc={doc} name={name} readOnly={readOnly} edit={edit} index={index} onClose={() => setOpen(null)} /></div>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
