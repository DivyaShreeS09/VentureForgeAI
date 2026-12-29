import type { SyntheticEvent } from "react";
import type { Screen, SoftwareDoc, UiComponent } from "../../types/software";

export type Device = "mobile" | "tablet" | "desktop";
export const DEVICE_WIDTH: Record<Device, number> = { mobile: 375, tablet: 768, desktop: 1100 };

export type ShownState = "" | "empty" | "error";

const BUTTON = {
  primary: "w-full bg-teal-800 font-medium text-white hover:bg-teal-900",
  secondary: "w-full border border-slate-300 bg-white font-medium text-slate-800 hover:bg-slate-50",
  plain: "text-teal-800 underline underline-offset-2",
};

/** The keyboard and checks a field needs, from its label. */
function inputType(label: string): string {
  const says = (...words: string[]) => words.some((w) => new RegExp(`\\b${w}`, "i").test(label));
  if (says("password")) return "password";
  if (says("e-?mail")) return "email";
  if (says("phone", "mobile")) return "tel";
  if (says("date\\b", "birthday")) return "date";
  if (says("time\\b")) return "time";
  if (says("search")) return "search";
  if (says("price", "amount", "quantity", "age\\b", "seats", "cost")) return "number";
  return "text";
}

/** One component drawn as a wireframe. In the prototype, links work; while editing, they only select. */
function Piece({ c, doc, go, editing }: { c: UiComponent; doc: SoftwareDoc; go: (id: string) => void; editing: boolean }) {
  const link = c.target && !editing ? () => go(c.target!) : undefined;
  const tab = editing ? -1 : 0;
  const nav = (labels: string[], targets?: string[]) =>
    labels.map((l, i) => (
      <button key={i} type="button" tabIndex={tab} className="min-h-[36px] px-2 text-sm text-slate-800 underline-offset-2 hover:underline" onClick={targets?.[i] && !editing ? () => go(targets[i]) : undefined}>{l}</button>
    ));
  const menuTargets = doc.navigation.items.map((i) => i.screen);
  if (c.state) {
    return (
      <p className={`rounded-lg px-3 py-3 text-sm ${c.state === "error" ? "border-l-4 border-red-700 bg-red-50 text-red-900" : "border border-dashed border-slate-300 text-center text-slate-600"}`}>{c.text}</p>
    );
  }
  switch (c.type) {
    case "heading": return <h2 className="text-2xl font-semibold leading-tight tracking-tight text-slate-900">{c.text}</h2>;
    case "text": {
      // "Date: 4 March" is a fact about an item, so its name and value stand apart.
      const [name, value] = c.width === "full" ? [] : c.text.split(/:\s+/, 2);
      return value ? <p className="text-sm text-slate-900"><span className="block text-xs text-slate-500">{name}</span>{value}</p> : <p className="text-sm leading-relaxed text-slate-600">{c.text}</p>;
    }
    case "button":
      return <button type={c.style === "primary" ? "submit" : "button"} tabIndex={tab} onClick={c.style === "primary" ? undefined : link} className={`min-h-[44px] rounded-lg px-4 text-sm ${BUTTON[c.style]}`} value={c.target ?? ""}>{c.text || "Button"}</button>;
    case "stat":
      return (
        <div className={`rounded-lg px-4 py-3 ${c.width === "full" ? "bg-teal-800 text-white" : "border border-slate-200 bg-slate-50 text-slate-900"}`}>
          <p className={`text-xs ${c.width === "full" ? "text-teal-50" : "text-slate-600"}`}>{c.text}</p>
          <p className={`font-semibold leading-tight ${c.width === "full" ? "text-3xl" : "text-lg"}`}>{c.items[0]}</p>
          {c.items[1] && <p className="mt-0.5 text-xs">{c.items[1]}</p>}
        </div>
      );
    case "input":
      if (c.items.length > 0) {
        return (
          <label className="block text-sm font-medium text-slate-700">
            {c.text}{!c.required && <span className="font-normal text-slate-500"> (optional)</span>}
            <select required={c.required && !editing} tabIndex={tab} defaultValue="" className="mt-1 block min-h-[44px] w-full rounded-lg border border-slate-300 bg-white px-3 font-normal text-slate-900">
              <option value="" disabled>Choose</option>
              {c.items.map((x) => <option key={x}>{x}</option>)}
            </select>
          </label>
        );
      }
      return (
        <label className="block text-sm font-medium text-slate-700">
          {c.text}{!c.required && inputType(c.text) !== "search" && <span className="font-normal text-slate-500"> (optional)</span>}
          <input type={inputType(c.text)} required={c.required && !editing} readOnly={editing} tabIndex={tab} placeholder={c.placeholder} autoComplete="off" className="mt-1 block min-h-[44px] w-full rounded-lg border border-slate-300 bg-white px-3 font-normal text-slate-900" />
        </label>
      );
    case "image":
      return (
        <div role="img" aria-label={c.text} className="grid h-40 w-full place-items-center rounded-lg bg-slate-100 text-xs text-slate-600">
          <span className="grid justify-items-center gap-1">
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-7 w-7 fill-none stroke-slate-400" strokeWidth="1.5"><rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="9" cy="10" r="1.8" /><path d="M4 18l5-4 3 2 4-5 5 6" /></svg>
            {c.text || "Image"}
          </span>
        </div>
      );
    case "list":
      return (
        <div>{c.text && <h3 className="mb-2 text-sm font-semibold text-slate-900">{c.text}</h3>}
          <ul className="divide-y divide-slate-200 overflow-hidden rounded-lg border border-slate-200">
            {c.items.map((it, i) => {
              const [name, ...rest] = it.split(", ");
              return (
                <li key={i}><button type="button" tabIndex={tab} onClick={link} className="flex min-h-[52px] w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-slate-50">
                  <span><span className="block font-medium text-slate-900">{name}</span>{rest.length > 0 && <span className="block text-xs text-slate-600">{rest.join(", ")}</span>}</span>
                  {c.target && <span aria-hidden="true" className="text-slate-400">›</span>}
                </button></li>
              );
            })}
          </ul></div>
      );
    case "card":
      return <button type="button" tabIndex={tab} onClick={link} className="flex min-h-[64px] w-full items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-left text-sm font-medium text-slate-900 hover:bg-slate-100">{c.text}{c.target && <span aria-hidden="true" className="text-slate-400">›</span>}</button>;
    case "table":
      return (
        <table className="w-full border-collapse text-sm text-slate-800">{c.text && <caption className="pb-1 text-left font-semibold text-slate-900">{c.text}</caption>}<thead><tr>{c.items.map((h, i) => <th key={i} className="border-b border-slate-300 bg-slate-50 px-2 py-2 text-left text-xs">{h}</th>)}</tr></thead>
          <tbody>{(c.rows?.length ? c.rows : ["", "", ""]).map((r, n) => <tr key={n}>{c.items.map((_, i) => <td key={i} className="border-b border-slate-100 px-2 py-2">{r.split("|")[i]?.trim() || <span className="text-slate-400">—</span>}</td>)}</tr>)}</tbody></table>
      );
    case "form": return <h3 className="border-b border-slate-200 pb-1 text-sm font-semibold text-slate-900">{c.text || "Form"}</h3>;
    case "tabs": return <div role="tablist" className="flex gap-1 border-b border-slate-300">{c.items.map((t, i) => <span key={i} role="tab" aria-selected={i === 0} className={`px-3 py-2 text-sm ${i === 0 ? "border-b-2 border-teal-800 font-medium text-teal-900" : "text-slate-500"}`}>{t}</span>)}</div>;
    case "navbar": return <nav aria-label={c.text} className="flex flex-wrap items-center gap-2 rounded-lg bg-slate-100 px-3"><strong className="mr-2 text-sm text-slate-900">{c.text}</strong>{nav(c.items, menuTargets)}</nav>;
    case "sidebar": return <aside className="flex flex-col rounded-lg bg-slate-100 p-2">{nav(c.items, menuTargets)}</aside>;
    case "dialog":
      return (
        <div role="dialog" aria-label={c.text} className="mx-auto max-w-sm rounded-xl border border-slate-300 bg-white p-4 shadow-lg">
          <p className="mb-3 text-sm text-slate-900">{c.text}</p>
          <div className="flex justify-end gap-2">{c.items.map((it, i) => <button key={i} type="button" tabIndex={tab} onClick={i === c.items.length - 1 ? link : undefined} className={`min-h-[40px] rounded-lg px-3 text-sm ${i === c.items.length - 1 ? "bg-teal-800 text-white" : "border border-slate-300 text-slate-800"}`}>{it}</button>)}</div>
        </div>
      );
  }
}

/** A screen in a device frame. Half and third widths sit side by side except on a phone. */
export function ScreenCanvas({ doc, screen, device, selectedId, onSelect, go, onDrop, shown = "" }: {
  doc: SoftwareDoc; screen: Screen; device: Device; selectedId: string | null;
  onSelect: ((id: string) => void) | null; go: (id: string) => void;
  /** Dropping one component on another puts it just before that one. */
  onDrop?: (id: string, before: string) => void;
  /** Which of the screen's states is drawn: with content, before there is any, or after a failure. */
  shown?: ShownState;
}) {
  const narrow = device === "mobile";
  const basis = (c: UiComponent) => (narrow || c.width === "full" ? "100%" : c.width === "half" ? "calc(50% - 0.5rem)" : "calc(33.33% - 0.67rem)");
  const editing = onSelect !== null;
  // An empty screen has no entries; a failure is shown with the form still filled in.
  const visible = screen.components.filter((c) => (c.state ?? "") === "" ? !(shown === "empty" && ["list", "table"].includes(c.type)) : c.state === shown);
  // People see only the menu of their own role. A phone has no room for a row of links, so
  // there the menu is a bar at the bottom, with what does not fit behind "More".
  const role = (id: string) => doc.screens.find((s) => s.id === id)?.role ?? "";
  const menu = doc.navigation.items.filter((i) => ["", screen.role ?? ""].includes(role(i.screen)));
  const tabs = menu.length > 0 && (doc.navigation.kind === "tabs" || (doc.navigation.kind === "top" && narrow));
  const fits = menu.length > 4 ? menu.slice(0, 3) : menu;
  const more = menu.slice(fits.length);
  const topMenu = !narrow && doc.navigation.kind === "top" && menu.length > 0 && !screen.components.some((c) => c.type === "navbar");
  // Like a real form, a main button only goes on once the required fields are filled in.
  const submit = (e: SyntheticEvent<HTMLFormElement, SubmitEvent>) => {
    e.preventDefault();
    const target = (e.nativeEvent.submitter as HTMLButtonElement | null)?.value;
    if (!editing && target) go(target);
  };
  return (
    <form onSubmit={submit} style={{ width: DEVICE_WIDTH[device], maxWidth: "100%" }} className={`mx-auto flex flex-col overflow-hidden border-[6px] border-neutral-800 bg-white shadow-xl ${narrow ? "min-h-[38rem] rounded-[2.25rem]" : "min-h-[30rem] rounded-xl"}`} data-testid="screen-frame" aria-label={`${screen.name}, ${device} layout`}>
      {topMenu && (
        <nav aria-label="Main" className={`flex items-center gap-1 border-b border-slate-200 bg-slate-50 px-4 py-1 flex-wrap`}>
          <strong className="mr-3 text-sm text-slate-900">{doc.name}</strong>
          {menu.map((i) => <button key={i.screen} type="button" tabIndex={editing ? -1 : 0} aria-current={i.screen === screen.id ? "page" : undefined} onClick={editing ? undefined : () => go(i.screen)} className={`min-h-[40px] rounded px-2 text-sm ${i.screen === screen.id ? "font-semibold text-teal-900" : "text-slate-600"}`}>{i.label}</button>)}
        </nav>
      )}
      <div className={`flex w-full flex-wrap content-start items-start gap-4 p-5 ${narrow ? "" : "mx-auto max-w-3xl"}`}>
        {screen.components.length === 0 && <p className="w-full py-8 text-center text-sm text-slate-400">Empty screen. Add components from the palette.</p>}
        {visible.map((c) => (
          <div
            key={c.id}
            style={{ flexBasis: basis(c) }}
            draggable={Boolean(onDrop) && editing}
            onDragStart={(e) => e.dataTransfer.setData("text/plain", c.id)}
            onDragOver={onDrop && ((e) => e.preventDefault())}
            onDrop={onDrop && ((e) => { e.preventDefault(); onDrop(e.dataTransfer.getData("text/plain"), c.id); })}
            className={`group/piece min-w-0 grow-0 rounded ${editing ? "cursor-grab hover:outline hover:outline-1 hover:outline-offset-2 hover:outline-amber-600/60" : ""} ${editing && c.id === selectedId ? "!outline !outline-2 outline-offset-2 !outline-amber-600" : ""}`}
          >
            {editing && (
              <button type="button" aria-label={`Select ${c.type}: ${c.text || c.items.join(", ")}`} aria-pressed={c.id === selectedId} onClick={() => onSelect(c.id)} className="mb-1 block text-[10px] uppercase tracking-wide text-slate-500 underline focus-visible:opacity-100 aria-pressed:opacity-100 group-hover/piece:opacity-100 [@media(hover:hover)]:opacity-0">{c.type}</button>
            )}
            <div onClick={editing ? () => onSelect(c.id) : undefined} role="presentation"><Piece c={c} doc={doc} go={go} editing={editing} /></div>
          </div>
        ))}
      </div>
      {tabs && (
        <nav aria-label="Tabs" className="relative mt-auto flex justify-around border-t border-slate-200 bg-slate-50 px-1 py-1">
          {fits.map((i) => <button key={i.screen} type="button" tabIndex={editing ? -1 : 0} onClick={editing ? undefined : () => go(i.screen)} aria-current={i.screen === screen.id ? "page" : undefined} className={`min-h-[44px] flex-1 px-1 text-xs ${i.screen === screen.id ? "font-semibold text-teal-900" : "text-slate-600"}`}>{i.label}</button>)}
          {more.length > 0 && (
            <details className="flex-1 text-center">
              <summary className={`flex min-h-[44px] cursor-pointer list-none items-center justify-center px-1 text-xs ${more.some((i) => i.screen === screen.id) ? "font-semibold text-teal-900" : "text-slate-600"}`}>More</summary>
              <div className="absolute bottom-full right-1 mb-1 grid min-w-[10rem] rounded-lg border border-slate-300 bg-white p-1 text-left shadow-lg">
                {more.map((i) => <button key={i.screen} type="button" tabIndex={editing ? -1 : 0} onClick={editing ? undefined : () => go(i.screen)} className="min-h-[44px] rounded px-3 text-left text-sm text-slate-800 hover:bg-slate-100">{i.label}</button>)}
              </div>
            </details>
          )}
        </nav>
      )}
    </form>
  );
}
