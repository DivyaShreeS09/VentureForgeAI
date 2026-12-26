import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ExecutionOverview } from "../../src/components/execution/ExecutionOverview";
import { TaskBoard } from "../../src/components/execution/TaskBoard";
import { LanguageProvider } from "../../src/context/LanguageContext";
import type { ExecutionDoc, ExecutionSummary } from "../../src/types/execution";

const doc = {
  tasks: [{ status: "done" }, { status: "done" }, { status: "blocked" }, { status: "todo" }],
  risks: [{ status: "open" }, { status: "closed" }],
} as unknown as ExecutionDoc;

const summary: ExecutionSummary = {
  this_week: [{ id: "task-3", title: "Sign the lease", due: "2027-01-31", priority: "high" }],
  blocked: [{ id: "task-3", title: "Fit out the shop", kind: "blocked", reason: "marked blocked" }],
  waiting: [{ id: "task-4", title: "Order beans", kind: "waiting", reason: "waiting for: Fit out the shop" }, { id: "task-5", title: "Print menus", kind: "waiting", reason: "waiting for: Order beans" }],
  milestones: [{ id: "m-1", title: "Open the doors", due: null, tasks: 4, done: 2, percent: 50 }],
  risks: [],
  variance: [],
  note: "",
};

describe("ExecutionOverview", () => {
  it("counts blocked tasks apart from tasks waiting on others", () => {
    render(<LanguageProvider><ExecutionOverview doc={doc} summary={summary} /></LanguageProvider>);
    expect(screen.getByText("2/4")).toBeInTheDocument();
    expect(screen.getByText("Open the doors")).toBeInTheDocument();
    expect(screen.getByText("2/4 done")).toBeInTheDocument();
    expect(screen.getByText("Blocked").nextSibling).toHaveTextContent("1");
    expect(screen.getByText("Waiting on other tasks").nextSibling).toHaveTextContent("2");
    expect(screen.getByText("31 Jan 2027")).toBeInTheDocument();
    expect(screen.getByText("Sign the lease")).toBeInTheDocument();
  });

  it("says so when there is nothing to show instead of inventing activity", () => {
    const empty = { ...summary, this_week: [], blocked: [], waiting: [], milestones: [] };
    render(<LanguageProvider><ExecutionOverview doc={{ tasks: [], risks: [] } as unknown as ExecutionDoc} summary={empty} /></LanguageProvider>);
    expect(screen.getByText("Nothing is due in the next seven days.")).toBeInTheDocument();
    expect(screen.getByText("None yet.")).toBeInTheDocument();
  });
});

describe("TaskBoard", () => {
  const task = (id: string, title: string, more: object) => ({ id, title, status: "todo", priority: "medium", due: null, assignee: "", milestone: null, depends_on: [], evidence: "", ...more });
  const plan = { milestones: [], tasks: [
    task("task-1", "Paint the walls", { depends_on: ["task-3"] }),
    task("task-2", "Order chairs", { due: "2099-02-01" }),
    task("task-3", "Sign the lease", { due: "2020-01-31", priority: "high" }),
  ] } as unknown as ExecutionDoc;

  it("orders cards by date, marks late work, names what a task waits for and hides ids", () => {
    render(<LanguageProvider><TaskBoard doc={plan} readOnly={false} edit={vi.fn()} /></LanguageProvider>);
    const cards = within(screen.getByRole("region", { name: "To do" })).getAllByRole("listitem").map((c) => c.textContent);
    expect(cards[0]).toContain("Overdue: 31 Jan 2020");
    expect(cards[1]).toContain("Order chairs");
    expect(cards[2]).toContain("Waiting for: Sign the lease");
    expect(document.body.textContent).not.toContain("task-3");
  });

  it("picks dependencies by task name", () => {
    const edit = vi.fn();
    render(<LanguageProvider><TaskBoard doc={plan} readOnly={false} edit={edit} /></LanguageProvider>);
    fireEvent.click(screen.getByRole("button", { name: /Order chairs \(medium\)/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Sign the lease" }));
    expect((edit.mock.calls[0][0](plan) as ExecutionDoc).tasks[1].depends_on).toEqual(["task-3"]);
  });
});
