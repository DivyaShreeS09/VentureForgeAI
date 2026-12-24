import { expect, it } from "vitest";
import { route, type Point } from "../../src/components/landing/route";

it("passes through every point and never climbs, so scrolling can light it from the top down", () => {
  const points: Point[] = [[500, 0], [620, 300], [420, 520], [600, 1400]];
  const { line, stretches } = route(points);
  expect(line.startsWith("M500 0C")).toBe(true);
  expect(stretches.map((s) => s[0])).toEqual(points.slice(0, -1));
  expect(stretches.map((s) => s[s.length - 1])).toEqual(points.slice(1));
  const heights = stretches.flat().map(([, y]) => y);
  expect(heights).toEqual([...heights].sort((a, b) => a - b));
});
