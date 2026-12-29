/** A picture of an app shows the screens it is made for, and a product's size says what it covers. */
import { render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { bodySize, sizeText } from "../../src/components/design/productMath";
import { DesignPicture } from "../../src/components/planning/DeckVisuals";
import { LanguageProvider } from "../../src/context/LanguageContext";
import type { Product } from "../../src/types/product";
import type { SoftwareDoc } from "../../src/types/software";

const one = (id: string, name: string) => ({ id, name, components: [], role: "" });
const app = (platform: SoftwareDoc["platform"]) => ({
  name: "Yard", platform, start: "a", screens: [one("a", "Stock"), one("b", "Orders")], journeys: [],
  navigation: { kind: "none", items: [] }, requirements: [], entities: [], services: [], stack: [],
}) as unknown as SoftwareDoc;
const frames = (platform: SoftwareDoc["platform"], whole: boolean) => {
  render(<LanguageProvider><DesignPicture records={{ software: app(platform) }} still="" whole={whole} /></LanguageProvider>);
  return screen.getAllByTestId("screen-frame").map((f) => f.getAttribute("aria-label"));
};

it.each([
  ["web", true, ["Stock, desktop layout", "Orders, desktop layout"], "Made for a computer"],
  ["web", false, ["Stock, desktop layout"], "Made for a computer"],
  ["mobile", true, ["Stock, mobile layout", "Orders, mobile layout"], "Made for a phone"],
  ["mobile", false, ["Stock, mobile layout", "Orders, mobile layout"], "Made for a phone"],
  ["both", true, ["Stock, desktop layout", "Stock, mobile layout", "Orders, desktop layout", "Orders, mobile layout"], "Made for a computer and a phone"],
  ["both", false, ["Stock, desktop layout", "Stock, mobile layout"], "Made for a computer and a phone"],
] as const)("draws an app for %s (whole page: %s)", (platform, whole, expected, caption) => {
  expect(frames(platform, whole)).toEqual(expected);
  expect(screen.getByText(`Saved screens: 2. ${caption}`)).toBeInTheDocument();
});

it("gives the size of the body when a tap sticks out of it", () => {
  const cases = JSON.parse(readFileSync("tests/design/product-cases.json", "utf-8")) as { name: string; product: Product }[];
  const body = (name: string) => bodySize(cases.find((c) => c.name === name)!.product);
  expect(sizeText(body("filter with a tap")!)).toBe("300 × 300 × 600");
  expect(body("stool")).toBeNull();
});
