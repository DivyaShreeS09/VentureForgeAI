import { useEffect, useRef, useState, type ReactNode } from "react";
import { useLanguage } from "../../context/LanguageContext";
import { Meter } from "../../primitives/Workspace";
import * as api from "../../services/api";
import type { Scene } from "../../types/design";
import type { BlueprintDocument, FinanceResult } from "../../types/planning";
import type { Product } from "../../types/product";
import type { SoftwareDoc } from "../../types/software";
import { FloorPlan } from "../design/FloorPlan";
import ProductViewport from "../design/ProductViewport";
import { ScreenCanvas } from "../design/SoftwareCanvas";
import { inr } from "./ui";

/** The venture's saved records the slides draw. Each is absent until it has been saved. */
export interface DeckRecords {
  scene?: Scene;
  software?: SoftwareDoc;
  product?: Product;
  finance?: FinanceResult;
  /** Sales a month the founder plans. */
  planned?: number | null;
}

export function useDeckRecords(startupId: string): DeckRecords {
  const [records, setRecords] = useState<DeckRecords>({});
  useEffect(() => {
    let current = true;
    const add = (more: DeckRecords) => current && setRecords((r) => ({ ...r, ...more }));
    const none = () => undefined; // A missing picture is not an error: the slide keeps its words.
    api.getDesign(startupId).then((v) => v.scene && add({ scene: v.scene }), none);
    api.getSoftwareDesign(startupId).then((v) => v.document && add({ software: v.document }), none);
    api.getProductDesign(startupId).then((v) => v.document && add({ product: v.document }), none);
    api.getFinance(startupId).then((v) => v.saved && add({ finance: v.result, planned: v.document.inputs.units_per_month }), none);
    return () => { current = false; };
  }, [startupId]);
  return records;
}

const nothing = () => undefined;

/** Draws the saved product model once, off screen, and hands back a picture of it. It must sit
 * outside the slides: a hidden slide has no size, so nothing would be drawn there. */
export function ProductStill({ product, onImage }: { product: Product; onImage: (image: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const timer = setTimeout(() => {
      const image = box.current?.querySelector("canvas")?.toDataURL();
      if (image) onImage(image);
    }, 2500);
    return () => clearTimeout(timer);
  }, [product, onImage]);
  return (
    <div ref={box} aria-hidden="true" className="fixed -left-[10000px] top-0 h-[450px] w-[720px] print:hidden">
      <ProductViewport product={product} selectedId={null} onSelect={nothing} explode={0} upToStep={99} tool={null} onEdit={nothing} still />
    </div>
  );
}

export function DesignPicture({ records, still }: { records: DeckRecords; still: string }) {
  const { t } = useLanguage();
  const { scene, software, product } = records;
  if (scene) {
    return (
      <Picture caption={`${t("Saved floor plan")}: ${scene.room.width} × ${scene.room.depth} m`}>
        <FloorPlan scene={scene} selectedId={null} problems={new Set()} readOnly onSelect={nothing} onMove={nothing} onReshape={nothing} onMoveEnd={nothing} />
      </Picture>
    );
  }
  if (software) {
    return (
      <Picture caption={`${t("Saved screens")}: ${software.screens.length}`}>
        <div className="flex justify-center gap-3" aria-hidden="true" style={{ pointerEvents: "none" }}>
          {software.screens.filter((s) => !/sign|log ?in/i.test(s.name)).slice(0, 2).map((s) => (
            <div key={s.id} className="w-1/2 [zoom:0.55]">
              <ScreenCanvas doc={software} screen={s} device="mobile" selectedId={null} onSelect={null} go={nothing} />
            </div>
          ))}
        </div>
      </Picture>
    );
  }
  if (product && still) return <Picture caption={`${t("Saved product model")}: ${product.name}`}><img src={still} alt={product.name} className="h-full w-full object-contain" /></Picture>;
  return null;
}

const Picture = ({ caption, children }: { caption: string; children: ReactNode }) => (
  <figure className="flex min-h-0 flex-col gap-2">
    <div className="min-h-0 flex-1 overflow-hidden [&>svg]:h-full [&>svg]:w-full">{children}</div>
    <figcaption className="text-forge-1 text-forge-text-tertiary">{caption}</figcaption>
  </figure>
);

/** Labelled bars on one shared scale. */
function Bars({ title, rows, of }: { title: string; of?: number; rows: { label: string; value: number; display: string }[] }) {
  const max = of ?? Math.max(1, ...rows.map((r) => r.value));
  return (
    <figure aria-label={title}>
      <figcaption className="text-forge-2 font-semibold text-forge-text">{title}</figcaption>
      {rows.map((r, i) => (
        <div key={r.label} className="mt-2 grid grid-cols-[8rem_1fr_auto] items-center gap-2 text-forge-1 text-forge-text-secondary">
          <span>{r.label}</span>
          <span className="h-3 overflow-hidden rounded-full bg-forge-text/[.08]"><span className={`block h-full rounded-full ${i ? "bg-forge-confirmed" : "bg-forge-accent"}`} style={{ width: `${(Math.max(r.value, 0) / max) * 100}%` }} /></span>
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
    <div className="space-y-6">
      <Bars title={t("A settled month")} rows={[{ label: t("Money in"), value: month.revenue, display: inr(month.revenue) }, { label: t("Money out"), value: out, display: inr(out) }]} />
      {even && planned && <Bars title={t("Sales a month")} rows={[{ label: t("Planned"), value: planned, display: planned.toLocaleString("en-IN") }, { label: t("Break-even"), value: even, display: even.toLocaleString("en-IN") }]} />}
      <p className="text-forge-1 text-forge-text-tertiary">{t("Calculated from your saved figures. The planned sales still have to be tested.")}</p>
    </div>
  );
}

export function MoneyAsked({ figures }: { figures: NonNullable<BlueprintDocument["figures"]> }) {
  const { t } = useLanguage();
  const { available, total, surplus_or_shortfall: gap } = figures;
  return (
    <div className="space-y-6">
      <p className="text-forge-6 font-bold text-forge-accent">
        {available === null || gap === null ? t("Funding not yet confirmed") : gap < 0 ? `${inr(-gap)} ${t("still to find")}` : `${t("Capital needed")}: ${inr(total)}`}
      </p>
      <Meter
        label={t("Capital needed")}
        parts={[
          { label: t("Setup (one-time)"), value: figures.one_time_costs, display: inr(figures.one_time_costs) },
          { label: t("Working capital"), value: figures.working_capital, display: inr(figures.working_capital) },
          { label: t("Emergency reserve"), value: figures.emergency_reserve, display: inr(figures.emergency_reserve) },
        ]}
      />
      <Bars title={t("Needed and available")} rows={[{ label: t("Capital needed"), value: total, display: inr(total) }, ...(available === null ? [] : [{ label: t("Money available"), value: available, display: inr(available) }])]} />
      <p className="text-forge-1 text-forge-text-tertiary">= {t("Calculated")}</p>
    </div>
  );
}

export function Progress({ doc }: { doc: BlueprintDocument }) {
  const { t } = useLanguage();
  if (!doc.tasks.total) return null;
  return (
    <div className="space-y-4">
      <Bars of={100} title={`${doc.tasks.done}/${doc.tasks.total} ${t("tasks done")}`} rows={doc.milestones.map((m) => ({ label: m.title, value: m.percent ?? 0, display: `${m.done}/${m.tasks}` }))} />
    </div>
  );
}
