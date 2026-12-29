import { useEffect, useRef, useState, type ReactNode } from "react";
import { useLanguage } from "../../context/LanguageContext";
import { Meter } from "../../primitives/Workspace";
import * as api from "../../services/api";
import type { Scene } from "../../types/design";
import type { BlueprintDocument, FinanceResult, Position } from "../../types/planning";
import type { DesignNeed, Product } from "../../types/product";
import type { Screen, SoftwareDoc } from "../../types/software";
import { FloorPlan } from "../design/FloorPlan";
import { ProductDrawing } from "../design/ProductDrawing";
import ProductViewport from "../design/ProductViewport";
import { Safe3D } from "../design/Safe3D";
import { bodySize, overallSize, sizeText } from "../design/productMath";
import { ScreenCanvas, type Device } from "../design/SoftwareCanvas";
import Viewport3D from "../design/Viewport3D";
import { DemandLadder } from "./Position";
import { UnitBreakdown } from "./Workings";
import { inr, shortDate } from "./ui";

/** The venture's saved records the slides draw. Each is absent until it has been saved. */
export interface DeckRecords {
  scene?: Scene;
  software?: SoftwareDoc;
  product?: Product;
  finance?: FinanceResult;
  /** What the saved app or product needs besides what is drawn. */
  softwareNeeds?: DesignNeed[];
  productNeeds?: DesignNeed[];
  /** Sales a month the founder plans. */
  planned?: number | null;
}

/** The first screen of each kind of user, which says most about the app; else its first two. */
function shownScreens({ screens }: SoftwareDoc) {
  const useful = screens.filter((s) => !/sign ?(in|up)|log ?in|^welcome$/i.test(s.name));
  const firsts = useful.filter((s, i) => s.role && useful.findIndex((x) => x.role === s.role) === i);
  return (firsts.length > 1 ? firsts : useful).slice(0, 2);
}

export function useDeckRecords(startupId: string): DeckRecords {
  const [records, setRecords] = useState<DeckRecords>({});
  useEffect(() => {
    let current = true;
    const add = (more: DeckRecords) => current && setRecords((r) => ({ ...r, ...more }));
    const none = () => undefined; // A missing picture is not an error: the slide keeps its words.
    api.getDesign(startupId).then((v) => v.scene && add({ scene: v.scene }), none);
    api.getSoftwareDesign(startupId).then((v) => v.document?.screens.length && add({ software: v.document, softwareNeeds: v.needs }), none);
    api.getProductDesign(startupId).then((v) => v.document?.parts.length && add({ product: v.document, productNeeds: v.needs }), none);
    api.getFinance(startupId).then((v) => v.saved && add({ finance: v.result, planned: v.document.inputs.units_per_month }), none);
    return () => { current = false; };
  }, [startupId]);
  return records;
}

/** Who would pay, as recorded: the first page of the Blueprint names them on screen and on paper.
 * Advice from before the latest changes stays in its own part, where its date is shown. */
export const customersOf = (doc: BlueprintDocument) => doc.sections.flatMap((s) => s.blocks).find((b) => b.title === "Who it is for")?.statements.filter((s) => !s.detail.includes("before your latest changes")).slice(0, 2) ?? [];

/** What the first page still has to say: demand and money have panels of their own. */
export const risksOf = (position: Position) => position.unresolved.filter((x) => !["demand", "money"].includes(x.key));

/** Each saved design by itself, to be pictured one after another. */
export const designsOf = ({ scene, product, software }: DeckRecords): DeckRecords[] => [{ scene }, { product }, { software }].filter((one) => Object.values(one)[0]);

const nothing = () => undefined;
const NO_PROBLEMS = new Set<string>();

/** Draws the saved room or product once, off screen, and hands back a picture of it. It must sit
 * outside the slides: a hidden slide has no size, so nothing would be drawn there. */
export function Still({ scene, product, onImage }: Pick<DeckRecords, "scene" | "product"> & { onImage: (image: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  // Once the picture is taken the 3D scene goes, or it would hold the graphics card for as long as the page is open.
  const [taken, setTaken] = useState(false);
  useEffect(() => {
    setTaken(false);
    const timer = setTimeout(() => {
      const canvas = box.current?.querySelector("canvas");
      // A canvas that was never laid out has no picture in it.
      if (canvas?.clientWidth) onImage(canvas.toDataURL());
      setTaken(true);
    }, scene ? 6000 : 2500);
    return () => clearTimeout(timer);
  }, [scene, product, onImage]);
  if (taken) return null;
  return (
    <div ref={box} aria-hidden="true" className="fixed -left-[10000px] top-0 h-[540px] w-[720px] print:hidden">
      {/* Without 3D there is no still, and the slides keep their floor plan or drawing. */}
      <Safe3D fallback={null}>{scene
        ? <Viewport3D scene={scene} selectedId={null} problems={NO_PROBLEMS} mode="3d" measuring={false} readOnly still onSelect={nothing} onMove={nothing} onReshape={nothing} onHeight={nothing} onOpening={nothing} onMoveEnd={nothing} />
        : product && <ProductViewport product={product} selectedId={null} onSelect={nothing} explode={0} upToStep={99} tool={null} onEdit={nothing} still />}</Safe3D>
    </div>
  );
}

/** What each kind of app is made for, and the scale its screens are pictured at. */
const PLATFORM: Record<SoftwareDoc["platform"], [string, number]> = {
  web: ["Made for a computer", 0.5],
  mobile: ["Made for a phone", 0.55],
  both: ["Made for a computer and a phone", 0.42],
};

/** `whole` draws every chosen screen, for a page that can grow; a slide cannot. `small` fits them
 * into a summary. */
export function DesignPicture({ records, still, whole, small }: { records: DeckRecords; still: string; whole?: boolean; small?: boolean }) {
  const { t } = useLanguage();
  const { scene, software, product } = records;
  if (scene) {
    return (
      <Picture caption={`${t("Saved floor plan")}: ${scene.room.width} × ${scene.room.depth} m`}>
        <FloorPlan scene={scene} selectedId={null} problems={NO_PROBLEMS} readOnly onSelect={nothing} onMove={nothing} onReshape={nothing} onMoveEnd={nothing} />
      </Picture>
    );
  }
  if (software) {
    const shown = shownScreens(software);
    const phones = software.platform === "mobile";
    const [made, zoom] = PLATFORM[software.platform];
    // Phones stand side by side. A computer screen takes the full width, with the same screen on a
    // phone beside it when the app is for both; a slide has the height for one of them.
    const rows: [Screen, Device][][] = phones ? [shown.map((s) => [s, "mobile"])]
      : (whole ? shown : shown.slice(0, 1)).map((s) => (software.platform === "web" ? [[s, "desktop"]] : [[s, "desktop"], [s, "mobile"]]));
    return (
      <Picture caption={`${t("Saved screens")}: ${software.screens.length}. ${t(made)}`}>
        <div className="flex h-full flex-col gap-4 [justify-content:safe_center]" aria-hidden="true" style={{ pointerEvents: "none" }}>
          {rows.map((row) => (
            <div key={row[0]?.[0].id} className="flex break-inside-avoid items-start justify-center gap-3">
              {row.map(([s, device]) => (
                <div key={s.id + device} className={phones ? "w-1/2" : device === "mobile" || small ? "shrink-0" : "min-w-0 flex-1"} style={small ? { zoom: zoom * 0.5, width: phones || device === "mobile" ? undefined : 1080 } : { zoom }}>
                  <ScreenCanvas doc={software} screen={s} device={device} selectedId={null} onSelect={null} go={nothing} />
                </div>
              ))}
            </div>
          ))}
        </div>
      </Picture>
    );
  }
  if (product) {
    const body = bodySize(product);
    return (
      <Picture caption={`${t("Saved product model")}: ${product.name}, ${sizeText(overallSize(product))} mm${body ? `. ${t("Without the parts that stick out")}: ${sizeText(body)} mm` : ""}`}>
        {still ? <img src={still} alt={product.name} className="h-full w-full object-contain" /> : <ProductDrawing product={product} />}
      </Picture>
    );
  }
  return null;
}

const Picture = ({ caption, children }: { caption: string; children: ReactNode }) => (
  <figure className="flex h-full min-h-0 flex-col gap-2">
    <div className="min-h-0 flex-1 overflow-hidden [&>svg]:h-full [&>svg]:w-full">{children}</div>
    <figcaption className="text-forge-1 text-forge-text-tertiary">{caption}</figcaption>
  </figure>
);

/** Labelled bars on one shared scale. */
function Bars({ title, rows, of, plain }: { title: string; of?: number; plain?: boolean; rows: { label: string; value: number; display: string }[] }) {
  const max = of ?? Math.max(1, ...rows.map((r) => r.value));
  return (
    <figure aria-label={title}>
      <figcaption className="text-forge-2 font-semibold text-forge-text first-letter:uppercase">{title}</figcaption>
      {rows.map((r, i) => (
        <div key={r.label} className="mt-2 grid grid-cols-[9.5rem_1fr_auto] items-center gap-2 text-forge-1 text-forge-text-secondary">
          <span>{r.label}</span>
          <span className="h-3 overflow-hidden rounded-full bg-forge-text/[.08]"><span className={`block h-full rounded-full ${i && !plain ? "bg-forge-confirmed" : "bg-forge-accent"}`} style={{ width: `${(Math.max(r.value, 0) / max) * 100}%` }} /></span>
          <span className="tabular-nums text-forge-text">{r.display}</span>
        </div>
      ))}
    </figure>
  );
}

export function MoneyMade({ finance, planned }: { finance: FinanceResult; planned?: number | null }) {
  const { t } = useLanguage();
  const month = finance.steady_month;
  const even = finance.break_even?.units_per_month;
  if (!month) return null;
  const out = month.variable_costs + month.fixed_costs;
  return (
    <div className="space-y-5">
      <UnitBreakdown result={finance} />
      <Bars title={t("A settled month")} rows={[{ label: t("Money in"), value: month.revenue, display: inr(month.revenue) }, { label: t("Money out"), value: out, display: inr(out) }]} />
      {even && planned && <Bars title={t(finance.words?.volume ?? "sales a month")} rows={[{ label: t("Planned"), value: planned, display: planned.toLocaleString("en-IN") }, { label: t("Break-even"), value: even, display: even.toLocaleString("en-IN") }]} />}
      <p className="text-forge-1 text-forge-text-tertiary">{t("Calculated from your saved figures. The planned sales still have to be tested.")}</p>
    </div>
  );
}

/** What the venture needs and has. This states a cost; it asks nobody for anything. */
export function MoneyNeeded({ figures, finance }: { figures: NonNullable<BlueprintDocument["figures"]>; finance?: FinanceResult }) {
  const { t } = useLanguage();
  const { available, total, surplus_or_shortfall: gap } = figures;
  const largest = [...(finance?.cost_lines?.one_time ?? [])].sort((a, b) => b.amount - a.amount).slice(0, 4);
  return (
    <div className="space-y-6">
      <p className="text-forge-6 font-bold text-forge-accent">
        {available === null || gap === null ? t("Funding not yet confirmed") : `${t(figures.provisional ? "Needed so far" : "Capital needed")}: ${inr(total)}`}
      </p>
      <Meter
        label={t("Capital needed")}
        parts={[
          { label: t("Setup (one-time)"), value: figures.one_time_costs, display: inr(figures.one_time_costs) },
          { label: t("Working capital"), value: figures.working_capital, display: inr(figures.working_capital) },
          { label: t("Emergency reserve"), value: figures.emergency_reserve, display: inr(figures.emergency_reserve) },
        ]}
      />
      <div className={largest.length ? "grid gap-10 sm:grid-cols-2 print:grid-cols-2" : ""}>
      <Bars title={t("Needed and available")} rows={[{ label: t("Capital needed"), value: total, display: inr(total) }, ...(available === null ? [] : [{ label: t("Money available"), value: available, display: inr(available) }])]} />
      {largest.length > 0 && <Bars title={t("Largest set-up costs")} plain rows={largest.map((l) => ({ label: l.name, value: l.amount, display: inr(l.amount) }))} />}
      </div>
      {gap !== null && <p className="text-forge-2 font-semibold text-forge-text">{gap < 0 ? `${inr(-gap)} ${t("still to find")}` : t("Covered by the founder's own funds, if the cost figures hold.")}</p>}
    </div>
  );
}

export function Progress({ doc }: { doc: BlueprintDocument }) {
  const { t } = useLanguage();
  if (!doc.tasks.total) return null;
  return (
    <div className="space-y-4">
      <Bars of={100} plain title={`${doc.tasks.done}/${doc.tasks.total} ${t("tasks done")}`} rows={doc.milestones.map((m) => ({ label: m.title, value: m.percent ?? 0, display: `${m.done}/${m.tasks}` }))} />
    </div>
  );
}

/** How far the evidence reaches, and what is on record. */
export function EvidenceSoFar({ position, children }: { position: Position; children?: ReactNode }) {
  const { t } = useLanguage();
  const e = position.evidence;
  const rows: [number, string][] = [[e.tests, "tests with a result"], [e.remarks, "customer remarks"], [e.areas, "areas mapped"], [e.sources, "published sources kept"]];
  return (
    <div className="space-y-6">
      <DemandLadder demand={position.demand} />
      <dl className="grid grid-cols-4 gap-4">
        {rows.map(([n, label]) => <div key={label} className="flex flex-col-reverse"><dt className="text-forge-1 text-forge-text-secondary">{t(label)}</dt><dd className="text-forge-6 font-bold tabular-nums text-forge-text">{n}</dd></div>)}
      </dl>
      {children}
    </div>
  );
}

export function NextMilestones({ doc }: { doc: BlueprintDocument }) {
  const { t } = useLanguage();
  return (
    <ol aria-label={t("Milestones")} className="space-y-6 border-l-2 border-forge-accent/50 pl-5">
      {doc.milestones.slice(0, 4).map((m) => (
        <li key={m.id} className="relative">
          <span aria-hidden="true" className={`absolute -left-[1.72rem] top-1 h-3.5 w-3.5 rounded-full border-2 border-forge-accent ${m.percent === 100 ? "bg-forge-accent" : "bg-forge-canvas"}`} />
          <p className="text-forge-3 font-semibold text-forge-text">{m.title}</p>
          <p className="text-forge-1 text-forge-text-secondary">{m.due ? shortDate(m.due) : t("no date")} · {m.done}/{m.tasks} {t("tasks done")}</p>
        </li>
      ))}
    </ol>
  );
}
