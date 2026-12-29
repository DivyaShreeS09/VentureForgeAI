import { fireEvent, render, screen, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Assessment } from "../../src/components/planning/Assessment";
import { Blueprint, toMarkdown } from "../../src/components/planning/Blueprint";
import { LanguageProvider } from "../../src/context/LanguageContext";
import * as api from "../../src/services/api";
import type { BlueprintView, Statement } from "../../src/types/planning";
import { makeAnalysis } from "../testUtils/analysisFixture";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  getBlueprint: vi.fn(), saveBlueprint: vi.fn(), getBlueprintVersion: vi.fn(), updateStartup: vi.fn(), getTaxonomy: vi.fn(),
}));
const mocked = vi.mocked(api);
const say = (text: string, basis: Statement["basis"], link = "", detail = ""): Statement => ({ text, basis, link, detail });

const VIEW: BlueprintView = {
  document: {
    name: "Canopy Café", description: "A plant-filled café.", kind: "Café", stage: "validating the idea",
    figures: { total: 2088756, one_time_costs: 1375500, working_capital: 556256, emergency_reserve: 157000, available: 2000000, surplus_or_shortfall: -88756, break_even_units: 1141 },
    tasks: { done: 1, total: 8 },
    milestones: [{ id: "m1", title: "Open", due: "2027-03-21", tasks: 2, done: 1, percent: 50 }],
    sections: [
      { id: "worth", title: "Why it may be worth pursuing", blocks: [{ title: "Possible advantages", tab: "assessment", empty: "Run the first assessment.", statements: ["a", "b", "c", "d", "e", "f"].map((x) => say(`Reason ${x}`, "suggestion")) }] },
      { id: "support", title: "What supports it", blocks: [
        { title: "Published sources", tab: "research", empty: "Keep a publication.", statements: [say("Biophilic cafés", "source", "https://doi.org/10.1/x", "2024")] },
        { title: "Your files", tab: "evidence", empty: "Attach quotes.", statements: [] },
      ] },
      { id: "next", title: "What happens next", blocks: [{ title: "Do next", tab: "launch", empty: "", statements: [say("Interview", "user"), say("Try a stall", "suggestion")] }] },
    ],
  },
  basis: { suggestion: 7, source: 1, user: 1 }, introduction: "", assessment_id: "a1",
  versions: [{ version: 2, created_at: "2026-12-20T00:00:00Z", summary: "Saved" }], changed: true,
};
/** The page without the print document, which repeats its words and which only paper shows. */
const onScreen = async () => within(await screen.findByRole("article"));
const show = (canWrite = true, onOpen = vi.fn()) => ({ onOpen, ...render(<LanguageProvider><MemoryRouter><Blueprint startupId="s1" canWrite={canWrite} onOpen={onOpen} /></MemoryRouter></LanguageProvider>) });

beforeEach(() => {
  vi.clearAllMocks();
  mocked.getBlueprint.mockResolvedValue(VIEW);
});

describe("Blueprint", () => {
  it("shows the same figures as the records, and where each statement comes from", async () => {
    const { container, onOpen } = show();
    expect(await screen.findByText("₹20,88,756")).toBeInTheDocument();
    expect(screen.getByText("Still to find").parentElement).toHaveTextContent("₹88,756");
    expect(screen.getByRole("link", { name: "Biophilic cafés" })).toHaveAttribute("href", "https://doi.org/10.1/x");
    expect(within(screen.getByRole("region", { name: "Still missing" })).getByText("Attach quotes.")).toBeInTheDocument();
    const next = within(document.getElementById("blueprint-next")!);
    expect(next.getByText("You said this")).toBeInTheDocument();
    expect(next.getByText("Suggestion")).toBeInTheDocument();
    fireEvent.click(next.getByRole("button", { name: "Open" }));
    expect(onOpen).toHaveBeenCalledWith("launch");
    expect(await axe(container)).toHaveNoViolations();
  });

  it("opens with the customers, the risks and the next step, and names the version it saves over", async () => {
    const position = {
      direction: { key: "test", title: "Test whether people will pay", reasons: [], changes_if: "A paid test." },
      demand: { status: "untested", title: "Nothing recorded", does_not_show: "", found: [] },
      money: { status: "short", text: "₹88,756 is still to find." },
      next: { title: "Ask ten walkers to order", why: "", done_when: "Ten answers are recorded", tab: "launch" },
      then: [], alternatives: [], unresolved: [{ key: "risk", text: "The lease is not signed.", detail: "", tab: "launch", critical: false }],
    } as unknown as NonNullable<BlueprintView["document"]["position"]>;
    const who = { id: "building", title: "What you are building", blocks: [{ title: "Who it is for", tab: "answers", empty: "", statements: [say("Office workers nearby", "user")] }] };
    mocked.getBlueprint.mockResolvedValue({ ...VIEW, document: { ...VIEW.document, position, sections: [who, ...VIEW.document.sections] } });
    mocked.saveBlueprint.mockResolvedValue(VIEW);
    show();
    const first = within(await screen.findByRole("region", { name: "Summary" }));
    for (const said of ["Office workers nearby", "The lease is not signed.", "₹88,756 is still to find."]) expect(first.getByText(said, { exact: false })).toBeInTheDocument();
    expect(first.getByText(/Ask ten walkers to order/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await vi.waitFor(() => expect(mocked.saveBlueprint).toHaveBeenCalledWith("s1", "", expect.any(String), 2));
  });

  it("opens an old version read-only and comes back", async () => {
    mocked.getBlueprintVersion.mockResolvedValue({ document: { ...VIEW.document, name: "Old name" }, basis: {}, introduction: "", version: 2, created_at: "2026-12-20T00:00:00Z" });
    show();
    fireEvent.click(await screen.findByText("Earlier versions"));
    fireEvent.click(screen.getByRole("button", { name: "Read" }));
    expect(await (await onScreen()).findByRole("heading", { name: "Old name" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).toBeNull();
    // Its warnings were true then; they are not today's.
    expect(screen.getByText(/Your records have changed since/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Back to the current Blueprint" }));
    expect((await onScreen()).getByRole("heading", { name: "Canopy Café" })).toBeInTheDocument();
  });

  it("saves an introduction without touching an unchanged idea, and gives a viewer no edit buttons", async () => {
    mocked.saveBlueprint.mockResolvedValue({ ...VIEW, introduction: "For my bank" });
    const { unmount } = show();
    fireEvent.click(await screen.findByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText(/Introduction for your readers/), { target: { value: "For my bank" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByRole("button", { name: "Edit" });
    expect((await onScreen()).getByText("For my bank")).toBeInTheDocument();
    expect(mocked.updateStartup).not.toHaveBeenCalled();
    unmount();
    show(false);
    await screen.findByText("₹20,88,756");
    expect(screen.queryByRole("button", { name: "Edit" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Save this version" })).toBeNull();
  });

  it("exports every statement with its origin", () => {
    const text = toMarkdown(VIEW.document, "Hello", (x) => x);
    expect(text).toContain("- Reason f (Suggestion)");
    expect(text).toContain("Capital needed: ₹20,88,756");
    expect(text).toContain("https://doi.org/10.1/x");
  });
});

describe("Assessment", () => {
  it("offers a way on when an analysis did not finish", () => {
    const again = vi.fn();
    render(<LanguageProvider><MemoryRouter><Assessment analysis={makeAnalysis({ status: "FAILED", error_message: "The model stopped." })} name="Nova" onRunAgain={again} /></MemoryRouter></LanguageProvider>);
    expect(screen.getByRole("alert")).toHaveTextContent("The model stopped.");
    fireEvent.click(screen.getByRole("button", { name: "Run it again" }));
    expect(again).toHaveBeenCalled();
    expect(screen.getByRole("link", { name: "Open your venture" })).toHaveAttribute("href", "/ventures/s1/plan".replace("s1", makeAnalysis().startup_id));
  });
});
