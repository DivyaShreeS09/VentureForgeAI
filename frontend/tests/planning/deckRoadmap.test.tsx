import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PitchDeck } from "../../src/components/planning/PitchDeck";
import { Roadmap, stagesOf } from "../../src/components/planning/Roadmap";
import { LanguageProvider } from "../../src/context/LanguageContext";
import type { ExecutionDoc } from "../../src/types/execution";
import type { BlueprintDocument } from "../../src/types/planning";

describe("Roadmap", () => {
  it("orders milestones by date and tasks by date then priority, and names what a task waits for", () => {
    const plan = {
      milestones: [{ id: "m2", title: "Open", due: "2027-05-01" }, { id: "m1", title: "Trial", due: "2027-02-01" }],
      tasks: [
        { id: "a", title: "Buy ovens", milestone: "m2", priority: "low", status: "todo", due: "", depends_on: ["b"] },
        { id: "b", title: "Get licence", milestone: "m2", priority: "high", status: "todo", due: "", depends_on: [] },
        { id: "c", title: "Ask neighbours", milestone: "", priority: "medium", status: "done", due: "" },
      ],
    } as unknown as ExecutionDoc;
    const stages = stagesOf(plan);
    expect(stages.map((s) => s.title)).toEqual(["Trial", "Open", ""]);
    expect(stages[1].tasks.map((x) => x.title)).toEqual(["Get licence", "Buy ovens"]);
    expect(stages[1].tasks[1].after).toEqual(["Get licence"]);
    render(<LanguageProvider><Roadmap stages={stages} /></LanguageProvider>);
    expect(screen.getByText("After: Get licence")).toBeInTheDocument();
    expect(screen.getByText("Not in a milestone")).toBeInTheDocument();
  });
});

describe("PitchDeck", () => {
  const doc = {
    name: "Canopy Café", description: "A plant café.", kind: "Café", figures: null,
    deck: [{ title: "Problem", lines: [{ text: "no quiet place to work", basis: "user", link: "", detail: "" }] }, { title: "Customers", lines: [] }],
  } as unknown as BlueprintDocument;

  it("steps through filled slides, names the empty ones and prints", () => {
    const onWrite = vi.fn();
    window.print = vi.fn();
    render(<LanguageProvider><PitchDeck doc={doc} introduction="" onBack={vi.fn()} onWrite={onWrite} /></LanguageProvider>);
    expect(screen.getByText("1 / 2")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("2 / 2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
    expect(screen.getByText(/Not in the deck yet: Customers/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Write them in the Launch plan" }));
    expect(onWrite).toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Print or save as PDF" }));
    expect(window.print).toHaveBeenCalled();
  });
});

it("opens Publications from its own address, not the Overview", async () => {
  const { FROM_TAB } = await import("../../src/app/places");
  for (const part of ["location", "publications", "patents", "readiness", "evidence"]) {
    expect(FROM_TAB[part]).toEqual(["research", part]);
  }
});
