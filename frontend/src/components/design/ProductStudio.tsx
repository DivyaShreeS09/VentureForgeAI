import { lazy, Suspense, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import type { Issue } from "../../types/design";
import type { Axis, CostSource, Joint, Material, Part, PartShape, Product, ProductBill, ProductView, Side } from "../../types/product";
import { describeError, inputClass, inr, primaryButton, quietButton } from "../planning/ui";
import { begin, commit, redo, undo, type History } from "./history";
import { addPart, billCsv, canReparent, duplicatePart, removePart, updatePart } from "./productEdit";
import { LOOK } from "./productGeometry";
import { ROUND, TAPERED, evaluate, overallSize, positions, sizeOf } from "./productMath";
import type { Tool } from "./ProductViewport";
import { ProductVariants } from "./ProductVariants";
import { EditorFrame } from "./EditorFrame";
import { ProposalBanner } from "./ProposalBanner";
import { IssueList, ProcurementUpdate, Versions } from "./SidePanels";
import { webglAvailable } from "./DesignPanel";
import { Loading, Fold } from "../../primitives/Workspace";
import { Examples, StudioStart } from "./StudioStart";

const ProductViewport = lazy(() => import("./ProductViewport"));

const SHAPES: PartShape[] = ["box", "cylinder", "sphere", "cone", "tray", "ring", "plant"];
const MATERIALS: Material[] = ["plastic", "aluminium", "steel", "wood", "rubber", "glass", "fabric", "ceramic", "light"];
const AXES = ["x", "y", "z"];
const SIDES: Record<Side, string> = { top: "Top", bottom: "Bottom", left: "Left side", right: "Right side", front: "Front", back: "Back", inside: "Inside" };
const JOINTS: Record<Joint, string> = { unspecified: "not stated", fixed: "fixed", screwed: "screwed", glued: "glued", welded: "welded", hinged: "hinged", sliding: "sliding", press_fit: "press fit" };
const NEED_STATE = { modelled: "In the model", on_list: "On the purchase list", missing: "Not in the plan yet", to_test: "To be tested" };
const DIRECTIONS: Record<Axis, string> = { upright: "Upright", left_right: "Lying left to right", front_back: "Lying front to back" };
const options = (names: Record<string, string>, t: (key: string) => string) => Object.entries(names).map(([id, name]) => <option key={id} value={id}>{t(name)}</option>);

function save(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

/* These three size the largest single part, which can be smaller than the whole product. */
const PARAMETER: Record<string, string> = { width: "Widest part", depth: "Deepest part", height: "Tallest part" };

function PartInspector({ part, product, readOnly, onChange }: { part: Part; product: Product; readOnly: boolean; onChange: (c: Partial<Part>) => void }) {
  const { t } = useLanguage();
  const bad = part.size.map((s) => { try { return evaluate(s, product.parameters) <= 0; } catch { return true; } });
  return (
    <div className="space-y-2">
      <label className="block text-forge-1 text-forge-text-secondary">{t("Name")}
        <input className={inputClass} value={part.name} disabled={readOnly} onChange={(e) => onChange({ name: e.target.value || part.name })} />
      </label>
      <div className="grid grid-cols-2 gap-2">
        <label className="text-forge-1 text-forge-text-secondary">{t("Shape")}
          <select className={inputClass} value={part.shape} disabled={readOnly} onChange={(e) => onChange({ shape: e.target.value as PartShape })}>{SHAPES.map((s) => <option key={s} value={s}>{t(s)}</option>)}</select>
        </label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Material")}
          <select className={inputClass} value={part.material} disabled={readOnly} onChange={(e) => onChange({ material: e.target.value as Material })}>{MATERIALS.map((m) => <option key={m} value={m}>{t(m)}</option>)}</select>
        </label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Colour")}
          <input type="color" className={`${inputClass} p-1`} value={part.color ?? LOOK[part.material].color} disabled={readOnly} onChange={(e) => onChange({ color: e.target.value })} />
        </label>
      </div>
      <fieldset className="grid grid-cols-3 gap-2">
        <legend className="text-forge-1 text-forge-text-secondary">{t("Size in mm (a number or a formula such as width - 2 * wall)")}</legend>
        {(TAPERED.includes(part.shape) ? ["top diameter", "bottom diameter", "length"] : ["width", "depth", "height"]).map((label, i) => (
          <label key={label} className="text-forge-1 text-forge-text-secondary">{t(label)}
            <input className={`${inputClass} ${bad[i] ? "border-forge-risk" : ""}`} aria-invalid={bad[i]} value={String(part.size[i])} disabled={readOnly}
              onChange={(e) => { const raw = e.target.value.trim(); const size = [...part.size]; size[i] = raw !== "" && /^-?\d+\.?\d*$/.test(raw) ? Number(raw) : e.target.value; onChange({ size }); }} />
          </label>
        ))}
      </fieldset>
      {ROUND.includes(part.shape) && (
        <label className="block text-forge-1 text-forge-text-secondary">{t("Direction")}
          <select className={inputClass} value={part.axis} disabled={readOnly} onChange={(e) => onChange({ axis: e.target.value as Axis })}>{options(DIRECTIONS, t)}</select>
        </label>
      )}
      {part.parent && (
        <div className="grid grid-cols-2 gap-2">
          <label className="text-forge-1 text-forge-text-secondary">{t("Attached to its parent's")}
            <select className={inputClass} value={part.side ?? ""} disabled={readOnly} onChange={(e) => onChange({ side: (e.target.value || null) as Side | null, at: [0, 0, 0] })}>
              <option value="">{t("Not attached; placed by position")}</option>{options(SIDES, t)}
            </select>
          </label>
          <label className="text-forge-1 text-forge-text-secondary">{t("Joined by")}
            <select className={inputClass} value={part.joint} disabled={readOnly} onChange={(e) => onChange({ joint: e.target.value as Joint })}>{options(JOINTS, t)}</select>
          </label>
          {part.side && ["Across", "Along"].map((label, i) => (
            <label key={label} className="text-forge-1 text-forge-text-secondary">{t(label)}
              <input type="range" min={-1} max={1} step={0.05} value={part.slide[i]} disabled={readOnly} className="min-h-[44px] w-full" onChange={(e) => { const slide = [...part.slide]; slide[i] = Number(e.target.value); onChange({ slide }); }} />
            </label>
          ))}
        </div>
      )}
      <fieldset className="grid grid-cols-3 gap-2">
        <legend className="text-forge-1 text-forge-text-secondary">{t("Turned by (degrees)")}</legend>
        {AXES.map((a, i) => (
          <label key={a} className="text-forge-1 text-forge-text-secondary">{a.toUpperCase()}
            <input type="number" className={inputClass} value={part.rotate[i]} disabled={readOnly} onChange={(e) => { const rotate = [...part.rotate]; rotate[i] = Number(e.target.value) || 0; onChange({ rotate }); }} />
          </label>
        ))}
      </fieldset>
      <fieldset className="grid grid-cols-3 gap-2">
        <legend className="text-forge-1 text-forge-text-secondary">{t(part.side ? "Moved from the attached position (mm)" : "Position in mm, from its parent")}</legend>
        {AXES.map((a, i) => (
          <label key={a} className="text-forge-1 text-forge-text-secondary">{a.toUpperCase()}
            <input type="number" className={inputClass} value={part.at[i]} disabled={readOnly} onChange={(e) => { const at = [...part.at]; at[i] = Number(e.target.value) || 0; onChange({ at }); }} />
          </label>
        ))}
      </fieldset>
      <fieldset className="grid grid-cols-3 gap-2">
        <legend className="text-forge-1 text-forge-text-secondary">{t("Moves apart by (exploded view, mm)")}</legend>
        {AXES.map((a, i) => (
          <label key={a} className="text-forge-1 text-forge-text-secondary">{a.toUpperCase()}
            <input type="number" className={inputClass} value={part.explode[i]} disabled={readOnly} onChange={(e) => { const explode = [...part.explode]; explode[i] = Number(e.target.value) || 0; onChange({ explode }); }} />
          </label>
        ))}
      </fieldset>
      <div className="grid grid-cols-2 gap-2">
        <label className="text-forge-1 text-forge-text-secondary">{t("Quantity")}
          <input type="number" min={1} className={inputClass} value={part.quantity} disabled={readOnly} onChange={(e) => onChange({ quantity: Math.max(1, Math.round(Number(e.target.value)) || 1) })} />
        </label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Assembly step")}
          <input type="number" min={1} className={inputClass} value={part.step} disabled={readOnly} onChange={(e) => onChange({ step: Math.max(1, Math.round(Number(e.target.value)) || 1) })} />
        </label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Unit cost (₹)")}
          <input type="number" min={0} className={inputClass} value={part.unit_cost ?? ""} disabled={readOnly} onChange={(e) => onChange({ unit_cost: e.target.value === "" ? null : Math.max(0, Number(e.target.value)) })} />
        </label>
        <label className="text-forge-1 text-forge-text-secondary">{t("Where the cost came from")}
          <select className={inputClass} value={part.cost_source} disabled={readOnly} onChange={(e) => onChange({ cost_source: e.target.value as CostSource })}>
            <option value="unknown">{t("not stated")}</option><option value="estimate">{t("my estimate")}</option><option value="quote">{t("a supplier quote")}</option>
          </select>
        </label>
      </div>
      <label className="block text-forge-1 text-forge-text-secondary">{t("Cost note")}
        <input className={inputClass} value={part.cost_note} maxLength={200} disabled={readOnly} onChange={(e) => onChange({ cost_note: e.target.value })} />
      </label>
    </div>
  );
}

/** The product side of the design studio: parts, hierarchy, parametric sizes, assembly steps, an
 * exploded view and a bill of materials. It does not check strength, safety or manufacturability. */
export function ProductStudio({ startupId, canWrite, switcher }: { startupId: string; canWrite: boolean; switcher?: ReactNode }) {
  const { t } = useLanguage();
  const [view, setView] = useState<ProductView | null>(null);
  const [history, setHistory] = useState<History<Product> | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [explode, setExplode] = useState(0);
  const [step, setStep] = useState(99);
  const [tool, setTool] = useState<Tool>("translate");
  const [previewing, setPreviewing] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // A variant is its own saved design; while one is open, edits and saves go to it, not the main design.
  const [variantKey, setVariantKey] = useState<string | null>(null);
  const [variant, setVariant] = useState<{ baseline: Product; bill: ProductBill; issues: Issue[] } | null>(null);
  const [tick, setTick] = useState(0);
  const hasWebgl = useMemo(webglAvailable, []);

  const apply = useCallback((next: ProductView) => {
    setView(next);
    setHistory(next.document ? begin(next.document) : null);
    // With nothing saved yet, the suggestion is the only thing to look at.
    setPreviewing(!next.saved && next.proposal?.status === "pending");
    setSelected(null);
    setVariantKey(null);
    setVariant(null);
    setTick((n) => n + 1);
  }, []);
  const load = useCallback(() => api.getProductDesign(startupId).then(apply, (e) => setError(describeError(e))), [startupId, apply]);
  useEffect(() => void load(), [load]);

  const proposal = !variantKey && view?.proposal?.status === "pending" ? view.proposal : null;
  const editable = history?.present ?? null;
  const savedDocument = variant ? variant.baseline : view?.document;
  const dirty = Boolean(editable && JSON.stringify(editable) !== JSON.stringify(savedDocument));
  const product = previewing && proposal ? proposal.document : editable;
  const readOnly = !canWrite || previewing;
  const part = product?.parts.find((p) => p.id === selected) ?? null;
  const maxStep = Math.max(1, ...(product?.parts.map((p) => p.step) ?? [1]));

  const change = (f: (p: Product) => Product) => {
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
  const openVariant = (key: string | null) => run(async () => {
    if (dirty && !window.confirm(t("Discard your unsaved changes?"))) return;
    if (key === null) return void (await load());
    const v = await api.getProductVariant(startupId, key);
    setVariantKey(key);
    setVariant({ baseline: v.document, bill: v.bill, issues: v.issues });
    setHistory(begin(v.document));
    setPreviewing(false);
    setSelected(null);
  });
  const saveEdits = () => run(async () => {
    if (!variantKey) {
      apply(await api.saveProductDesign(startupId, history!.present, "Edited in the studio"));
      return setNotice(t("Design saved."));
    }
    await api.saveProductVariant(startupId, variantKey, history!.present);
    const v = await api.getProductVariant(startupId, variantKey);
    setVariant({ baseline: v.document, bill: v.bill, issues: v.issues });
    setTick((n) => n + 1);
    setNotice(t("Variant saved."));
  });
  const startOver = () => run(async () => {
    await api.startProductDesign(startupId, text);
    setText("");
    await load();
  });
  const ask = () => run(async () => {
    await (view?.document ? api.editProductDesign(startupId, text) : api.startProductDesign(startupId, text));
    setText("");
    await load();
  });
  const exportGlb = async () => {
    const THREE = await import("three");
    const { GLTFExporter } = await import("three/examples/jsm/exporters/GLTFExporter.js");
    const { LOOK, isSolar, radians, shapeOf, solarCells } = await import("./productGeometry");
    const metres = (v: number) => v / 1000;
    const pos = positions(product!);
    const root = new THREE.Group();
    for (const p of product!.parts) {
      const look = LOOK[p.material];
      const material = isSolar(p) ? new THREE.MeshStandardMaterial({ map: solarCells(), roughness: 0.25 })
        : new THREE.MeshStandardMaterial({ ...look, color: p.color ?? look.color, transparent: look.opacity !== undefined });
      const mesh = new THREE.Mesh(shapeOf(p, sizeOf(product!, p).map(metres) as [number, number, number]), material);
      mesh.name = p.name;
      mesh.position.set(...(pos[p.id].map(metres) as [number, number, number]));
      mesh.rotation.set(...radians(p));
      root.add(mesh);
    }
    const buffer = await new GLTFExporter().parseAsync(root, { binary: true });
    const blob = new Blob([buffer as ArrayBuffer], { type: "model/gltf-binary" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${product!.name.replace(/\W+/g, "-")}.glb`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!view) return error ? <p role="alert" className="text-forge-risk">{error}</p> : <Loading />;
  const overall = product ? overallSize(product).map((v) => Math.round(v)) : null;
  const issues = previewing && proposal ? proposal.issues : variant ? variant.issues : view.issues;
  const bill = variant ? variant.bill : view.bill;

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      {error && <p role="alert" className="text-forge-risk">{error}</p>}
      {proposal && (
        <ProposalBanner instruction={proposal.instruction} applied={proposal.applied} refused={proposal.refused} previewing={previewing} dirty={dirty} busy={busy} canWrite={canWrite}
          onPreview={() => setPreviewing((v) => !v)} onApprove={() => run(async () => apply(await api.approveProductProposal(startupId, proposal.base_version)))} onReject={() => run(async () => apply(await api.rejectProductProposal(startupId)))} />
      )}
      {!product ? (
        <>
        <div>{switcher}</div>
        <StudioStart icon="product" title={t("What product do you want to build?")} note={t("Describe it and review the suggested parts. Familiar products come out better than unusual ones, and you can correct every part.")}>
          {canWrite && (
            <div className="flex flex-wrap items-end gap-3">
              <Examples items={["A folding desk lamp with a round base", "A 750 ml steel water bottle", "A two-door kitchen cabinet"]} onPick={setText} />
              <label className="w-full text-forge-1 text-forge-text-secondary">{t("Describe the product")}
                <textarea className={`${inputClass} min-h-[88px]`} value={text} onChange={(e) => setText(e.target.value)} maxLength={1000} />
              </label>
              <button type="button" className={primaryButton} disabled={busy || text.trim().length < 3} onClick={ask}>{busy ? t("Working…") : t("Suggest parts")}</button>
              <button type="button" className={quietButton} disabled={busy} onClick={() => setHistory(begin(addPart({ name: t("My product"), parameters: {}, parts: [] }, null).product))}>{t("Start with one part")}</button>
            </div>
          )}
        </StudioStart>
        </>
      ) : (
        <EditorFrame
          label={t("Product design tools")}
          leftLabel={t("Parts")}
          toolbar={
            <>
              {switcher}
              <button type="button" className={quietButton} disabled={readOnly || !history?.past.length} onClick={() => setHistory((h) => h && undo(h))}>{t("Undo")}</button>
              <button type="button" className={quietButton} disabled={readOnly || !history?.future.length} onClick={() => setHistory((h) => h && redo(h))}>{t("Redo")}</button>
              {canWrite && <button type="button" className={primaryButton} disabled={busy || previewing || !dirty} onClick={saveEdits}>{variantKey ? t("Save variant") : t("Save design")}</button>}
              <span className="text-forge-1 text-forge-text-tertiary" role="status">{notice ?? (previewing ? t("Previewing a suggestion") : dirty ? t("Unsaved changes") : view.saved ? `${t("Saved")} · v${view.saved.version}` : "")}</span>
              {variantKey && <span className="rounded-full bg-forge-accent/20 px-3 py-1 text-forge-1">{t("Editing variant")}: {variantKey.replace(/-/g, " ")}</span>}
            </>
          }
          left={
            <>
              {canWrite && !variantKey && (
                <Fold title={t("Assistant")}>
                  <div className="space-y-2">
                    <label className="block text-forge-1 text-forge-text-secondary">{t("Ask for a change")}
                      <textarea className={`${inputClass} min-h-[88px]`} value={text} onChange={(e) => setText(e.target.value)} maxLength={500} />
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <button type="button" className={primaryButton} disabled={busy || text.trim().length < 3} onClick={ask}>{busy ? t("Working…") : t("Suggest")}</button>
                      <button type="button" className={quietButton} disabled={busy || text.trim().length < 3} onClick={startOver}>{t("Suggest a different product")}</button>
                    </div>
                    <p className="text-forge-1 text-forge-text-tertiary">{t("The assistant proposes edits. Nothing changes until you approve.")}</p>
                  </div>
                </Fold>
              )}
              <Fold open title={t("Parts")}>
                <ul className="space-y-1" aria-label={t("Parts")}>
                  {product.parts.map((p) => {
                    let depth = 0;
                    for (let c = p.parent; c && depth < 20; c = product.parts.find((x) => x.id === c)?.parent ?? null) depth++;
                    return <li key={p.id} style={{ paddingLeft: depth * 16 }}><button type="button" aria-pressed={p.id === selected} onClick={() => setSelected(p.id)} className={`min-h-[44px] w-full rounded-forge-sm px-2 text-left text-forge-2 ${p.id === selected ? "bg-forge-accent/15 text-forge-text" : "text-forge-text-secondary"}`}>{p.name} <span className="text-forge-1 text-forge-text-tertiary">· {t("step")} {p.step}</span></button></li>;
                  })}
                </ul>
              </Fold>
              <Fold open title={t("Variants")}>
                <div>
                  <ProductVariants startupId={startupId} canWrite={canWrite && !busy && !dirty} openKey={variantKey} mainSaved={Boolean(view.saved)} version={tick} onOpen={(k) => void openVariant(k)} onUsed={() => void load()} />
                  {dirty && canWrite && <p className="mt-2 text-forge-1 text-forge-notsure">{t("Save your changes before making or switching variants.")}</p>}
                </div>
              </Fold>
            </>
          }
          right={
            <>
              <Fold open title={part ? t("Selected part") : t("Parameters")}>
                <div className="space-y-2">
                  {part ? (
                    <>
                      <PartInspector part={part} product={product} readOnly={readOnly} onChange={(c) => change((p) => updatePart(p, part.id, c))} />
                      <label className="block text-forge-1 text-forge-text-secondary">{t("Belongs to")}
                        <select className={inputClass} value={part.parent ?? ""} disabled={readOnly} onChange={(e) => canReparent(product, part.id, e.target.value || null) && change((p) => updatePart(p, part.id, { parent: e.target.value || null, placement_assumed: false }))}>
                          <option value="">{t("Nothing (top level)")}</option>
                          {product.parts.filter((o) => o.id !== part.id && canReparent(product, part.id, o.id)).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
                        </select>
                      </label>
                      {!readOnly && (
                        <div className="flex flex-wrap gap-2">
                          <button type="button" className={quietButton} onClick={() => { const r = addPart(product, part.id); change(() => r.product); setSelected(r.id); }}>{t("Add child part")}</button>
                          <button type="button" className={quietButton} onClick={() => { const r = duplicatePart(product, part.id); if (r) { change(() => r.product); setSelected(r.id); } }}>{t("Duplicate")}</button>
                          <button type="button" className={quietButton} onClick={() => { change((p) => removePart(p, part.id)); setSelected(null); }}>{t("Delete")}</button>
                        </div>
                      )}
                      <button type="button" className="min-h-[44px] underline" onClick={() => setSelected(null)}>{t("Done")}</button>
                    </>
                  ) : (
                    <>
                      <p className="text-forge-1 text-forge-text-tertiary">{t("These size single parts; changing one resizes every part that shares it. The size of the whole product is shown under the model.")}</p>
                      {Object.entries(product.parameters).map(([name, value]) => (
                        <label key={name} className="flex items-center justify-between gap-2 text-forge-2">{PARAMETER[name] ? t(PARAMETER[name]) : name} (mm)
                          <input type="number" min={0.1} className={`${inputClass} max-w-[8rem]`} value={value} disabled={readOnly} onChange={(e) => { const v = Number(e.target.value); if (v > 0) change((p) => ({ ...p, parameters: { ...p.parameters, [name]: v } })); }} />
                        </label>
                      ))}
                      {!readOnly && <button type="button" className={quietButton} onClick={() => { const r = addPart(product, null); change(() => r.product); setSelected(r.id); }}>{t("Add part")}</button>}
                    </>
                  )}
                </div>
              </Fold>
              {!!view.needs?.length && !variantKey && (
                <Fold open title={t("What it needs to work")}>
                  <p className="text-forge-1 text-forge-text-tertiary">{t("The model shows shape and size only. These make it work.")}</p>
                  <ul className="space-y-3 text-forge-2">
                    {view.needs.map((n) => (
                      <li key={n.name}>
                        <div className="flex items-baseline justify-between gap-3">
                          <span className="font-medium">{t(n.name)}</span>
                          <span className={`shrink-0 text-forge-1 ${n.state === "missing" ? "text-forge-notsure" : "text-forge-text-secondary"}`}>{t(NEED_STATE[n.state])}</span>
                        </div>
                        {n.why && <p className="text-forge-1 text-forge-text-tertiary">{t(n.why)}</p>}
                      </li>
                    ))}
                  </ul>
                </Fold>
              )}
              <Fold title={t("Bill of materials")}>
                {bill && (
                  <>
                    <div className="overflow-auto"><table className="w-full text-forge-2">
                      <thead><tr className="text-left text-forge-1 text-forge-text-tertiary"><th>{t("Part")}</th><th>{t("Material")}</th><th>{t("Qty")}</th><th>{t("Unit")}</th><th>{t("Source")}</th><th>{t("Total")}</th></tr></thead>
                      <tbody>{bill.lines.map((l, i) => (
                        <tr key={i}><td>{l.name}</td><td>{t(l.material)}</td><td>{l.quantity}</td><td>{l.unit_cost === null ? "—" : inr(l.unit_cost)}</td><td>{l.source === "quote" ? t("quote") : l.source === "estimate" ? t("estimate") : t("not stated")}</td><td>{l.total === null ? t("no price") : inr(l.total)}</td></tr>
                      ))}</tbody>
                    </table></div>
                    <p className="text-forge-text-secondary">{t("Total of priced lines")}: {inr(bill.total)}{bill.missing > 0 && ` · ${bill.missing} ${t("lines have no price")}`}{bill.estimated > 0 && ` · ${bill.estimated} ${t("are estimates, not quotes")}`}</p>
                    <button type="button" className={quietButton} onClick={() => save("bill-of-materials.csv", billCsv(bill.lines), "text/csv")}>{t("Export bill (CSV)")}</button>
                  </>
                )}
                {dirty && <p className="text-forge-1 text-forge-notsure">{t("Shows the saved design. Save to update it.")}</p>}
                {variantKey && <p className="text-forge-1 text-forge-text-tertiary">{t("Procurement uses the main design. Make this variant the main design to price it there.")}</p>}
                {!dirty && !previewing && !variantKey && <ProcurementUpdate startupId={startupId} source="product" scene={Boolean(view.saved)} version={view.saved?.version} canWrite={canWrite && !busy} />}
              </Fold>
              <Fold title={t("History")}>
                <div><Versions versions={view.versions} current={view.saved?.version} disabled={!canWrite || busy || dirty} onRestore={(v) => run(async () => { apply(await api.restoreProductDesign(startupId, v)); setNotice(t("Earlier version restored.")); })} /></div>
              </Fold>
              <Fold title={t("Export")}>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className={quietButton} onClick={() => save(`${product.name.replace(/\W+/g, "-")}.json`, JSON.stringify(product, null, 2), "application/json")}>{t("Export JSON")}</button>
                  <button type="button" className={quietButton} disabled={!hasWebgl} onClick={() => void exportGlb()}>{t("Export 3D (GLB)")}</button>
                </div>
              </Fold>
              <p className="px-1 text-forge-1 text-forge-text-tertiary">{t("This is concept geometry made of simple shapes, not manufacturing-ready CAD. Nothing here checks strength, safety or whether the product can be made.")}</p>
            </>
          }
          footer={<IssueList issues={issues} />}
        >
          <div className="absolute inset-0" data-testid="product-view">
            {hasWebgl ? (
              <Suspense fallback={<p className="p-4 text-forge-text-tertiary">{t("Loading the 3D view…")}</p>}>
                <ProductViewport product={product} selectedId={selected} onSelect={setSelected} explode={explode} upToStep={step} tool={readOnly ? null : tool} onEdit={(id, c) => change((p) => updatePart(p, id, { ...c, placement_assumed: false }))} />
              </Suspense>
            ) : <p className="p-4 text-forge-notsure">{t("This browser cannot draw 3D. The parts list and bill still work.")}</p>}
          </div>
          <div className="metal-bar absolute left-2 top-2 flex max-w-[calc(100%-1rem)] flex-wrap items-center gap-1 rounded-forge-md border border-forge-surface-border p-1">
            {!readOnly && (
              <div role="group" aria-label={t("Handles")} className="flex">
                {([["translate", "Move"], ["rotate", "Turn"], ["scale", "Resize"]] as const).map(([id, name]) => (
                  <button key={id} type="button" aria-pressed={tool === id} onClick={() => setTool(id)} className={`min-h-[36px] rounded-forge-sm px-3 text-forge-1 font-medium ${tool === id ? "metal-gold" : "text-forge-text-secondary hover:text-forge-text"}`}>{t(name)}</button>
                ))}
              </div>
            )}
            <label className="flex items-center gap-2 px-2 text-forge-1 text-forge-text-secondary">{t("Exploded view")}
              <input type="range" min={0} max={1} step={0.05} value={explode} onChange={(e) => setExplode(Number(e.target.value))} aria-valuetext={`${Math.round(explode * 100)}%`} className="min-h-[36px] w-24" />
            </label>
            {maxStep > 1 && (
              <label className="flex items-center gap-2 px-2 text-forge-1 text-forge-text-secondary">{t("Assembly step")} {Math.min(step, maxStep)}/{maxStep}
                <input type="range" min={1} max={maxStep} step={1} value={Math.min(step, maxStep)} onChange={(e) => setStep(Number(e.target.value))} className="min-h-[36px] w-24" />
              </label>
            )}
          </div>
          <p className="metal-bar pointer-events-none absolute bottom-2 left-2 rounded-forge-sm border border-forge-surface-border px-3 py-1 text-forge-1 text-forge-text-secondary">
            {part ? `${part.name}: ${sizeOf(product, part).map((v) => Math.round(v)).join(" × ")} mm` : overall && `${t("Overall size")}: ${overall.join(" × ")} mm (${t("width × depth × height")})`}
          </p>
        </EditorFrame>
      )}
    </div>
  );
}
