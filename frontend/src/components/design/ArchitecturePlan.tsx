import { useState } from "react";
import { useLanguage } from "../../context/LanguageContext";
import { EmptyState, Segmented } from "../../primitives/Workspace";
import type { Entity, Requirement, Service, ServiceKind, SoftwareDoc, StackChoice } from "../../types/software";
import { inputClass, quietButton } from "../planning/ui";

const KINDS: ServiceKind[] = ["app", "api", "database", "queue", "external"];
const COLUMN: Record<ServiceKind, number> = { app: 0, api: 1, queue: 2, database: 2, external: 3 };
const nextId = (stem: string, items: { id: string }[]) => `${stem}-${Math.max(0, ...items.map((i) => Number(i.id.split("-")[1]) || 0)) + 1}`;
const swap = <T,>(items: T[], i: number, patch: Partial<T>) => items.map((x, j) => (j === i ? { ...x, ...patch } : x));
const toggle = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

/** The service boxes in columns by kind, with an arrow for each "uses". */
function Diagram({ services }: { services: Service[] }) {
  const { t } = useLanguage();
  const seen: number[] = [];
  const pos = new Map(services.map((s) => {
    const col = COLUMN[s.kind];
    seen[col] = (seen[col] ?? 0) + 1;
    return [s.id, { x: 12 + col * 190, y: 12 + (seen[col] - 1) * 64 }] as const;
  }));
  const rows = Math.max(1, ...seen.filter(Boolean));
  return (
    <svg viewBox={`0 0 760 ${24 + rows * 64}`} role="img" className="w-full max-w-3xl"
      aria-label={services.map((s) => `${s.name} (${s.kind})${s.uses.length ? ` ${t("uses")} ${s.uses.map((u) => services.find((x) => x.id === u)?.name).join(", ")}` : ""}`).join("; ")}>
      <defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8z" fill="var(--chart-axis)" /></marker></defs>
      {services.flatMap((s) => s.uses.map((u) => {
        const a = pos.get(s.id), b = pos.get(u);
        return a && b ? <line key={`${s.id}-${u}`} x1={a.x + 160} y1={a.y + 25} x2={b.x} y2={b.y + 25} stroke="var(--chart-axis)" strokeWidth="1.5" markerEnd="url(#arrow)" /> : null;
      }))}
      {services.map((s) => {
        const p = pos.get(s.id)!;
        return (
          <g key={s.id}>
            <rect x={p.x} y={p.y} width="160" height="50" rx="8" fill="var(--chart-node)" stroke="var(--chart-2)" />
            <text x={p.x + 10} y={p.y + 21} fontSize="13" fill="var(--forge-text)">{s.name.slice(0, 20)}</text>
            <text x={p.x + 10} y={p.y + 39} fontSize="11" fill="var(--chart-axis)">{s.kind}{s.tech ? ` · ${s.tech.slice(0, 16)}` : ""}</text>
          </g>
        );
      })}
    </svg>
  );
}

/** Requirements, data model, architecture and tech stack of the product, edited in the same
 * undoable draft as the screens. Hours for these parts are assumptions shown in the Build plan. */
export function ArchitecturePlan({ doc, readOnly, change }: { doc: SoftwareDoc; readOnly: boolean; change: (f: (d: SoftwareDoc) => SoftwareDoc) => void }) {
  const { t } = useLanguage();
  const [view, setView] = useState<"requirements" | "data" | "architecture" | "stack">("requirements");
  const reqs = (f: (r: Requirement[]) => Requirement[]) => change((d) => ({ ...d, requirements: f(d.requirements) }));
  const ents = (f: (r: Entity[]) => Entity[]) => change((d) => ({ ...d, entities: f(d.entities) }));
  const svcs = (f: (r: Service[]) => Service[]) => change((d) => ({ ...d, services: f(d.services) }));
  const stack = (f: (r: StackChoice[]) => StackChoice[]) => change((d) => ({ ...d, stack: f(d.stack) }));
  const add = (label: string, onClick: () => void) => !readOnly && <button type="button" className={quietButton} onClick={onClick}>{label}</button>;
  const remove = (onClick: () => void) => !readOnly && <button type="button" className={quietButton} onClick={onClick}>{t("Remove")}</button>;

  return (
    <section aria-label={t("Product plan")} className="space-y-3 rounded-forge-md metal-panel p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-forge-3 font-medium text-forge-text">{t("Product plan")}</h3>
        <Segmented label={t("Product plan")} value={view} onChange={(v) => setView(v as typeof view)}
          options={[{ id: "requirements", label: t("Requirements") }, { id: "data", label: t("Data model") }, { id: "architecture", label: t("Architecture") }, { id: "stack", label: t("Tech stack") }]} />
      </div>

      {view === "requirements" && (
        <div className="space-y-2">
          {!doc.requirements.length && <EmptyState>{t("No requirements yet. Write what the product must let people do.")}</EmptyState>}
          {doc.requirements.map((r, i) => (
            <fieldset key={r.id} className="grid gap-2 rounded-forge-md border border-forge-text/[.1] p-2 md:grid-cols-[minmax(0,1fr)_8rem]">
              <legend className="px-1 text-forge-1 text-forge-text-tertiary">{r.id}</legend>
              <input aria-label={t("Requirement")} className={inputClass} readOnly={readOnly} maxLength={120} value={r.title} onChange={(e) => reqs((l) => swap(l, i, { title: e.target.value }))} />
              <select aria-label={t("Priority")} className={inputClass} disabled={readOnly} value={r.priority} onChange={(e) => reqs((l) => swap(l, i, { priority: e.target.value as Requirement["priority"] }))}>
                {(["must", "should", "could"] as const).map((p) => <option key={p} value={p}>{t(p)}</option>)}
              </select>
              <div className="flex flex-wrap items-center gap-2 text-forge-1 text-forge-text-secondary md:col-span-2">
                {t("Delivered on")}:
                {doc.screens.map((s) => (
                  <label key={s.id} className="inline-flex min-h-[32px] items-center gap-1">
                    <input type="checkbox" disabled={readOnly} checked={r.screens.includes(s.id)} onChange={() => reqs((l) => swap(l, i, { screens: toggle(r.screens, s.id) }))} />{s.name}
                  </label>
                ))}
                {!r.screens.length && <span className="text-forge-accent">{t("No screen delivers this yet")}</span>}
                {remove(() => reqs((l) => l.filter((_, j) => j !== i)))}
              </div>
            </fieldset>
          ))}
          {add(t("Add a requirement"), () => reqs((l) => [...l, { id: nextId("req", l), title: t("New requirement"), priority: "should", screens: [] }]))}
        </div>
      )}

      {view === "data" && (
        <div className="space-y-2">
          {!doc.entities.length && <EmptyState>{t("No data yet. Add what the product stores: people, orders, bookings.")}</EmptyState>}
          <div className="grid gap-2 md:grid-cols-2">
            {doc.entities.map((e, i) => (
              <fieldset key={e.id} className="space-y-2 rounded-forge-md border border-forge-text/[.1] p-2">
                <legend className="px-1 text-forge-1 text-forge-text-tertiary">{e.id}</legend>
                <input aria-label={t("Entity name")} className={inputClass} readOnly={readOnly} maxLength={40} value={e.name} onChange={(ev) => ents((l) => swap(l, i, { name: ev.target.value }))} />
                <label className="block text-forge-1 text-forge-text-secondary">{t("Fields, one per line, as name: type")}
                  <textarea className={`${inputClass} min-h-[88px]`} readOnly={readOnly} value={e.fields.join("\n")} onChange={(ev) => ents((l) => swap(l, i, { fields: ev.target.value.split("\n").slice(0, 20) }))} />
                </label>
                <ul className="text-forge-1 text-forge-text-secondary">
                  {e.links.map((link, k) => (
                    <li key={link.to} className="flex items-center justify-between gap-2">
                      <span>{t(link.kind.replace(/_/g, " "))} → {doc.entities.find((x) => x.id === link.to)?.name ?? "?"}</span>
                      {remove(() => ents((l) => swap(l, i, { links: e.links.filter((_, j) => j !== k) })))}
                    </li>
                  ))}
                </ul>
                {!readOnly && doc.entities.length > 1 && (
                  <select aria-label={t("Link to")} className={inputClass} value="" onChange={(ev) => ev.target.value && ents((l) => swap(l, i, { links: [...e.links, { to: ev.target.value, kind: "has_many" }] }))}>
                    <option value="">{t("Link to another entity…")}</option>
                    {doc.entities.filter((x) => x.id !== e.id && !e.links.some((link) => link.to === x.id)).map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
                  </select>
                )}
                {remove(() => change((d) => ({ ...d, entities: d.entities.filter((x) => x.id !== e.id).map((x) => ({ ...x, links: x.links.filter((link) => link.to !== e.id) })) })))}
              </fieldset>
            ))}
          </div>
          {add(t("Add an entity"), () => ents((l) => [...l, { id: nextId("entity", l), name: t("New entity"), fields: ["id: number"], links: [] }]))}
        </div>
      )}

      {(view === "architecture" || view === "stack") && (
        <p className="text-forge-1 text-forge-text-tertiary">{t("A starting structure to discuss with a developer. Nobody has reviewed it for security, load or running cost.")}</p>
      )}

      {view === "architecture" && (
        <div className="space-y-3">
          {doc.services.length ? <Diagram services={doc.services} /> : <EmptyState>{t("No services yet. Add the app, an API and a database to start.")}</EmptyState>}
          <div className="grid gap-2 md:grid-cols-2">
            {doc.services.map((s, i) => (
              <fieldset key={s.id} className="space-y-2 rounded-forge-md border border-forge-text/[.1] p-2">
                <legend className="px-1 text-forge-1 text-forge-text-tertiary">{s.id}</legend>
                <input aria-label={t("Service name")} className={inputClass} readOnly={readOnly} maxLength={60} value={s.name} onChange={(e) => svcs((l) => swap(l, i, { name: e.target.value }))} />
                <div className="grid grid-cols-2 gap-2">
                  <select aria-label={t("Kind")} className={inputClass} disabled={readOnly} value={s.kind} onChange={(e) => svcs((l) => swap(l, i, { kind: e.target.value as ServiceKind }))}>
                    {KINDS.map((k) => <option key={k} value={k}>{t(k)}</option>)}
                  </select>
                  <input aria-label={t("Technology")} className={inputClass} readOnly={readOnly} maxLength={60} placeholder={t("Technology")} value={s.tech} onChange={(e) => svcs((l) => swap(l, i, { tech: e.target.value }))} />
                </div>
                <div className="flex flex-wrap gap-x-3 text-forge-1 text-forge-text-secondary">
                  {t("Uses")}:
                  {doc.services.filter((x) => x.id !== s.id).map((x) => (
                    <label key={x.id} className="inline-flex min-h-[32px] items-center gap-1"><input type="checkbox" disabled={readOnly} checked={s.uses.includes(x.id)} onChange={() => svcs((l) => swap(l, i, { uses: toggle(s.uses, x.id) }))} />{x.name}</label>
                  ))}
                </div>
                {remove(() => svcs((l) => l.filter((x) => x.id !== s.id).map((x) => ({ ...x, uses: x.uses.filter((u) => u !== s.id) }))))}
              </fieldset>
            ))}
          </div>
          {add(t("Add a service"), () => svcs((l) => [...l, { id: nextId("service", l), name: t("New service"), kind: "api", tech: "", uses: [] }]))}
        </div>
      )}

      {view === "stack" && (
        <div className="space-y-2">
          {!doc.stack.length && <EmptyState>{t("No technology choices yet. Note what you will build with, and why.")}</EmptyState>}
          {doc.stack.map((c, i) => (
            <div key={`${c.layer}-${i}`} className="grid gap-2 md:grid-cols-[9rem_12rem_minmax(0,1fr)_auto]">
              <input aria-label={t("Layer")} className={inputClass} readOnly={readOnly} value={c.layer} onChange={(e) => stack((l) => swap(l, i, { layer: e.target.value }))} />
              <input aria-label={t("Choice")} className={inputClass} readOnly={readOnly} value={c.choice} onChange={(e) => stack((l) => swap(l, i, { choice: e.target.value }))} />
              <input aria-label={t("Why")} className={inputClass} readOnly={readOnly} maxLength={200} value={c.why} onChange={(e) => stack((l) => swap(l, i, { why: e.target.value }))} />
              {remove(() => stack((l) => l.filter((_, j) => j !== i)))}
            </div>
          ))}
          {add(t("Add a choice"), () => stack((l) => [...l, { layer: t("Layer"), choice: "", why: "" }]))}
        </div>
      )}
    </section>
  );
}
