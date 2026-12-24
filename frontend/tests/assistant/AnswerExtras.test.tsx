import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AnswerExtras } from "../../src/components/assistant/AnswerExtras";
import { LanguageProvider } from "../../src/context/LanguageContext";
import type { ToolRecord } from "../../src/types/assistant";

const place = { id: "node/1", name: "Corner Bakery", categories: ["Bakery"], address: "3 Lane", source: "OpenStreetMap", distance_m: 1240, osm_url: "https://www.openstreetmap.org/node/1" };
const record = (over: Partial<ToolRecord>): ToolRecord => ({ call_id: "c1", name: "area_evidence", arguments: {}, status: "ok", summary: null, data: null, evidence: [], error: null, ...over });
const area = (over: object) => ({ label: "Ballard Street", competitors: [], beyond: [], profile: { radius_m: 1500, roles: { competitors: { count: 0 } } }, ...over });
const show = (tools: ToolRecord[]) =>
  render(<LanguageProvider><MemoryRouter><AnswerExtras tools={tools} startupId="v1" /></MemoryRouter></LanguageProvider>);

describe("what is shown beside an answer", () => {
  it("lists the places found with their distance, and links to the map", () => {
    show([record({ data: { areas: [area({ competitors: [place], profile: { radius_m: 1500, roles: { competitors: { count: 16 } } } })] } })]);
    expect(screen.getByRole("heading")).toHaveTextContent("16 listed within 1.5 km of Ballard Street");
    expect(screen.getByRole("listitem")).toHaveTextContent(/Corner Bakery.*3 Lane.*OpenStreetMap.*1.2 km/);
    expect(screen.getByRole("link", { name: "Open on the map" })).toHaveAttribute("href", "/ventures/v1/plan?tab=location");
  });
  it("says so when the nearest places are outside the circle", () => {
    show([record({ data: { areas: [area({ beyond: [place] })] } })]);
    expect(screen.getByRole("heading")).toHaveTextContent("Nearest to Ballard Street, outside 1.5 km");
  });
  it("shows nothing for a tool that failed", () => {
    const { container } = show([record({ status: "error", error: "offline" })]);
    expect(container).toBeEmptyDOMElement();
  });
});
