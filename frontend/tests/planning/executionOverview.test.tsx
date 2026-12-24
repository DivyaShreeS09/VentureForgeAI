import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ExecutionOverview } from "../../src/components/execution/ExecutionOverview";
import { LanguageProvider } from "../../src/context/LanguageContext";
import type { ExecutionDoc, ExecutionSummary } from "../../src/types/execution";

const doc = {
  tasks: [{ status: "done" }, { status: "done" }, { status: "blocked" }, { status: "todo" }],
  risks: [{ status: "open" }, { status: "closed" }],
} as unknown as ExecutionDoc;

const summary: ExecutionSummary = {
  this_week: [{ id: "task-3", title: "Sign the lease", due: "2027-01-31", priority: "high" }],
  blocked: [{ id: "task-3", title: "Fit out the shop", waiting_on: ["task-2"] }],
  milestones: [{ id: "m-1", title: "Open the doors", due: null, tasks: 4, done: 2, percent: 50 }],
  risks: [],
  variance: [],
  note: "",
};

describe("ExecutionOverview", () => {
  it("counts the venture's own tasks and risks and shows what is blocked and why", () => {
    render(<LanguageProvider><ExecutionOverview doc={doc} summary={summary} /></LanguageProvider>);
    expect(screen.getByText("2/4")).toBeInTheDocument();
    expect(screen.getByText("Open the doors")).toBeInTheDocument();
    expect(screen.getByText(/2\/4 done · 50%/)).toBeInTheDocument();
    expect(screen.getByText(/waiting on task-2/)).toBeInTheDocument();
    expect(screen.getByText("Sign the lease")).toBeInTheDocument();
  });

  it("says so when there is nothing to show instead of inventing activity", () => {
    const empty = { ...summary, this_week: [], blocked: [], milestones: [] };
    render(<LanguageProvider><ExecutionOverview doc={{ tasks: [], risks: [] } as unknown as ExecutionDoc} summary={empty} /></LanguageProvider>);
    expect(screen.getByText("Nothing due.")).toBeInTheDocument();
    expect(screen.getByText("Nothing is blocked.")).toBeInTheDocument();
    expect(screen.getByText("None yet.")).toBeInTheDocument();
  });
});
