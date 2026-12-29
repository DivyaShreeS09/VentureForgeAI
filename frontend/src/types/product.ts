import type { Issue } from "./design";

export type PartShape = "box" | "cylinder" | "sphere" | "cone" | "tray" | "ring" | "plant";
export type Material = "plastic" | "aluminium" | "steel" | "wood" | "rubber" | "glass" | "fabric" | "ceramic" | "light";
export type Side = "top" | "bottom" | "left" | "right" | "front" | "back" | "inside";
export type Joint = "unspecified" | "fixed" | "screwed" | "glued" | "welded" | "hinged" | "sliding" | "press_fit";
export type Axis = "upright" | "left_right" | "front_back";
export type CostSource = "quote" | "estimate" | "unknown";

export interface Part {
  id: string;
  name: string;
  parent: string | null;
  shape: PartShape;
  size: (string | number)[];
  /** The direction a cylinder's or cone's height runs. */
  axis: Axis;
  /** The parent's face this part is mated to; null places it by `at` alone. */
  side: Side | null;
  /** Where across that face, from -1 to 1 in each direction. */
  slide: number[];
  joint: Joint;
  /** Degrees about x, y and z. */
  rotate: number[];
  at: number[];
  material: Material;
  /** Its finish; without one the material's own colour is shown. */
  color?: string | null;
  quantity: number;
  step: number;
  explode: number[];
  unit_cost: number | null;
  cost_source: CostSource;
  cost_note: string;
  placement_assumed?: boolean;
}
export interface ProductNeed { name: string; why: string; kind: "component" | "check" }
/** Something a design needs before it can work, and whether the design or the purchase list has it. */
export interface DesignNeed { name: string; why: string; state: "modelled" | "on_list" | "missing" | "to_test" }
export interface Product { name: string; parameters: Record<string, number>; parts: Part[]; needs?: ProductNeed[] }
export interface BillLine { name: string; material: string; quantity: number; unit_cost: number | null; source: CostSource; total: number | null; ids: string[] }
export interface ProductBill { lines: BillLine[]; total: number; missing: number; estimated: number }
export interface ProductProposal {
  status: string; kind: string; instruction: string; base_version: number;
  document: Product; applied: string[]; refused: { reason: string }[]; issues: Issue[];
}
export interface ProductView {
  saved: { version: number; created_at: string; summary: string } | null;
  document: Product | null;
  issues: Issue[];
  versions: { version: number; created_at: string; summary: string }[];
  proposal: ProductProposal | null;
  bill?: ProductBill;
  /** What it needs to work, and whether the design or the purchase list has it. */
  needs?: DesignNeed[];
}

export interface ProductFigures { parts: number; materials: Material[]; overall: number[]; total: number; missing_prices: number; problems: number }
export interface ProductVariantTable {
  main: (ProductFigures & { name: string }) | null;
  variants: (ProductFigures & { key: string; version: number })[];
}
