import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DesignPanel } from "../../src/components/design/DesignPanel";
import { LanguageProvider } from "../../src/context/LanguageContext";
import * as api from "../../src/services/api";
import type { DesignView, Scene } from "../../src/types/design";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  getDesign: vi.fn(), arrangeDesign: vi.fn(),
  getDesignCatalogue: vi.fn(),
  saveDesign: vi.fn(),
  checkDesign: vi.fn(),
  generateDesign: vi.fn(),
  editDesign: vi.fn(),
  approveDesignProposal: vi.fn(),
  rejectDesignProposal: vi.fn(),
  restoreDesign: vi.fn(),
}));
const mocked = vi.mocked(api);
// jsdom has no WebGL; say so quietly so the studio takes its flat-plan path.
vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);

const SCENE: Scene = {
  room: { width: 6, depth: 5, height: 3, floor_color: "#888888", wall_color: "#eeeeee", floor_finish: "plain" },
  objects: [{
    id: "table_1", asset: "table_2", label: "Window table", x: 2, z: 2, elevation: 0, rotation: 0, w: 0.7, d: 0.7, h: 0.75,
    color: "#9a6b43", material: "wood", cost: null, procurement_item: null, user_edited: false, solid: true, recolor: false,
  }],
  openings: [{ id: "door_1", kind: "door", wall: "south", offset: 1, width: 1, height: 2.1, sill: 0 }],
  zones: [], min_aisle: 0.8, venue: "cafe",
};

const view = (over: Partial<DesignView> = {}): DesignView => ({
  saved: { version: 2, created_at: "2026-12-01T10:00:00Z", summary: "Saved" },
  scene: SCENE, issues: [],
  versions: [{ version: 2, created_at: "2026-12-01T10:00:00Z", summary: "Saved" }],
  proposal: null,
  bill: {
    lines: [{ asset: "table_2", label: "Window table", procurement_item: null, unit_cost: null, source: null, quantity: 1, total: null }],
    priced_total: 0, unpriced: ["Window table"], unlinked: [], quantity_mismatches: [], money_available: null, over_budget: null,
    note: "Nothing here is a market price.",
  },
  ...over,
});

const show = (canWrite = true) =>
  render(<LanguageProvider><DesignPanel startupId="s1" canWrite={canWrite} /></LanguageProvider>);

const selectTable = async () => {
  fireEvent.click(await screen.findByRole("button", { name: /^Window table$/, hidden: true }));
};

beforeEach(() => {
  vi.clearAllMocks();
  mocked.getDesign.mockResolvedValue(view());
  mocked.getDesignCatalogue.mockResolvedValue({
    venues: ["cafe"], note: "Simple shapes.",
    assets: [{ id: "chair", label: "Chair", kind: "seat", w: 0.45, d: 0.45, h: 0.9, elevation: 0, color: "#3d6b8e", material: "fabric" }],
  });
  mocked.checkDesign.mockResolvedValue({ issues: [] });
  mocked.saveDesign.mockResolvedValue({});
});

describe("Design studio", () => {
  it("falls back to the flat plan without WebGL and has no accessibility violations", async () => {
    const { container } = show();
    expect(await screen.findByRole("img", { name: /Floor plan, 6 by 5 metres, 1 objects/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "3D view" })).toBeDisabled();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("moves with the keyboard, undoes, and saves the edited scene", async () => {
    show();
    await selectTable();
    const surface = screen.getByTestId("design-view");
    fireEvent.keyDown(surface, { key: "ArrowRight" });
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    fireEvent.keyDown(surface, { key: "z", ctrlKey: true });
    expect(screen.queryByText("Unsaved changes")).not.toBeInTheDocument();
    fireEvent.keyDown(surface, { key: "ArrowRight" });
    fireEvent.click(screen.getByRole("button", { name: "Save design" }));
    await waitFor(() => expect(mocked.saveDesign).toHaveBeenCalled());
    const saved = mocked.saveDesign.mock.calls[0][1];
    expect(saved.objects[0]).toMatchObject({ x: 2.1, user_edited: true });
  });

  it("adds from the library without overlapping and edits a cost with its source", async () => {
    show();
    fireEvent.click(await screen.findByRole("button", { name: /Add Chair/, hidden: true }));
    expect(screen.getByRole("img", { name: /2 objects/ })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Amount (₹)"), { target: { value: "1500" } });
    fireEvent.click(screen.getByRole("button", { name: "Save design" }));
    await waitFor(() => expect(mocked.saveDesign).toHaveBeenCalled());
    expect(mocked.saveDesign.mock.calls[0][1].objects[1].cost).toEqual({ amount: 1500, source: "user_entered" });
  });

  it("shows a suggestion as a preview and only saves it when approved", async () => {
    const proposed = { ...SCENE, objects: [] };
    mocked.getDesign.mockResolvedValue(view({
      proposal: {
        status: "pending", kind: "edit", instruction: "remove the table", base_version: 2, scene: proposed,
        applied: ["Removed Window table"], refused: [{ message: "a bar does not fit" }], issues: [], notes: null,
      },
    }));
    mocked.approveDesignProposal.mockResolvedValue(view({ scene: proposed }));
    show();
    const box = await screen.findByRole("region", { name: "Suggested change" });
    expect(within(box).getByText("Removed Window table")).toBeInTheDocument();
    expect(within(box).getByText(/a bar does not fit/)).toBeInTheDocument();
    fireEvent.click(within(box).getByRole("button", { name: "Preview" }));
    expect(screen.getByRole("img", { name: /0 objects/ })).toBeInTheDocument();
    expect(mocked.saveDesign).not.toHaveBeenCalled();
    fireEvent.click(within(box).getByRole("button", { name: "Approve and save" }));
    await waitFor(() => expect(mocked.approveDesignProposal).toHaveBeenCalledWith("s1", 2));
  });

  it("blocks approval while the person has unsaved edits", async () => {
    mocked.getDesign.mockResolvedValue(view({
      proposal: {
        status: "pending", kind: "edit", instruction: "x", base_version: 2, scene: SCENE,
        applied: [], refused: [], issues: [], notes: null,
      },
    }));
    show();
    await selectTable();
    fireEvent.keyDown(screen.getByTestId("design-view"), { key: "ArrowDown" });
    expect(screen.getByRole("button", { name: "Approve and save" })).toBeDisabled();
  });

  it("asks the server to arrange the saved room, and not while there are unsaved edits", async () => {
    mocked.arrangeDesign.mockResolvedValue(view());
    show();
    const button = await screen.findByRole("button", { name: "Arrange the room" });
    fireEvent.click(button);
    await waitFor(() => expect(mocked.arrangeDesign).toHaveBeenCalledWith("s1"));
    await selectTable();
    fireEvent.keyDown(screen.getByTestId("design-view"), { key: "ArrowDown" });
    expect(screen.getByRole("button", { name: "Arrange the room" })).toBeDisabled();
  });

  it("gives viewers a read-only studio", async () => {
    show(false);
    await selectTable();
    fireEvent.keyDown(screen.getByTestId("design-view"), { key: "Delete" });
    expect(screen.getByRole("img", { name: /1 objects/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save design" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Ask for a change")).not.toBeInTheDocument();
  });

  it("offers an empty room or a suggestion when nothing is saved", async () => {
    mocked.getDesign.mockResolvedValue(view({ saved: null, scene: null, versions: [], bill: null }));
    show();
    fireEvent.click(await screen.findByRole("button", { name: "Start with an empty room" }));
    await waitFor(() => expect(mocked.saveDesign).toHaveBeenCalled());
    expect(mocked.saveDesign.mock.calls[0][1].openings[0].kind).toBe("door");
  });
});
