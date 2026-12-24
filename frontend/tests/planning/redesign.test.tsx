import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ArchitecturePlan } from "../../src/components/design/ArchitecturePlan";
import { ExecutionTimeline } from "../../src/components/execution/ExecutionTimeline";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { Meter } from "../../src/primitives/Workspace";
import type { ExecutionDoc } from "../../src/types/execution";
import type { SoftwareDoc } from "../../src/types/software";

const wrap = (node: React.ReactNode) => render(<LanguageProvider>{node}</LanguageProvider>);

describe("ExecutionTimeline", () => {
  const doc = {
    milestones: [{ id: "m-1", title: "Open the doors", due: "2027-02-01" }],
    tasks: [
      { id: "task-1", title: "Sign the lease", status: "done", due: "2027-01-10", milestone: "m-1", depends_on: [] },
      { id: "task-2", title: "Fit out the shop", status: "doing", due: "2027-01-25", milestone: "m-1", depends_on: ["task-1", "task-3"] },
      { id: "task-3", title: "Order the espresso machine", status: "todo", due: null, milestone: null, depends_on: [] },
    ],
  } as unknown as ExecutionDoc;

  it("places dated work on one axis and names the unfinished work a task is waiting on", () => {
    wrap(<ExecutionTimeline doc={doc} />);
    expect(screen.getByRole("img", { name: /Open the doors: Sign the lease done 2027-01-10, Fit out the shop doing/ })).toBeInTheDocument();
    expect(screen.getByText(/Fit out the shop → needs Order the espresso machine \(todo\)/)).toBeInTheDocument();
    expect(screen.queryByText(/needs Sign the lease/)).not.toBeInTheDocument();
  });

  it("asks for dates instead of drawing an empty timeline", () => {
    wrap(<ExecutionTimeline doc={{ milestones: [], tasks: [{ id: "t", title: "x", status: "todo", due: null, depends_on: [] }] } as unknown as ExecutionDoc} />);
    expect(screen.getByText(/Give milestones and tasks a due date/)).toBeInTheDocument();
  });
});

describe("Meter", () => {
  it("states every value in words, not only in colour", () => {
    render(<Meter label="Capital" parts={[{ label: "Setup", value: 3, display: "₹3" }, { label: "Reserve", value: 1, display: "₹1" }]} />);
    expect(screen.getByLabelText("Capital")).toHaveTextContent("Setup ₹3");
    expect(screen.getByLabelText("Capital")).toHaveTextContent("Reserve ₹1");
  });
});

describe("ArchitecturePlan", () => {
  const doc: SoftwareDoc = {
    name: "Foodly", platform: "both", start: "s-1",
    screens: [{ id: "s-1", name: "Menu", route: "/menu", components: [] }],
    journeys: [], navigation: { kind: "none", items: [] },
    requirements: [{ id: "req-1", title: "Browse the menu", priority: "must", screens: [] }],
    entities: [], services: [{ id: "service-1", name: "API", kind: "api", tech: "FastAPI", uses: [] }], stack: [],
  };

  it("says when a requirement is not delivered by any screen and records which screen delivers it", () => {
    const change = vi.fn();
    wrap(<ArchitecturePlan doc={doc} readOnly={false} change={change} />);
    expect(screen.getByText("No screen delivers this yet")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Menu"));
    const next = change.mock.calls[0][0](doc) as SoftwareDoc;
    expect(next.requirements[0].screens).toEqual(["s-1"]);
  });

  it("describes the architecture to a screen reader and offers no edits when read-only", () => {
    wrap(<ArchitecturePlan doc={doc} readOnly change={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Architecture" }));
    expect(screen.getByRole("img", { name: /API \(api\)/ })).toBeInTheDocument();
    expect(screen.queryByText("Add a service")).not.toBeInTheDocument();
  });
});
