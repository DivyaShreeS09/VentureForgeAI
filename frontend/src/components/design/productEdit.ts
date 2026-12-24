import type { Part, Product } from "../../types/product";

export function newId(p: Product): string {
  const taken = new Set(p.parts.map((x) => x.id));
  let n = 1;
  while (taken.has(`part-${n}`)) n++;
  return `part-${n}`;
}

export function addPart(p: Product, parent: string | null): { product: Product; id: string } {
  const id = newId(p);
  const part: Part = { id, name: "New part", parent, shape: "box", size: [50, 50, 50], axis: "upright", side: parent ? "top" : null, slide: [0, 0], joint: "unspecified", rotate: [0, 0, 0], at: [0, 0, 0], material: "plastic", quantity: 1, step: 1, explode: [0, 0, 0], unit_cost: null, cost_source: "unknown", cost_note: "" };
  return { product: { ...p, parts: [...p.parts, part] }, id };
}

export const updatePart = (p: Product, id: string, change: Partial<Part>): Product => ({ ...p, parts: p.parts.map((x) => (x.id === id ? { ...x, ...change } : x)) });

export function removePart(p: Product, id: string): Product {
  const gone = p.parts.find((x) => x.id === id);
  return { ...p, parts: p.parts.filter((x) => x.id !== id).map((x) => (x.parent === id ? { ...x, parent: gone?.parent ?? null } : x)) };
}

export function duplicatePart(p: Product, id: string): { product: Product; id: string } | null {
  const src = p.parts.find((x) => x.id === id);
  if (!src) return null;
  const copy = newId(p);
  return { product: { ...p, parts: [...p.parts, { ...src, id: copy, name: `${src.name} copy`, at: [src.at[0] + 20, src.at[1], src.at[2]] }] }, id: copy };
}

/** A parent cannot move under one of its own descendants. */
export function canReparent(p: Product, id: string, parent: string | null): boolean {
  for (let cursor = parent; cursor; cursor = p.parts.find((x) => x.id === cursor)?.parent ?? null) if (cursor === id) return false;
  return true;
}

export function billCsv(rows: { name: string; material: string; quantity: number; unit_cost: number | null; source: string; total: number | null }[]): string {
  const cell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  return [["Part", "Material", "Quantity", "Unit cost", "Cost source", "Total"].map(cell).join(","), ...rows.map((r) => [r.name, r.material, r.quantity, r.unit_cost ?? "", r.source, r.total ?? ""].map(cell).join(","))].join("\n");
}
