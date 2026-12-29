import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { ComponentType, SoftwareDoc, SoftwareView, UiComponent, Width } from "../../types/software";
import { describeError, inputClass, primaryButton, quietButton } from "../planning/ui";
import { ScreenCanvas, type Device, type ShownState } from "./SoftwareCanvas";
import { begin, commit, redo, undo, type History } from "./history";
import { EditorFrame } from "./EditorFrame";
import { ProposalBanner } from "./ProposalBanner";
import { addComponent, addJourney, addScreen, brokenLinks, duplicateComponent, mapScreen, moveComponent, placeComponent, removeComponent, removeScreen, updateComponent } from "./softwareEdit";
import { IssueList, NeedList, Versions } from "./SidePanels";
import { ArchitecturePlan } from "./ArchitecturePlan";
import { BuildPlan } from "./BuildPlan";
import { Loading, Fold, Segmented } from "../../primitives/Workspace";
import { Examples, StudioStart } from "./StudioStart";

const TYPES: ComponentType[] = ["heading", "text", "button", "input", "image", "list", "card", "table", "form", "tabs", "navbar", "sidebar", "dialog", "stat"];
const WIDTHS: Width[] = ["full", "half", "third"];
const LISTY: ComponentType[] = ["list", "table", "tabs", "navbar", "sidebar", "dialog", "stat", "input"];
const LINKY: ComponentType[] = ["button", "card", "list", "dialog"];

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function ComponentInspector({ c, doc, readOnly, onChange }: { c: UiComponent; doc: SoftwareDoc; readOnly: boolean; onChange: (p: Partial<UiComponent>) => void }) {
  const { t } = useLanguage();
  return (
    <div className="space-y-2">
      <label className="block text-forge-1 text-forge-text-secondary">{t("Text")}
        <input className={inputClass} value={c.text} disabled={readOnly} onChange={(e) => onChange({ text: e.target.value })} />
      </label>
      {c.type === "input" && (
        <>
          <label className="block text-forge-1 text-forge-text-secondary">{t("Placeholder")}
            <input className={inputClass} value={c.placeholder} disabled={readOnly} onChange={(e) => onChange({ placeholder: e.target.value })} />
          </label>
          <label className="flex min-h-[44px] items-center gap-2 text-forge-2"><input type="checkbox" checked={c.required} disabled={readOnly} onChange={(e) => onChange({ required: e.target.checked })} />{t("Required")}</label>
        </>
      )}
      {LISTY.includes(c.type) && (
        <label className="block text-forge-1 text-forge-text-secondary">{t("Entries, one per line")}
          <textarea className={`${inputClass} min-h-[88px]`} value={c.items.join("\n")} disabled={readOnly} onChange={(e) => onChange({ items: e.target.value.split("\n").slice(0, 12) })} />
        </label>
      )}
      {LINKY.includes(c.type) && (
        <label className="block text-forge-1 text-forge-text-secondary">{t("Opens screen")}
          <select className={inputClass} value={c.target ?? ""} disabled={readOnly} onChange={(e) => onChange({ target: e.target.value || null })}>
            <option value="">{t("Nowhere")}</option>
            {doc.screens.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </label>
      )}
      {c.type === "text" && (
        <label className="block text-forge-1 text-forge-text-secondary">{t("Shown when")}
          <select className={inputClass} value={c.state ?? ""} disabled={readOnly} onChange={(e) => onChange({ state: e.target.value as ShownState })}>
            <option value="">{t("Always")}</option>
            <option value="empty">{t("Nothing yet")}</option>
            <option value="error">{t("Something failed")}</option>
          </select>
        </label>
      )}
      <label className="block text-forge-1 text-forge-text-secondary">{t("Width")}
        <select className={inputClass} value={c.width} disabled={readOnly} onChange={(e) => onChange({ width: e.target.value as Width })}>
          {WIDTHS.map((w) => <option key={w} value={w}>{t(w)}</option>)}
        </select>
      </label>
      {c.type === "button" && (
        <label className="block text-forge-1 text-forge-text-secondary">{t("Style")}
          <select className={inputClass} value={c.style} disabled={readOnly} onChange={(e) => onChange({ style: e.target.value as UiComponent["style"] })}>
            {["primary", "secondary", "plain"].map((s) => <option key={s} value={s}>{t(s)}</option>)}
          </select>
        </label>
      )}
    </div>
  );
}

/** The software side of the design studio: screens, wireframes, links, journeys and a clickable
 * prototype. Edits stay in the browser until Save; suggestions stay previews until approved. */
export function SoftwareStudio({ startupId, canWrite, switcher }: { startupId: string; canWrite: boolean; switcher?: ReactNode }) {
  const { t } = useLanguage();
  const [view, setView] = useState<SoftwareView | null>(null);
  const [history, setHistory] = useState<History<SoftwareDoc> | null>(null);
  const [screenId, setScreenId] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [device, setDevice] = useState<Device>("mobile");
  const [shown, setShown] = useState<ShownState>("");
  const [page, setPage] = useState<"screens" | "plan" | "build">("screens");
  const [prototype, setPrototype] = useState(false);
  const [here, setHere] = useState<string | null>(null);
  const [trail, setTrail] = useState<string[]>([]);
  const [previewing, setPreviewing] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const apply = useCallback((next: SoftwareView) => {
    setView(next);
    setHistory(next.document ? begin(next.document) : null);
    // With nothing saved yet, the suggestion is the only thing to look at.
    setPreviewing(!next.saved && next.proposal?.status === "pending");
    setSelected(null);
    setScreenId((id) => (next.document?.screens.some((s) => s.id === id) ? id : (next.document?.start ?? next.document?.screens[0]?.id ?? null)));
  }, []);
  const load = useCallback(() => api.getSoftwareDesign(startupId).then(apply, (e) => setError(describeError(e))), [startupId, apply]);
  useEffect(() => void load(), [load]);

  const proposal = view?.proposal?.status === "pending" ? view.proposal : null;
  const editable = history?.present ?? null;
  const dirty = Boolean(editable && JSON.stringify(editable) !== JSON.stringify(view?.document));
  const doc = previewing && proposal ? proposal.document : editable;
  const readOnly = !canWrite || previewing || prototype;
  const screen = doc?.screens.find((s) => s.id === (prototype ? here : screenId)) ?? doc?.screens[0] ?? null;
  const picked = screen?.components.find((c) => c.id === selected) ?? null;
  const links = useMemo(() => (editable ? brokenLinks(editable) : []), [editable]);

  const change = (f: (d: SoftwareDoc) => SoftwareDoc) => {
    if (readOnly) return;
    setNotice(null);
    setHistory((h) => (h ? commit(h, f(h.present)) : h));
  };
  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await work();
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusy(false);
    }
  };
  const blank = () => run(async () => {
    const first = addScreen({ name: "My app", platform: "both", start: null, screens: [], journeys: [], navigation: { kind: "none", items: [] }, requirements: [], entities: [], services: [], stack: [] }, "Home").doc;
    apply(await api.saveSoftwareDesign(startupId, first, "Blank app", 0));
  });
  const save = () => run(async () => {
    apply(await api.saveSoftwareDesign(startupId, history!.present, "Edited in the studio", view?.saved?.version ?? 0));
    setNotice(t("Design saved."));
  });
  const ask = () => run(async () => {
    await (view?.document ? api.editSoftwareDesign(startupId, text) : api.startSoftwareDesign(startupId, text));
    setText("");
    await load();
  });
  const play = (from: string | null) => {
    setHere(from ?? doc?.start ?? doc?.screens[0]?.id ?? null);
    setTrail([]);
    setPrototype(true);
  };
  const go = (id: string) => {
    setTrail((tr) => (here ? [...tr, here] : tr));
    setHere(id);
  };

  if (!view) return error ? <p role="alert" className="text-forge-risk">{error}</p> : <Loading />;

  const has = (state: string) => Boolean(state && screen?.components.some((c) => c.state === state));
  const issues = previewing && proposal ? proposal.issues : view.issues;
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      {error && <p role="alert" className="text-forge-risk">{error}</p>}
      {proposal && (
        <ProposalBanner instruction={proposal.instruction} applied={proposal.applied} refused={proposal.refused} previewing={previewing} dirty={dirty} busy={busy} canWrite={canWrite}
          onPreview={() => { setPrototype(false); setPreviewing((v) => !v); }} onApprove={() => run(async () => apply(await api.approveSoftwareProposal(startupId, proposal.base_version)))} onReject={() => run(async () => apply(await api.rejectSoftwareProposal(startupId)))} />
      )}

      {!doc || !screen ? (
        <>
        <div>{switcher}</div>
        <StudioStart icon="software" title={t("What app do you want to build?")} note={t("Describe it and review the suggested screens, or start blank. You can edit, connect and try every screen.")}>
          {canWrite && (
            <div className="flex flex-wrap items-end gap-3">
              <Examples items={["A scheduling platform for small teams with shifts and approvals", "A booking app for a small clinic", "An app that tracks stock in a shop"]} onPick={setText} />
              <label className="w-full text-forge-1 text-forge-text-secondary">{t("Describe the app")}
                <textarea className={`${inputClass} min-h-[88px]`} value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} />
              </label>
              <button type="button" className={primaryButton} disabled={busy || text.trim().length < 3} onClick={ask}>{busy ? t("Working…") : t("Suggest screens")}</button>
              <button type="button" className={quietButton} disabled={busy} onClick={blank}>{t("Start blank")}</button>
            </div>
          )}
        </StudioStart>
        </>
      ) : (
        <EditorFrame
          label={t("App design tools")}
          leftLabel={t("Screens")}
          toolbar={
            <>
              {switcher}
              <button type="button" className={quietButton} disabled={readOnly || !history?.past.length} onClick={() => setHistory((h) => h && undo(h))}>{t("Undo")}</button>
              <button type="button" className={quietButton} disabled={readOnly || !history?.future.length} onClick={() => setHistory((h) => h && redo(h))}>{t("Redo")}</button>
              {canWrite && <button type="button" className={primaryButton} disabled={busy || previewing || !dirty} onClick={save}>{t("Save design")}</button>}
              <span className="text-forge-1 text-forge-text-tertiary" role="status">{notice ?? (previewing ? t("Previewing a suggestion") : dirty ? t("Unsaved changes") : view.saved ? `${t("Saved")} · v${view.saved.version}` : "")}</span>
            </>
          }
          left={
            <>
              <Fold open title={t("Screens")}>
            <nav aria-label={t("Screens")} className="space-y-1">
              <ul className="space-y-1">
                {doc.screens.map((s) => (
                  <li key={s.id} className="flex items-center gap-1">
                    <button type="button" aria-pressed={s.id === screen.id} onClick={() => { setSelected(null); if (prototype) go(s.id); else setScreenId(s.id); }} className={`min-h-[44px] grow rounded-forge-sm border-l-2 px-3 text-left text-forge-2 hover:bg-forge-text/[.06] ${s.id === screen.id ? "border-forge-accent bg-forge-accent/15 font-medium text-forge-text" : "border-transparent text-forge-text-secondary"}`}>
                      {s.name}{s.id === doc.start && <span className="ml-1 text-forge-1 text-forge-text-tertiary">({t("start")})</span>}
                    </button>
                  </li>
                ))}
              </ul>
              {!readOnly && (
                <div className="space-y-1 border-t border-forge-text/[.12] pt-2">
                  <button type="button" className={`${quietButton} w-full`} onClick={() => { const n = window.prompt(t("Screen name")); if (n?.trim()) change((d) => addScreen(d, n.trim()).doc); }}>{t("Add screen")}</button>
                  <label className="block text-forge-1 text-forge-text-secondary">{t("Rename")}
                    <input className={inputClass} value={screen.name} onChange={(e) => change((d) => mapScreen(d, screen.id, (s) => ({ ...s, name: e.target.value || s.name })))} />
                  </label>
                  <button type="button" className={`${quietButton} w-full`} disabled={screen.id === doc.start} onClick={() => change((d) => ({ ...d, start: screen.id }))}>{t("Make start screen")}</button>
                  <button type="button" className={`${quietButton} w-full`} disabled={doc.screens.length < 2} onClick={() => change((d) => removeScreen(d, screen.id))}>{t("Delete screen")}</button>
                </div>
              )}
            </nav>
              </Fold>
              {canWrite && (
                <Fold title={t("Assistant")}>
                  <div className="space-y-2">
                    <label className="block text-forge-1 text-forge-text-secondary">{t("Ask for a change")}
                      <textarea className={`${inputClass} min-h-[88px]`} value={text} onChange={(e) => setText(e.target.value)} maxLength={500} />
                    </label>
                    <button type="button" className={primaryButton} disabled={busy || text.trim().length < 3} onClick={ask}>{busy ? t("Working…") : t("Suggest")}</button>
                    <p className="text-forge-1 text-forge-text-tertiary">{t("The assistant proposes edits. Nothing changes until you approve.")}</p>
                  </div>
                </Fold>
              )}
              <Fold title={t("User journeys")}>
                <div className="space-y-2">
                  {doc.journeys.length === 0 && <p className="text-forge-2 text-forge-text-tertiary">{t("No journeys yet.")}</p>}
                  {doc.journeys.map((j) => (
                    <div key={j.id} className="text-forge-2">
                      <p className="font-medium">{j.name}</p>
                      <p className="text-forge-text-secondary">{j.steps.map((s) => doc.screens.find((x) => x.id === s)?.name ?? "?").join(" → ")}</p>
                      <button type="button" className="min-h-[44px] underline" onClick={() => play(j.steps[0])}>{t("Walk through")}</button>
                    </div>
                  ))}
                  {!readOnly && <button type="button" className={quietButton} onClick={() => { const n = window.prompt(t("Journey name")); if (n?.trim()) change((d) => addJourney(d, n.trim(), d.screens.slice(0, 3).map((s) => s.id))); }}>{t("Add journey")}</button>}
                </div>
              </Fold>
            </>
          }
          right={
            <>
              {!prototype && (
                <Fold open title={picked ? t("Selected component") : t("Add a component")}>
                  <div>
                    {picked ? (
                      <div className="space-y-2">
                        <ComponentInspector c={picked} doc={doc} readOnly={readOnly} onChange={(p) => change((d) => updateComponent(d, screen.id, picked.id, p))} />
                        {!readOnly && (
                          <div className="flex flex-wrap gap-2">
                            <button type="button" className={quietButton} onClick={() => change((d) => moveComponent(d, screen.id, picked.id, -1))}>{t("Move up")}</button>
                            <button type="button" className={quietButton} onClick={() => change((d) => moveComponent(d, screen.id, picked.id, 1))}>{t("Move down")}</button>
                            <button type="button" className={quietButton} onClick={() => { const r = duplicateComponent(doc, screen.id, picked.id); if (r) { change(() => r.doc); setSelected(r.id); } }}>{t("Duplicate")}</button>
                            <button type="button" className={quietButton} onClick={() => { change((d) => removeComponent(d, screen.id, picked.id)); setSelected(null); }}>{t("Delete")}</button>
                          </div>
                        )}
                        <button type="button" className="min-h-[44px] underline" onClick={() => setSelected(null)}>{t("Done")}</button>
                      </div>
                    ) : (
                      <div className="grid grid-cols-2 gap-2">
                        {TYPES.map((ty) => <button key={ty} type="button" disabled={readOnly} className={`${quietButton} first-letter:uppercase`} onClick={() => { const r = addComponent(doc, screen.id, ty); change(() => r.doc); setSelected(r.id); }}>{t(ty)}</button>)}
                      </div>
                    )}
                  </div>
                </Fold>
              )}
              {!!view.needs?.length && (
                <Fold open title={t("What it needs besides screens")}>
                  <p className="text-forge-1 text-forge-text-tertiary">{t("These decide whether real records are safe in it. Checked when the design is saved.")}</p>
                  <NeedList needs={view.needs} />
                </Fold>
              )}
              <Fold title={t("History")}>
                <div><Versions versions={view.versions} current={view.saved?.version} disabled={!canWrite || busy || dirty} onRestore={(v) => run(async () => { apply(await api.restoreSoftwareDesign(startupId, v)); setNotice(t("Earlier version restored.")); })} /></div>
              </Fold>
              <Fold title={t("Export")}>
                <button type="button" className={quietButton} onClick={() => download(`${doc.name.replace(/\W+/g, "-")}.json`, JSON.stringify(doc, null, 2), "application/json")}>{t("Export JSON")}</button>
              </Fold>
              <p className="px-1 text-forge-1 text-forge-text-tertiary">{t("Wireframes show structure and flow, not final visual design. Accessibility notes are prompts to review, not a compliance check.")}</p>
            </>
          }
          footer={
            <>
              <IssueList issues={issues} none="No broken links or unreachable screens detected." />
              {links.length > 0 && <p className="text-forge-1 text-forge-notsure">{t("Links to missing screens")}: {links.join(", ")}</p>}
            </>
          }
        >
          <div className="absolute inset-0 flex flex-col">
            <div className="metal-bar flex shrink-0 flex-wrap items-center gap-2 border-b border-forge-surface-border p-1.5">
              <Segmented label={t("Show")} options={[{ id: "screens", label: t("Screens") }, { id: "plan", label: t("Product plan") }, { id: "build", label: t("Build plan"), disabled: !view.saved }]} value={page} onChange={(p) => { setPrototype(false); setPage(p as typeof page); }} />
              {page === "screens" && (
                <>
                  <Segmented label={t("Screen size")} options={(["mobile", "tablet", "desktop"] as Device[]).map((d) => ({ id: d, label: t(d) }))} value={device} onChange={(d) => setDevice(d as Device)} />
                  <Segmented label={t("Screen state")} options={[{ id: "", label: t("In use") }, { id: "empty", label: t("Nothing yet"), disabled: !has("empty") }, { id: "error", label: t("Something failed"), disabled: !has("error") }]} value={has(shown) ? shown : ""} onChange={(v) => setShown(v as ShownState)} />
                  <button type="button" className={quietButton} aria-pressed={prototype} onClick={() => (prototype ? setPrototype(false) : play(screen.id))}>{prototype ? t("Back to editing") : t("Try the prototype")}</button>
                </>
              )}
              {prototype && (
                <div className="flex flex-wrap items-center gap-2 text-forge-2 text-forge-text-secondary" role="status">
                  <span>{t("Prototype")}: {screen.name}</span>
                  <button type="button" className={quietButton} disabled={!trail.length} onClick={() => { setHere(trail[trail.length - 1]); setTrail((tr) => tr.slice(0, -1)); }}>{t("Back")}</button>
                  <button type="button" className={quietButton} onClick={() => play(null)}>{t("Restart")}</button>
                </div>
              )}
            </div>
            <div className="min-h-0 flex-1 overflow-auto bg-forge-text/[.05] p-4">
              {page === "screens" && (
                <ScreenCanvas doc={doc} screen={screen} device={device} selectedId={selected} onSelect={prototype ? null : setSelected} go={go} shown={has(shown) ? shown : ""}
                  onDrop={readOnly ? undefined : (id, before) => change((d) => placeComponent(d, screen.id, id, before))} />
              )}
              {page === "plan" && <ArchitecturePlan doc={doc} readOnly={readOnly} change={change} />}
              {page === "build" && <div className="mx-auto max-w-2xl rounded-forge-lg metal-panel p-5"><BuildPlan startupId={startupId} canWrite={canWrite} /></div>}
            </div>
          </div>
        </EditorFrame>
      )}
    </div>
  );
}
