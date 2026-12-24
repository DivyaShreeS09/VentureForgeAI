import type { CatalogueAsset, FloorFinish, Opening, Room, Scene, SceneObject, Wall } from "../../types/design";
import { useLanguage } from "../../context/LanguageContext";
import { Field, inputClass, quietButton } from "../planning/ui";

const num = (v: string) => (v === "" || Number.isNaN(Number(v)) ? null : Number(v));

function Num({ label, value, onChange, disabled, min, max, step = 0.05 }: {
  label: string; value: number; onChange: (v: number) => void; disabled: boolean; min?: number; max?: number; step?: number;
}) {
  return (
    <Field label={label}>
      <input
        type="number" className={inputClass} disabled={disabled} min={min} max={max} step={step}
        value={Number.isFinite(value) ? Math.round(value * 1000) / 1000 : ""}
        onChange={(e) => { const v = num(e.target.value); if (v !== null) onChange(v); }}
      />
    </Field>
  );
}

const MATERIALS = ["wood", "metal", "plastic", "fabric", "stone", "glass", "paint"] as const;

export function ObjectInspector({ o, readOnly, assets, onChange, onRotate, onReplace }: {
  o: SceneObject;
  assets: CatalogueAsset[];
  onReplace: (asset: CatalogueAsset) => void;
  readOnly: boolean;
  onChange: (change: Partial<SceneObject>) => void;
  onRotate: (deg: number) => void;
}) {
  const { t } = useLanguage();
  return (
    <section aria-label={t("Selected object")} className="space-y-3">
      <Field label={t("Name")}>
        <input className={inputClass} disabled={readOnly} value={o.label} maxLength={80} onChange={(e) => onChange({ label: e.target.value })} />
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Num label={t("X (m)")} value={o.x} disabled={readOnly} onChange={(x) => onChange({ x })} />
        <Num label={t("Z (m)")} value={o.z} disabled={readOnly} onChange={(z) => onChange({ z })} />
        <Num label={t("Width (m)")} value={o.w} disabled={readOnly} min={0.02} max={60} onChange={(w) => onChange({ w })} />
        <Num label={t("Depth (m)")} value={o.d} disabled={readOnly} min={0.02} max={60} onChange={(d) => onChange({ d })} />
        <Num label={t("Height (m)")} value={o.h} disabled={readOnly} min={0.02} max={60} onChange={(h) => onChange({ h })} />
        <Num label={t("Raised by (m)")} value={o.elevation} disabled={readOnly} min={0} max={20} onChange={(elevation) => onChange({ elevation })} />
        <Num label={t("Rotation (°)")} value={o.rotation} disabled={readOnly} min={0} max={359} step={15} onChange={onRotate} />
        <Field label={t("Colour")}>
          <input type="color" aria-label={t("Colour")} className="h-10 w-full rounded-forge-sm border border-forge-text/[.12]" disabled={readOnly} value={o.color} onChange={(e) => onChange({ color: e.target.value })} />
        </Field>
      </div>
      <label className="flex min-h-[44px] items-center gap-2 text-forge-2 text-forge-text-secondary">
        <input type="checkbox" disabled={readOnly} checked={o.recolor} onChange={(e) => onChange({ recolor: e.target.checked })} />
        {t("Use my colour on realistic models")}
      </label>
      {assets.length > 0 && (
        <Field label={t("Replace with")} hint={t("Keeps the place, turn and price; takes the new item's size and look.")}>
          <select
            className={inputClass} disabled={readOnly} value=""
            onChange={(e) => { const next = assets.find((a) => a.id === e.target.value); if (next) onReplace(next); }}
          >
            <option value="">{t("Choose an item…")}</option>
            {assets.filter((a) => a.id !== o.asset).map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
          </select>
        </Field>
      )}
      <Field label={t("Material")}>
        <select className={inputClass} disabled={readOnly} value={o.material} onChange={(e) => onChange({ material: e.target.value as SceneObject["material"] })}>
          {MATERIALS.map((m) => <option key={m} value={m}>{t(m)}</option>)}
        </select>
      </Field>
      <fieldset className="space-y-2 rounded-forge-md border border-forge-text/[.12] p-3">
        <legend className="px-1 text-forge-1 text-forge-text-secondary">{t("Cost of one")}</legend>
        <div className="grid grid-cols-2 gap-2">
          <Field label={t("Amount (₹)")}>
            <input
              type="number" min={0} className={inputClass} disabled={readOnly}
              value={o.cost?.amount ?? ""}
              onChange={(e) => {
                const v = num(e.target.value);
                onChange({ cost: v === null ? null : { amount: Math.max(0, v), source: o.cost?.source ?? "user_entered" } });
              }}
            />
          </Field>
          <Field label={t("Where it comes from")}>
            <select
              className={inputClass} disabled={readOnly || !o.cost} value={o.cost?.source ?? "user_entered"}
              onChange={(e) => o.cost && onChange({ cost: { ...o.cost, source: e.target.value as "user_entered" | "estimate" | "quote" } })}
            >
              <option value="user_entered">{t("My figure")}</option>
              <option value="estimate">{t("My estimate")}</option>
              <option value="quote">{t("A supplier quote")}</option>
            </select>
          </Field>
        </div>
        <Field label={t("Procurement item")} hint={t("Name of the procurement item this is one unit of, so it is not counted twice.")}>
          <input className={inputClass} disabled={readOnly} maxLength={80} value={o.procurement_item ?? ""} onChange={(e) => onChange({ procurement_item: e.target.value || null })} />
        </Field>
      </fieldset>
    </section>
  );
}

const WALLS: Wall[] = ["north", "east", "south", "west"];
const FINISHES: FloorFinish[] = ["plain", "wood", "tile", "concrete", "carpet"];

export function RoomInspector({ scene, readOnly, onRoom, onOpenings }: {
  scene: Scene;
  readOnly: boolean;
  onRoom: (change: Partial<Room>) => void;
  onOpenings: (next: Opening[]) => void;
}) {
  const { t } = useLanguage();
  const r = scene.room;
  const setOpening = (id: string, change: Partial<Opening>) =>
    onOpenings(scene.openings.map((o) => (o.id === id ? { ...o, ...change } : o)));
  const add = (kind: "door" | "window") => {
    let n = 1;
    while (scene.openings.some((o) => o.id === `${kind}_${n}`)) n++;
    onOpenings([...scene.openings, { id: `${kind}_${n}`, kind, wall: "south", offset: Math.min(r.width / 2, 2), width: kind === "door" ? 1 : 1.2, height: kind === "door" ? 2.1 : 1.2, sill: kind === "door" ? 0 : 0.9 }]);
  };
  return (
    <section aria-label={t("Room")} className="space-y-3">
      <div className="grid grid-cols-3 gap-2">
        <Num label={t("Width (m)")} value={r.width} min={1} max={60} disabled={readOnly} onChange={(width) => onRoom({ width })} />
        <Num label={t("Depth (m)")} value={r.depth} min={1} max={60} disabled={readOnly} onChange={(depth) => onRoom({ depth })} />
        <Num label={t("Height (m)")} value={r.height} min={2} max={12} disabled={readOnly} onChange={(height) => onRoom({ height })} />
      </div>
      <div className="grid grid-cols-[1fr_1.7fr_1fr] gap-2">
        <Field label={t("Floor")}><input type="color" aria-label={t("Floor")} className="h-10 w-full" disabled={readOnly} value={r.floor_color} onChange={(e) => onRoom({ floor_color: e.target.value })} /></Field>
        <Field label={t("Floor finish")}>
          <select className={inputClass} disabled={readOnly} value={r.floor_finish ?? "plain"} onChange={(e) => onRoom({ floor_finish: e.target.value as FloorFinish })}>
            {FINISHES.map((f) => <option key={f} value={f}>{t(f)}</option>)}
          </select>
        </Field>
        <Field label={t("Walls")}><input type="color" aria-label={t("Walls")} className="h-10 w-full" disabled={readOnly} value={r.wall_color} onChange={(e) => onRoom({ wall_color: e.target.value })} /></Field>
      </div>
      <h3 className="text-forge-2 text-forge-text">{t("Doors and windows")}</h3>
      <ul className="space-y-2">
        {scene.openings.map((o) => (
          <li key={o.id} className="grid grid-cols-[1fr_1fr_auto] items-end gap-2 border-b border-forge-text/[.08] pb-3 text-forge-1 last:border-0">
            <div className="col-span-3"><Field label={`${t(o.kind)} · ${t("wall")}`}>
              <select className={inputClass} disabled={readOnly} value={o.wall} onChange={(e) => setOpening(o.id, { wall: e.target.value as Wall })}>
                {WALLS.map((w) => <option key={w} value={w}>{t(w)}</option>)}
              </select>
            </Field></div>
            <Num label={t("Position (m)")} value={o.offset} min={0} disabled={readOnly} onChange={(offset) => setOpening(o.id, { offset })} />
            <Num label={t("Width (m)")} value={o.width} min={0.3} disabled={readOnly} onChange={(width) => setOpening(o.id, { width })} />
            {!readOnly && <button type="button" aria-label={`${t("Remove")} ${o.id}`} className="min-h-[44px] px-2 text-forge-risk" onClick={() => onOpenings(scene.openings.filter((q) => q.id !== o.id))}>✕</button>}
          </li>
        ))}
      </ul>
      {!readOnly && (
        <div className="flex gap-2">
          <button type="button" className={quietButton} onClick={() => add("door")}>{t("Add door")}</button>
          <button type="button" className={quietButton} onClick={() => add("window")}>{t("Add window")}</button>
        </div>
      )}
    </section>
  );
}
