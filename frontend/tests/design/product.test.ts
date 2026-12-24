import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { evaluate, overallSize, positions } from "../../src/components/design/productMath";
import { addPart, billCsv, canReparent, duplicatePart, removePart, updatePart } from "../../src/components/design/productEdit";
import type { Product } from "../../src/types/product";

const empty: Product = { name: "P", parameters: { width: 100, wall: 3 }, parts: [] };

describe("product expressions (same language as the server)", () => {
  it("works out arithmetic over parameters", () => {
    expect(evaluate("width - 2 * wall", empty.parameters)).toBe(94);
    expect(evaluate("(width + 20) / 4", empty.parameters)).toBe(30);
    expect(evaluate(12, {})).toBe(12);
  });
  it.each(["width ** 2", "unknown + 1", "alert(1)", "1 +", "a.b", "1 / 0"])("refuses %s", (bad) => {
    expect(() => evaluate(bad, empty.parameters)).toThrow();
  });
});

describe("product edits", () => {
  it("positions accumulate down the hierarchy and removal re-parents children", () => {
    const a = addPart(empty, null);
    const b = addPart(a.product, a.id);
    let p = updatePart(updatePart(b.product, a.id, { at: [10, 20, 0] }), b.id, { at: [1, 2, 3], side: null });
    expect(positions(p)[b.id]).toEqual([11, 22, 3]);
    p = removePart(p, a.id);
    expect(p.parts[0].parent).toBeNull();
  });
  it("will not move a part under its own descendant, and copies get fresh ids", () => {
    const a = addPart(empty, null);
    const b = addPart(a.product, a.id);
    expect(canReparent(b.product, a.id, b.id)).toBe(false);
    expect(canReparent(b.product, b.id, null)).toBe(true);
    const d = duplicatePart(b.product, b.id)!;
    expect(new Set(d.product.parts.map((x) => x.id)).size).toBe(3);
  });
  it("writes a bill as CSV with quoted cells", () => {
    expect(billCsv([{ name: 'Leg "A"', material: "wood", quantity: 4, unit_cost: null, source: "unknown", total: null }])).toContain('"Leg ""A"""');
  });
});

describe("mated parts (the same sums as the server)", () => {
  // Written by the backend from its own assemblies; see backend/tests/test_design_product.py.
  const cases = JSON.parse(readFileSync("tests/design/product-cases.json", "utf-8")) as { name: string; product: Product; positions: Record<string, number[]>; overall: number[] }[];
  it.each(cases.map((c) => [c.name, c] as const))("%s", (_, c) => {
    const found = positions(c.product);
    for (const [id, expected] of Object.entries(c.positions)) found[id].forEach((v, k) => expect(v).toBeCloseTo(expected[k], 2));
    overallSize(c.product).forEach((v, k) => expect(v).toBeCloseTo(c.overall[k], 2));
  });
  it("a new child part sits on its parent's top", () => {
    const a = addPart({ ...empty, parameters: {} }, null);
    const b = addPart(a.product, a.id);
    expect(positions(b.product)[b.id]).toEqual([0, 50, 0]);
  });
});
