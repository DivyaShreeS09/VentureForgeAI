import { describe, expect, it } from "vitest";

import { coveringArea, labelsThatFit, searchRing } from "../../src/components/planning/mapStyle";

describe("offline map helpers", () => {
  it("keeps the earlier of two names that would overlap", () => {
    const at = (name: string, x: number, y: number) => ({ name, x, y });
    expect(labelsThatFit([at("Adyar", 100, 100), at("Gandhinagar", 110, 104), at("Besant Nagar", 100, 130)])).toEqual([
      true,
      false,
      true,
    ]);
  });

  it("draws the search circle at its true size on the ground", () => {
    const ring = searchRing(80.25, 13, 1500);
    expect(ring[0]).toEqual(ring[ring.length - 1]);
    for (const [lon, lat] of ring) {
      const metres = Math.hypot((lon - 80.25) * 111_320 * Math.cos((13 * Math.PI) / 180), (lat - 13) * 111_320);
      expect(Math.abs(metres - 1500)).toBeLessThan(20);
    }
  });

  it("uses an offline area only when every searched point is inside it", () => {
    const chennai = { name: "chennai", bbox: [80.05, 12.8, 80.35, 13.25] } as never;
    expect(coveringArea([chennai], [[80.25, 13.0]])).toBe(chennai);
    expect(coveringArea([chennai], [[80.25, 13.0], [77.6, 12.9]])).toBeUndefined();
  });
});
