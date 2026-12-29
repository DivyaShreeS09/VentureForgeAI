import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import * as api from "../../services/api";
import type { Brief, Catalogue, CatalogueAsset, DesignView, Issue, Opening, Room, Scene, SceneObject } from "../../types/design";
import { useLanguage } from "../../context/LanguageContext";
import { describeError as errorText, primaryButton, quietButton } from "../planning/ui";
import { addAsset, commit, duplicateObject, moveObject, moveOpening, redo, reshapeObject, removeObject, replaceAsset, resizeObject, rotateObject, startHistory, undo, updateObject, type Handle, type History } from "./edit";
import { EditorFrame } from "./EditorFrame";
import { FloorPlan } from "./FloorPlan";
import { problemIds } from "./geometry";
import { ObjectInspector, RoomInspector } from "./Inspector";
import { usePrefetchAssets, failedAssets } from "./assets3d";
import { ArPreview } from "./ArPreview";
import { Loading, Fold } from "../../primitives/Workspace";
import { ProposalBanner } from "./ProposalBanner";
import { AiPanel, AssetLibrary, BillPanel, Hierarchy, IssueList, ProcurementUpdate, Versions } from "./SidePanels";
import { Safe3D, webglAvailable } from "./Safe3D";
import { StudioStart } from "./StudioStart";

const Viewport3D = lazy(() => import("./Viewport3D"));

const VIEWS = [["3d", "3D view"], ["front", "Front view"], ["top", "Top view"], ["walk", "Walk through"], ["plan", "Flat plan"]] as const;
type Mode = (typeof VIEWS)[number][0];

/** The 3D design studio of one venture. Edits stay in the browser until Save; suggestions from
 * the assistant stay a preview until approved. */
export function DesignPanel({ startupId, canWrite, switcher }: { startupId: string; canWrite: boolean; switcher?: ReactNode }) {
  const { t } = useLanguage();
  const [view, setView] = useState<DesignView | null>(null);
  const [catalogue, setCatalogue] = useState<Catalogue | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [live, setLive] = useState<Scene | null>(null);
  // A drag can end before React has drawn its last move, so the ending reads the newest scene here.
  const liveRef = useRef<Scene | null>(null);
  const setDraft = (next: Scene | null) => {
    liveRef.current = next;
    setLive(next);
  };
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [measuring, setMeasuring] = useState(false);
  const [snapStep, setSnapStep] = useState(0.1);
  usePrefetchAssets();
  const missingModels = failedAssets();
  const [hasWebgl, setHasWebgl] = useState(webglAvailable);
  const [mode, setMode] = useState<Mode>(() => (!hasWebgl ? "plan" : window.innerWidth < 640 ? "top" : "3d"));
  const newest = useRef(0);

  // `keepEdits` refreshes the server's side (versions, proposal, bill) without replacing what
  // the person is editing.
  const apply = useCallback((next: DesignView, keepEdits = false) => {
    // Kept edits still belong to the version they were made from.
    setView((old) => (keepEdits && old ? { ...next, saved: old.saved } : next));
    // With nothing saved yet, the suggestion is the only thing to look at.
    setPreviewing(!next.saved && next.proposal?.status === "pending");
    if (keepEdits) return;
    setHistory(next.scene ? startHistory(next.scene) : null);
    setDraft(null);
    setSelectedId(null);
    setIssues(next.issues);
  }, []);

  const load = useCallback(async (keepEdits = false) => {
    const ticket = ++newest.current;
    try {
      const next = await api.getDesign(startupId);
      if (ticket === newest.current) apply(next, keepEdits);
    } catch (e) {
      if (ticket === newest.current) setError(errorText(e));
    }
  }, [startupId, apply]);

  useEffect(() => {
    void load();
    api.getDesignCatalogue(startupId).then(setCatalogue, () => setCatalogue(null));
  }, [startupId, load]);

  const savedScene = view?.scene ?? null;
  const editable = history?.present ?? null;
  const dirty = Boolean(editable && JSON.stringify(editable) !== JSON.stringify(savedScene));
  const proposal = view?.proposal?.status === "pending" ? view.proposal : null;
  const scene = previewing && proposal ? proposal.scene : (live ?? editable);
  const readOnly = !canWrite || previewing;
  const problems = useMemo(() => (scene ? problemIds(scene) : new Set<string>()), [scene]);
  const selected = scene?.objects.find((o) => o.id === selectedId) ?? null;

  // The server's full check (doors, walkways) follows each committed change.
  useEffect(() => {
    if (!editable || !dirty) {
      setIssues(view?.issues ?? []);
      return;
    }
    let current = true;
    const timer = setTimeout(() => {
      api.checkDesign(startupId, editable).then(
        (r) => current && setIssues(r.issues),
        () => undefined, // The instant in-browser overlap marks remain when offline.
      );
    }, 500);
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [editable, dirty, startupId, view]);

  const change = (next: (s: Scene) => Scene) => {
    if (readOnly) return;
    setNotice(null);
    setHistory((h) => (h ? commit(h, next(h.present)) : h));
  };
  const onObject = (id: string, c: Partial<SceneObject>) =>
    change((s) => {
      if (c.w !== undefined || c.d !== undefined || c.h !== undefined) return resizeObject(s, id, c);
      return updateObject(s, id, c);
    });
  const remove = (id: string) => {
    change((s) => removeObject(s, id));
    setSelectedId(null);
  };
  const duplicate = (id: string) => {
    if (!editable || readOnly) return;
    const copy = duplicateObject(editable, id);
    if (!copy) return;
    change(() => copy.scene);
    setSelectedId(copy.id);
  };
  const replace = (id: string, asset: CatalogueAsset) => change((s) => replaceAsset(s, id, asset));
  const add = (asset: CatalogueAsset) => {
    if (!editable || readOnly) return;
    const added = addAsset(editable, asset);
    change(() => added.scene);
    setSelectedId(added.id);
  };

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await work();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  const save = () =>
    run(async () => {
      await api.saveDesign(startupId, history!.present, "Edited in the studio", view?.saved?.version ?? 0);
      await load();
      setNotice(t("Design saved."));
    });
  const startRoom = () =>
    run(async () => {
      await api.saveDesign(startupId, {
        room: { width: 6, depth: 5, height: 3, floor_color: "#8a7966", wall_color: "#e8e2d6", floor_finish: "plain" },
        objects: [],
        openings: [{ id: "door_1", kind: "door", wall: "south", offset: 1, width: 1, height: 2.1, sill: 0 }],
        zones: [],
        min_aisle: 0.8,
        venue: "generic",
      }, "Empty room", 0);
      await load();
    });
  const suggest = (request: () => Promise<unknown>) =>
    run(async () => {
      await request();
      await load(dirty);
    });
  const onText = (text: string) =>
    suggest(() => (savedScene ? api.editDesign(startupId, text) : api.generateDesign(startupId, { text })));
  const onBrief = (brief: Brief) => suggest(() => api.generateDesign(startupId, { brief }));
  const approve = () => run(async () => apply(await api.approveDesignProposal(startupId, proposal!.base_version)));
  const reject = () => run(async () => apply(await api.rejectDesignProposal(startupId), dirty));
  const restore = (version: number) =>
    run(async () => {
      await api.restoreDesign(startupId, version);
      await load();
      setNotice(t("Earlier version restored."));
    });

  const onKeyDown = (e: React.KeyboardEvent) => {
    if ((e.target as HTMLElement).matches("input, textarea, select")) return;
    const key = e.key.toLowerCase();
    // W A S D and the arrows walk through the room, so they do not edit objects there.
    if (mode === "walk" && !(e.ctrlKey || e.metaKey)) return;
    if ((e.ctrlKey || e.metaKey) && (key === "z" || key === "y")) {
      e.preventDefault();
      if (!readOnly) setHistory((h) => (h ? (key === "y" || e.shiftKey ? redo(h) : undo(h)) : h));
      return;
    }
    if (!selected || readOnly) return;
    const step = e.shiftKey ? 0.5 : 0.1;
    const moves: Record<string, [number, number]> = { arrowleft: [-step, 0], arrowright: [step, 0], arrowup: [0, -step], arrowdown: [0, step] };
    if (moves[key]) {
      e.preventDefault();
      change((s) => moveObject(s, selected.id, selected.x + moves[key][0], selected.z + moves[key][1], false));
    } else if (key === "r") change((s) => rotateObject(s, selected.id, selected.rotation + 90));
    else if (key === "delete" || key === "backspace") remove(selected.id);
    else if (key === "d") duplicate(selected.id);
    else if (key === "+" || key === "=" || key === "-") {
      // Direct resizing from the keyboard: 10 cm each way, never below 10 cm.
      const grow = key === "-" ? -0.1 : 0.1;
      change((s) => resizeObject(s, selected.id, { w: Math.max(0.1, Math.round((selected.w + grow) * 100) / 100), d: Math.max(0.1, Math.round((selected.d + grow) * 100) / 100) }));
    }
  };

  if (!view) {
    return error ? <p role="alert" className="text-forge-risk">{error}</p> : <Loading />;
  }

  const viewProps = {
    scene: scene!,
    selectedId,
    problems,
    readOnly,
    onSelect: setSelectedId,
    onMove: (id: string, x: number, z: number) => editable && !readOnly && setDraft(moveObject(editable, id, x, z, snapStep)),
    onReshape: (id: string, handle: Handle, x: number, z: number) => editable && !readOnly && setDraft(reshapeObject(editable, id, handle, x, z)),
    // The pointer sets the top of the object; its height is that top less the raised-by amount.
    onHeight: (id: string, top: number) => {
      const o = editable?.objects.find((q) => q.id === id);
      if (editable && o && !readOnly) setDraft(resizeObject(editable, id, { h: Math.max(0.05, Math.round((top - o.elevation) * 20) / 20) }));
    },
    onOpening: (id: string, offset: number) => editable && !readOnly && setDraft(moveOpening(editable, id, offset)),
    onMoveEnd: () => {
      const final = liveRef.current;
      if (final) change(() => final);
      setDraft(null);
    },
  };

  const assistant = <AiPanel hasScene={savedScene !== null} busy={busy} readOnly={false} onText={onText} onBrief={onBrief} />;
  const overlay = "min-h-[36px] rounded-forge-sm px-3 text-forge-1 font-medium";

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      {error && <p role="alert" className="text-forge-risk">{error}</p>}

      {proposal && (
        <ProposalBanner instruction={proposal.instruction} applied={proposal.applied} refused={proposal.refused} previewing={previewing} dirty={dirty} busy={busy} canWrite={canWrite}
          onPreview={() => setPreviewing((v) => !v)} onApprove={approve} onReject={reject}>
          {proposal.issues.some((i) => i.severity === "error") && <IssueList issues={proposal.issues} />}
          {proposal.notes && <p className="text-forge-text-tertiary">{proposal.notes}</p>}
        </ProposalBanner>
      )}

      {!scene ? (
        <>
          <div>{switcher}</div>
          <StudioStart icon="design" title={t("What space do you want to plan?")} note={t("Start from a suggestion, or from an empty room. You can move, resize and replace everything afterwards.")}>
            {canWrite ? assistant : <p className="text-forge-2 text-forge-text-tertiary">{t("You can view this venture but not change its design.")}</p>}
              {canWrite && <button type="button" className={quietButton} disabled={busy} onClick={startRoom}>{t("Start with an empty room")}</button>}
              {proposal && <p className="text-forge-2 text-forge-text-tertiary">{t("Preview the suggestion above to see it.")}</p>}
          </StudioStart>
        </>
      ) : (
        <EditorFrame
          label={t("Design tools")}
          leftLabel={t("Library")}
          toolbar={
            <>
              {switcher}
              <button type="button" className={quietButton} disabled={readOnly || !history?.past.length} onClick={() => setHistory((h) => h && undo(h))}>{t("Undo")}</button>
              <button type="button" className={quietButton} disabled={readOnly || !history?.future.length} onClick={() => setHistory((h) => h && redo(h))}>{t("Redo")}</button>
              {canWrite && <button type="button" className={primaryButton} disabled={busy || previewing || !dirty} onClick={save}>{t("Save design")}</button>}
              {canWrite && <button type="button" className={quietButton} disabled={busy || previewing || dirty || !savedScene} title={dirty ? t("Save your changes first.") : undefined} onClick={() => suggest(() => api.arrangeDesign(startupId))}>{t("Arrange the room")}</button>}
              <span className="text-forge-1 text-forge-text-tertiary" role="status">
                {notice ?? (previewing ? t("Previewing a suggestion") : dirty ? t("Unsaved changes") : view.saved ? `${t("Saved")} · v${view.saved.version}` : "")}
              </span>
            </>
          }
          left={
            <>
              {canWrite && <Fold open title={t("Assistant")}>{assistant}</Fold>}
              {/* On a phone the whole library would bury the design under it. */}
              <Fold open={window.innerWidth >= 1024} title={t("Add objects")}>
                <AssetLibrary catalogue={catalogue} readOnly={readOnly} onAdd={add} />
              </Fold>
              <Fold title={t("Objects")}>
                <Hierarchy scene={scene} selectedId={selectedId} problems={problems} onSelect={setSelectedId} />
              </Fold>
            </>
          }
          right={
            <>
              <Fold open title={selected ? t("Selected object") : t("Room")}>
                {selected ? (
                  <ObjectInspector
                    o={selected}
                    readOnly={readOnly}
                    onChange={(c) => onObject(selected.id, c)}
                    onRotate={(deg) => change((s) => rotateObject(s, selected.id, deg))}
                    assets={catalogue?.assets.filter((a) => a.kind === catalogue.assets.find((c) => c.id === selected.asset)?.kind) ?? []}
                    onReplace={(asset) => replace(selected.id, asset)}
                  />
                ) : (
                  <RoomInspector
                    scene={scene}
                    readOnly={readOnly}
                    onRoom={(c: Partial<Room>) => change((s) => ({ ...s, room: { ...s.room, ...c } }))}
                    onOpenings={(openings: Opening[]) => change((s) => ({ ...s, openings }))}
                  />
                )}
              </Fold>
              <Fold title={t("Bill of materials")}>
                {dirty && <p className="mb-2 text-forge-1 text-forge-notsure">{t("Shows the saved design. Save to update it.")}</p>}
                <BillPanel bill={view.bill} />
                {!dirty && <ProcurementUpdate startupId={startupId} scene={Boolean(view.saved)} version={view.saved?.version} canWrite={canWrite && !busy} />}
              </Fold>
              <Fold title={t("View in my space (AR)")}>
                <ArPreview scene={scene} />
              </Fold>
              <Fold title={t("History")}>
                <Versions versions={view.versions} current={view.saved?.version} disabled={!canWrite || busy || dirty} onRestore={restore} />
              </Fold>
              <p className="px-1 text-forge-1 text-forge-text-tertiary">{t("Models are drawn at the sizes you set, so their proportions may be stretched. They are not exact products.")}</p>
              <p className="px-1 text-forge-1 text-forge-text-tertiary">{t("Checked here: overlaps, doors and walking space. Not checked: building, fire, electrical, plumbing or accessibility rules.")}</p>
              {missingModels.length > 0 && <p role="status" className="px-1 text-forge-1 text-forge-notsure">{t("Some realistic models could not be loaded, so simple shapes are shown instead")}: {missingModels.join(", ")}.</p>}
            </>
          }
          footer={<IssueList issues={previewing && proposal ? proposal.issues : issues} />}
        >
          {/* A keyboard-operated editing surface: role="application" with its own keys. */}
          {/* eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions */}
          <div
            // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
            tabIndex={0}
            onKeyDown={onKeyDown}
            aria-label={t("Design view. Select an object, then use arrow keys to move, R to rotate, plus or minus to resize, D to duplicate, Delete to remove.")}
            role="application"
            data-testid="design-view"
            className="absolute inset-0 max-sm:relative max-sm:inset-auto max-sm:min-h-0 max-sm:flex-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-forge-accent"
          >
            {mode === "plan" ? (
              <div className={`h-full bg-[#efece6] ${hasWebgl ? "sm:pt-14" : "sm:pt-28"}`}><FloorPlan {...viewProps} /></div>
            ) : (
              <Safe3D fallback={<FloorPlan {...viewProps} />} onFail={() => { setHasWebgl(false); setMode("plan"); setMeasuring(false); }}>
                <Suspense fallback={<p className="p-4 pt-20 text-forge-text-tertiary">{t("Loading the 3D view…")}</p>}>
                  <Viewport3D {...viewProps} mode={mode} measuring={measuring} />
                </Suspense>
              </Safe3D>
            )}
          </div>
          <div className="metal-bar absolute left-2 top-2 flex max-w-[calc(100%-1rem)] max-sm:static max-sm:order-first max-sm:m-2 flex-wrap items-center gap-1 rounded-forge-md border border-forge-surface-border p-1">
            <div role="group" aria-label={t("View")} className="flex flex-wrap">
              {VIEWS.map(([id, label]) => (
                <button key={id} type="button" aria-pressed={mode === id} disabled={id !== "plan" && !hasWebgl} onClick={() => { setMode(id); if (id === "walk") setSelectedId(null); }}
                  className={`${overlay} disabled:opacity-50 ${mode === id ? "metal-gold" : "text-forge-text-secondary hover:text-forge-text"}`}>{t(label)}</button>
              ))}
            </div>
            <button type="button" className={`${overlay} border-l border-forge-surface-border ${measuring ? "metal-gold" : "text-forge-text-secondary hover:text-forge-text"}`} aria-pressed={measuring} disabled={mode === "plan"} onClick={() => setMeasuring((v) => !v)}>{t("Measure")}</button>
            <label className="flex items-center gap-1 px-2 text-forge-1 text-forge-text-secondary">
              {t("Snap")}
              <select className="min-h-[36px] rounded-forge-sm bg-transparent px-1" value={snapStep} onChange={(e) => setSnapStep(Number(e.target.value))}>
                <option value={0}>{t("Off")}</option>
                <option value={0.05}>5 cm</option>
                <option value={0.1}>10 cm</option>
                <option value={0.25}>25 cm</option>
                <option value={0.5}>50 cm</option>
              </select>
            </label>
          </div>
          {!hasWebgl && <p className="absolute left-2 top-16 max-sm:static max-sm:order-first max-sm:mx-2 rounded-forge-sm bg-forge-surface-1 px-3 py-1 text-forge-1 text-forge-notsure">{t("This browser cannot draw 3D, so the floor plan is shown. You can still select, move, resize, check and price everything here.")}</p>}
          {selected && mode !== "walk" && (
            <div role="group" aria-label={t("Selected object")} className="metal-bar absolute inset-x-0 bottom-2 mx-auto flex w-fit max-w-[calc(100%-1rem)] flex-wrap items-center justify-center gap-1 rounded-forge-md border border-forge-surface-border p-1">
              <span className="px-3 text-forge-1 text-forge-text"><strong className="font-semibold">{selected.label || selected.asset}</strong> · {selected.w.toFixed(2)} × {selected.d.toFixed(2)} × {selected.h.toFixed(2)} m · {selected.rotation}°</span>
              {!readOnly && (
                <>
                  <button type="button" className={`${overlay} metal-silver`} onClick={() => change((s) => rotateObject(s, selected.id, selected.rotation + 90))}>{t("Rotate 90°")}</button>
                  <button type="button" className={`${overlay} metal-silver`} onClick={() => duplicate(selected.id)}>{t("Duplicate")}</button>
                  <button type="button" className={`${overlay} metal-silver !text-forge-risk`} onClick={() => remove(selected.id)}>{t("Delete")}</button>
                </>
              )}
            </div>
          )}
        </EditorFrame>
      )}
    </div>
  );
}
