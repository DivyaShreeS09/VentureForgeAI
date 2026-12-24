import type { Screen, SoftwareDoc, UiComponent } from "../../types/software";

export type Device = "mobile" | "tablet" | "desktop";
export const DEVICE_WIDTH: Record<Device, number> = { mobile: 375, tablet: 768, desktop: 1100 };

const button = (c: UiComponent) =>
  c.style === "primary" ? "bg-neutral-900 text-white" : c.style === "secondary" ? "border border-slate-400 text-slate-800" : "text-slate-800 underline";

/** One component drawn as a wireframe. In the prototype, links work; while editing, they only select. */
function Piece({ c, doc, go, editing }: { c: UiComponent; doc: SoftwareDoc; go: (id: string) => void; editing: boolean }) {
  const link = c.target && !editing ? () => go(c.target!) : undefined;
  const items = c.items.length ? c.items : [];
  const nav = (labels: string[], targets?: string[]) =>
    labels.map((l, i) => (
      <button key={i} type="button" tabIndex={editing ? -1 : 0} className="min-h-[36px] px-2 text-sm text-slate-800 underline-offset-2 hover:underline" onClick={targets?.[i] && !editing ? () => go(targets[i]) : undefined}>{l}</button>
    ));
  const menuTargets = doc.navigation.items.map((i) => i.screen);
  switch (c.type) {
    case "heading": return <h2 className="text-xl font-semibold text-slate-900">{c.text}</h2>;
    case "text": return <p className="text-sm text-slate-700">{c.text}</p>;
    case "button":
      return <button type="button" tabIndex={editing ? -1 : 0} onClick={link} className={`min-h-[40px] rounded px-4 text-sm ${button(c)}`}>{c.text || "Button"}</button>;
    case "input":
      return (
        <label className="block text-sm text-slate-700">
          {c.text}{c.required && <span aria-hidden> *</span>}
          <input readOnly={editing} tabIndex={editing ? -1 : 0} placeholder={c.placeholder} className="mt-1 block min-h-[40px] w-full rounded border border-slate-300 px-2" />
        </label>
      );
    case "image": return <div role="img" aria-label={c.text} className="grid h-32 w-full place-items-center rounded bg-slate-200 text-xs text-slate-500">{c.text || "Image"}</div>;
    case "list":
      return (
        <div><p className="text-sm font-medium text-slate-900">{c.text}</p>
          <ul className="mt-1 divide-y divide-slate-200 rounded border border-slate-200">
            {items.map((it, i) => <li key={i}><button type="button" tabIndex={editing ? -1 : 0} onClick={link} className="min-h-[40px] w-full px-3 text-left text-sm text-slate-800">{it}</button></li>)}
          </ul></div>
      );
    case "card":
      return <button type="button" tabIndex={editing ? -1 : 0} onClick={link} className="block w-full rounded border border-slate-300 bg-white p-3 text-left text-sm text-slate-800 shadow-sm">{c.text}</button>;
    case "table":
      return (
        <table className="w-full border-collapse text-sm text-slate-800"><thead><tr>{items.map((h, i) => <th key={i} className="border-b border-slate-300 px-2 py-1 text-left">{h}</th>)}</tr></thead>
          <tbody>{[1, 2].map((r) => <tr key={r}>{items.map((_, i) => <td key={i} className="border-b border-slate-100 px-2 py-1 text-slate-400">—</td>)}</tr>)}</tbody></table>
      );
    case "form": return <div className="rounded border border-dashed border-slate-400 p-2 text-xs text-slate-500">{c.text || "Form"} — inputs that follow belong to it</div>;
    case "tabs": return <div role="tablist" className="flex gap-1 border-b border-slate-300">{items.map((t, i) => <span key={i} role="tab" aria-selected={i === 0} className={`px-3 py-2 text-sm ${i === 0 ? "border-b-2 border-slate-800 font-medium" : "text-slate-500"}`}>{t}</span>)}</div>;
    case "navbar": return <nav aria-label={c.text} className="flex flex-wrap items-center gap-2 rounded bg-slate-100 px-3"><strong className="mr-2 text-sm text-slate-900">{c.text}</strong>{nav(items, menuTargets)}</nav>;
    case "sidebar": return <aside className="flex flex-col rounded bg-slate-100 p-2">{nav(items, menuTargets)}</aside>;
    case "dialog":
      return (
        <div role="dialog" aria-label={c.text} className="mx-auto max-w-sm rounded-lg border border-slate-300 bg-white p-4 shadow-lg">
          <p className="mb-3 text-sm text-slate-900">{c.text}</p>
          <div className="flex justify-end gap-2">{items.map((it, i) => <button key={i} type="button" tabIndex={editing ? -1 : 0} onClick={i === items.length - 1 ? link : undefined} className={`min-h-[36px] rounded px-3 text-sm ${i === items.length - 1 ? "bg-neutral-900 text-white" : "border border-slate-400 text-slate-800"}`}>{it}</button>)}</div>
        </div>
      );
  }
}

/** A screen in a device frame. Half and third widths sit side by side except on a phone. */
export function ScreenCanvas({ doc, screen, device, selectedId, onSelect, go, onDrop }: {
  doc: SoftwareDoc; screen: Screen; device: Device; selectedId: string | null;
  onSelect: ((id: string) => void) | null; go: (id: string) => void;
  /** Dropping one component on another puts it just before that one. */
  onDrop?: (id: string, before: string) => void;
}) {
  const narrow = device === "mobile";
  const basis = (c: UiComponent) => (narrow || c.width === "full" ? "100%" : c.width === "half" ? "calc(50% - 0.5rem)" : "calc(33.33% - 0.67rem)");
  const editing = onSelect !== null;
  return (
    <div style={{ width: DEVICE_WIDTH[device], maxWidth: "100%" }} className={`mx-auto border-[6px] border-neutral-800 bg-white p-4 shadow-xl ${narrow ? "min-h-[34rem] rounded-[2rem]" : "min-h-[26rem] rounded-xl"}`} data-testid="screen-frame" aria-label={`${screen.name}, ${device} layout`}>
      {doc.navigation.kind === "top" && doc.navigation.items.length > 0 && !screen.components.some((c) => c.type === "navbar") && (
        <nav aria-label="Main" className="mb-3 flex flex-wrap gap-1 rounded bg-slate-100 px-2">
          {doc.navigation.items.map((i) => <button key={i.screen} type="button" tabIndex={editing ? -1 : 0} onClick={editing ? undefined : () => go(i.screen)} className={`min-h-[36px] px-2 text-sm text-slate-800 ${i.screen === screen.id ? "font-semibold underline" : ""}`}>{i.label}</button>)}
        </nav>
      )}
      <div className="flex flex-wrap items-start gap-4">
        {screen.components.length === 0 && <p className="w-full py-8 text-center text-sm text-slate-400">Empty screen. Add components from the palette.</p>}
        {screen.components.map((c) => (
          <div
            key={c.id}
            style={{ flexBasis: basis(c) }}
            draggable={Boolean(onDrop) && editing}
            onDragStart={(e) => e.dataTransfer.setData("text/plain", c.id)}
            onDragOver={onDrop && ((e) => e.preventDefault())}
            onDrop={onDrop && ((e) => { e.preventDefault(); onDrop(e.dataTransfer.getData("text/plain"), c.id); })}
            className={`min-w-0 grow-0 rounded ${editing ? "cursor-grab hover:outline hover:outline-1 hover:outline-offset-2 hover:outline-amber-600/60" : ""} ${editing && c.id === selectedId ? "!outline !outline-2 outline-offset-2 !outline-amber-600" : ""}`}
          >
            {editing && (
              <button type="button" aria-label={`Select ${c.type}: ${c.text || c.items.join(", ")}`} aria-pressed={c.id === selectedId} onClick={() => onSelect(c.id)} className="mb-1 block text-[10px] uppercase tracking-wide text-slate-500 underline">{c.type}</button>
            )}
            <div onClick={editing ? () => onSelect(c.id) : undefined} role="presentation"><Piece c={c} doc={doc} go={go} editing={editing} /></div>
          </div>
        ))}
      </div>
      {doc.navigation.kind === "tabs" && doc.navigation.items.length > 0 && (
        <nav aria-label="Tabs" className="mt-4 flex justify-around border-t border-slate-300 pt-2">
          {doc.navigation.items.map((i) => <button key={i.screen} type="button" tabIndex={editing ? -1 : 0} onClick={editing ? undefined : () => go(i.screen)} className={`min-h-[40px] text-xs ${i.screen === screen.id ? "font-bold text-slate-900" : "text-slate-500"}`}>{i.label}</button>)}
        </nav>
      )}
    </div>
  );
}
