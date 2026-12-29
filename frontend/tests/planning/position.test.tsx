import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CheckupPanel } from "../../src/components/planning/CheckupPanel";
import { MoneyBars } from "../../src/components/planning/Position";
import { UnitBreakdown } from "../../src/components/planning/Workings";
import { LanguageProvider, loadTranslations } from "../../src/context/LanguageContext";
import { SERVER_ROWS } from "../../src/context/serverTranslations";
import * as api from "../../src/services/api";
import type { FinanceResult } from "../../src/types/planning";
import { POSITION } from "../testUtils/positionFixture";

vi.mock("../../src/services/api", async (original) => ({
  ...(await original<typeof import("../../src/services/api")>()),
  getCheckup: vi.fn(), getExecution: vi.fn(), saveExecution: vi.fn(), getStartup: vi.fn(), getBlueprint: vi.fn(),
}));
const mocked = vi.mocked(api);
const wrap = (ui: React.ReactElement) => render(<LanguageProvider>{ui}</LanguageProvider>);

beforeEach(() => {
  localStorage.clear();
  vi.clearAllMocks();
  mocked.getCheckup.mockResolvedValue({ position: POSITION, checks: [], note: "" } as never);
  mocked.getStartup.mockResolvedValue({ description: "A café." } as never);
});

describe("Overview", () => {
  it("leads with one next step, the direction and what is still open", async () => {
    const { container } = wrap(<CheckupPanel startupId="s1" canWrite onOpen={vi.fn()} />);
    expect(await screen.findByText("Ask ten people")).toBeInTheDocument();
    expect(screen.getByText(POSITION.direction.title)).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Your path" })).getAllByRole("button")).toHaveLength(5);
    expect(screen.getByRole("img", { name: "Evidence that people want it: Assumed" })).toBeInTheDocument();
    expect(screen.queryByText(/nothing needs attention/i)).toBeNull();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("saves a result only when it says what it tested and what it means, keeping the rest of the plan", async () => {
    mocked.getExecution.mockResolvedValue({ document: { tasks: [{ id: "t1" }], experiments: [], milestones: [], risks: [], feedback: [], decisions: [], actuals: [], pitch: {} } } as never);
    mocked.saveExecution.mockResolvedValue({} as never);
    wrap(<CheckupPanel startupId="s1" canWrite onOpen={vi.fn()} />);
    fireEvent.click(await screen.findByRole("button", { name: "Write down the result" }));
    const save = screen.getByRole("button", { name: "Save the result" });
    fireEvent.change(screen.getByLabelText("What happened? Use numbers."), { target: { value: "Asked 10, 2 paid" } });
    expect(save).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Which question does it answer?"), { target: { value: "payment" } });
    fireEvent.click(screen.getByRole("button", { name: "Supports the idea" }));
    expect(screen.getByText(/only if someone paid/)).toBeInTheDocument();
    fireEvent.click(save);
    await waitFor(() => expect(mocked.saveExecution).toHaveBeenCalled());
    const sent = mocked.saveExecution.mock.calls[0][1];
    expect(sent.tasks).toHaveLength(1);
    expect(sent.experiments[0]).toMatchObject({ tests: "payment", learned: "supports", result: "Asked 10, 2 paid", from_task: "t1", status: "finished" });
  });
});

describe("money", () => {
  it("names unknown funds instead of drawing a shortfall, and shows a confirmed zero as one", () => {
    const capital = { total: 100, one_time_costs: 100, working_capital: 0, emergency_reserve: 0 };
    const { rerender } = wrap(<MoneyBars capital={{ ...capital, available: null, surplus_or_shortfall: null }} />);
    expect(screen.getByText("Funding not yet confirmed")).toBeInTheDocument();
    expect(screen.queryByText(/still to find/)).toBeNull();
    rerender(<LanguageProvider><MoneyBars capital={{ ...capital, available: 0, surplus_or_shortfall: -100 }} /></LanguageProvider>);
    expect(screen.getByText("₹100 still to find")).toBeInTheDocument();
  });

  it("shows every deduction from the price, and the parts add up", () => {
    wrap(<UnitBreakdown result={{ unit_economics: { price_per_unit: 220, variable_cost_per_unit: 78, fee_share: 0.02, fee_per_unit: 4.4, contribution_per_unit: 137.6, contribution_margin: 0.6255 } } as unknown as FinanceResult} />);
    expect(screen.getByText("Payment and other fees (2%)").closest("div")).toHaveTextContent("₹4.4");
    expect(screen.getByText("Left for rent, wages and profit").closest("div")).toHaveTextContent("₹137.6");
  });
});

describe("sentences written by the server", () => {
  it("are shown in the reader's language with the founder's names and figures kept", async () => {
    await loadTranslations();
    localStorage.setItem("ventureforge-language", "ta");
    mocked.getCheckup.mockResolvedValue({ position: { ...POSITION, next: { ...POSITION.next, title: "Write down what “Count visitors” showed" } }, checks: [], note: "" } as never);
    wrap(<CheckupPanel startupId="s1" canWrite onOpen={vi.fn()} />);
    expect(await screen.findByText("“Count visitors” என்ன காட்டியது என்று எழுதுங்கள்")).toBeInTheDocument();
  });

  it("keep the same parts in every language and match what the server writes", () => {
    const parts = (s: string) => [...s.matchAll(/\{\d\}/g)].map((m) => m[0]).sort().join();
    for (const row of SERVER_ROWS) for (const text of row) expect([row[0], parts(text)]).toEqual([row[0], parts(row[0])]);
    // Words the server no longer writes would leave its sentences in English.
    const source = ["analysis/position", "analysis/checkup", "analysis/blueprint", "services/blueprint", "analysis/duties", "services/location", "services/network", "research/relevance"].map((f) => readFileSync(`../backend/app/${f}.py`, "utf-8")).join("\n").replace(/"\s*\n\s*f?"/g, "").replaceAll("{live}", "{}").replace(/\{(?=[a-z_(])[^{}]*\}/g, "{}");
    const missing = SERVER_ROWS.map(([en]) => en).filter((en) => !source.includes(en.replace(/\{\d\}/g, "{}")));
    expect(missing).toEqual([]);
  });
});
