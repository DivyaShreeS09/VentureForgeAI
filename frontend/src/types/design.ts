export type Material = "wood" | "metal" | "plastic" | "fabric" | "stone" | "glass" | "paint";
export type CostSource = "user_entered" | "estimate" | "quote";
export type Wall = "north" | "east" | "south" | "west";

export interface SceneObject {
  id: string;
  asset: string;
  label: string;
  x: number;
  z: number;
  elevation: number;
  /** Degrees clockwise seen from above; 0 faces south. */
  rotation: number;
  w: number;
  d: number;
  h: number;
  color: string;
  material: Material;
  cost: { amount: number; source: CostSource } | null;
  procurement_item: string | null;
  user_edited: boolean;
  solid: boolean;
  /** Draw a realistic model in `color` instead of its own colours. */
  recolor: boolean;
}

export interface Opening {
  id: string;
  kind: "door" | "window";
  wall: Wall;
  offset: number;
  width: number;
  height: number;
  sill: number;
}

export interface Zone {
  id: string;
  name: string;
  x: number;
  z: number;
  w: number;
  d: number;
}

export type FloorFinish = "plain" | "wood" | "tile" | "concrete" | "carpet";

export interface Room {
  width: number;
  depth: number;
  height: number;
  floor_color: string;
  wall_color: string;
  floor_finish: FloorFinish;
}

export interface Scene {
  room: Room;
  objects: SceneObject[];
  openings: Opening[];
  zones: Zone[];
  min_aisle: number;
  venue: string;
}

export interface Issue {
  severity: "error" | "warning";
  code: string;
  message: string;
  ids: string[];
}

export interface CatalogueAsset {
  id: string;
  label: string;
  kind: string;
  w: number;
  d: number;
  h: number;
  elevation: number;
  color: string;
  material: Material;
}

export interface Catalogue {
  venues: string[];
  assets: CatalogueAsset[];
  note: string;
}

export interface VersionInfo {
  version: number;
  created_at: string;
  summary: string;
}

export interface Proposal {
  version?: number;
  status: "pending" | "approved" | "rejected";
  kind: "layout" | "edit";
  instruction: string;
  base_version: number;
  scene: Scene;
  applied: string[];
  refused: { message?: string; reason?: string; operation?: unknown }[];
  issues: Issue[];
  notes: string | null;
}

export interface BillLine {
  asset: string;
  label: string;
  procurement_item: string | null;
  unit_cost: number | null;
  source: string | null;
  quantity: number;
  total: number | null;
}

export interface Bill {
  lines: BillLine[];
  priced_total: number;
  unpriced: string[];
  unlinked: { label: string; quantity: number }[];
  quantity_mismatches: { item: string; in_scene: number; in_procurement: number }[];
  money_available: number | null;
  over_budget: boolean | null;
  note: string;
}

export interface DesignView {
  saved: VersionInfo | null;
  scene: Scene | null;
  issues: Issue[];
  versions: VersionInfo[];
  proposal: Proposal | null;
  bill: Bill | null;
}

export interface Brief {
  venue: string;
  width_m?: number | null;
  depth_m?: number | null;
  area_value?: number | null;
  area_unit?: "sqft" | "sqm" | null;
  seats: number;
  kitchen: boolean;
  min_aisle_m: number;
  include?: string[];
}

export interface ProcurementChange {
  item: string;
  action: "add" | "update" | "unchanged" | "remove";
  scene_quantity: number;
  saved_quantity: number | null;
  unit_price: number | null;
  price_source: string | null;
  missing_price: boolean;
  conflicting_prices: boolean;
}

export interface ProcurementProposal {
  procurement_version: number;
  changes: ProcurementChange[];
  note: string;
}
