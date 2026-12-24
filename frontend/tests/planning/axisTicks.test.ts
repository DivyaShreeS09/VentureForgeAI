import { expect, it } from "vitest";
import { axisTicks } from "../../src/components/planning/CashChart";

it("covers the data with round steps and always marks zero", () => {
  expect(axisTicks(0, 100000)).toEqual([0, 50000, 100000]);
  const ticks = axisTicks(-32000, 81000);
  expect(ticks).toContain(0);
  expect(ticks[0]).toBeLessThanOrEqual(-32000);
  expect(ticks[ticks.length - 1]).toBeGreaterThanOrEqual(81000);
  expect(axisTicks(0, 0)).toContain(0);
});
