import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryPanel } from "../../src/components/assistant/MemoryPanel";
import { SharePanel } from "../../src/components/assistant/SharePanel";
import { LanguageProvider } from "../../src/context/LanguageContext";
import * as api from "../../src/services/api";
import type { Fact, Member, MemoryChange } from "../../src/types/assistant";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  saveMemory: vi.fn(),
  confirmMemory: vi.fn(),
  deleteMemory: vi.fn(),
  memoryHistory: vi.fn(),
  applyMemoryChange: vi.fn(),
  dismissMemoryChange: vi.fn(),
  restoreMemory: vi.fn(),
  listMembers: vi.fn(),
  shareVenture: vi.fn(),
  revokeMember: vi.fn(),
}));

const fact = (over: Partial<Fact>): Fact => ({
  id: "f1",
  key: "budget_inr",
  kind: "fact",
  value: "300000",
  provenance: "user_provided",
  source: null,
  quote: "I have 3 lakh",
  version: 1,
  is_current: true,
  created_at: "2026-01-01T00:00:00Z",
  ...over,
});

const FACTS = [
  fact({}),
  fact({ id: "f2", key: "rent_inr", value: "40000", provenance: "assumption", quote: null }),
  fact({ id: "f3", key: "break_even_units", value: "120", provenance: "calculated", quote: null, source: "calculated from the user's inputs" }),
];

const CHANGE: MemoryChange = {
  id: "c1",
  key: "idea",
  proposed_value: "run a tutoring centre",
  current_value: "open a cafe",
  current_version: 1,
  quote: "run a tutoring centre",
  status: "pending",
  created_at: "2026-01-01T00:00:00Z",
};

function renderMemory(canWrite = true, facts = FACTS, changes: MemoryChange[] = []) {
  const onChanged = vi.fn();
  const view = render(
    <LanguageProvider>
      <MemoryPanel startupId="s1" facts={facts} changes={changes} canWrite={canWrite} onChanged={onChanged} />
    </LanguageProvider>,
  );
  return { ...view, onChanged };
}

describe("MemoryPanel", () => {
  beforeEach(() => {
    for (const fn of [api.saveMemory, api.confirmMemory, api.deleteMemory, api.memoryHistory]) vi.mocked(fn).mockReset();
  });

  it("keeps what the user said apart from assumptions and calculations", () => {
    renderMemory();
    const told = screen.getByRole("region", { name: "What you told me" });
    const unverified = screen.getByRole("region", { name: "Not verified yet" });
    const calculated = screen.getByRole("region", { name: "Calculated or retrieved" });
    expect(within(told).getByText("budget (₹)")).toBeInTheDocument();
    expect(within(told).getByText(/“I have 3 lakh”/)).toBeInTheDocument();
    expect(within(unverified).getByText("rent (₹)")).toBeInTheDocument();
    expect(within(unverified).getByText("Assumption, not verified")).toBeInTheDocument();
    expect(within(calculated).getByText(/Source: calculated from the user's inputs/)).toBeInTheDocument();
    expect(within(told).queryByText("rent (₹)")).not.toBeInTheDocument();
  });

  it("shows a held change with both values and lets an editor apply or keep", async () => {
    vi.mocked(api.applyMemoryChange).mockResolvedValue(fact({ key: "idea", value: "run a tutoring centre" }));
    vi.mocked(api.dismissMemoryChange).mockResolvedValue(undefined);
    const { onChanged } = renderMemory(true, FACTS, [CHANGE]);
    const held = screen.getByRole("region", { name: "Needs your confirmation" });
    expect(within(held).getByText(/Current: open a cafe/)).toBeInTheDocument();
    expect(within(held).getByText(/Suggested: run a tutoring centre/)).toBeInTheDocument();
    fireEvent.click(within(held).getByRole("button", { name: /Apply change: idea/ }));
    await waitFor(() => expect(api.applyMemoryChange).toHaveBeenCalledWith("s1", "c1"));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    fireEvent.click(within(held).getByRole("button", { name: /Keep current: idea/ }));
    await waitFor(() => expect(api.dismissMemoryChange).toHaveBeenCalledWith("s1", "c1"));
  });

  it("shows a viewer the held change without the buttons to decide it", () => {
    renderMemory(false, FACTS, [CHANGE]);
    const held = screen.getByRole("region", { name: "Needs your confirmation" });
    expect(within(held).queryByRole("button")).not.toBeInTheDocument();
  });

  it("restores an earlier version from the history", async () => {
    vi.mocked(api.memoryHistory).mockResolvedValue([
      fact({ id: "v2", version: 2, value: "450000", is_current: true }),
      fact({ id: "v1", version: 1, value: "300000", is_current: false }),
    ]);
    vi.mocked(api.restoreMemory).mockResolvedValue(fact({ version: 3, value: "300000" }));
    renderMemory(true, [FACTS[0]]);
    fireEvent.click(screen.getByRole("button", { name: "History" }));
    await screen.findByText(/v1: 300000/);
    expect(screen.getAllByRole("button", { name: /Restore/ })).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Restore v1" }));
    await waitFor(() => expect(api.restoreMemory).toHaveBeenCalledWith("s1", "budget_inr", 1));
  });

  it("explains an empty memory instead of showing blank groups", () => {
    renderMemory(true, []);
    expect(screen.getByText(/Nothing is remembered yet/)).toBeInTheDocument();
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
  });

  it("saves a corrected value and tells the parent to refresh", async () => {
    vi.mocked(api.saveMemory).mockResolvedValue(fact({ value: "450000", version: 2, provenance: "confirmed" }));
    const { onChanged } = renderMemory();
    const row = screen.getByText("budget (₹)").closest("li")!;
    fireEvent.click(within(row).getByRole("button", { name: "Edit" }));
    const box = within(row).getByLabelText(/New value for/);
    expect(within(row).getByRole("button", { name: "Save" })).toBeDisabled(); // unchanged
    fireEvent.change(box, { target: { value: "450000" } });
    fireEvent.click(within(row).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(api.saveMemory).toHaveBeenCalledWith("s1", "budget_inr", "450000"));
    expect(onChanged).toHaveBeenCalled();
  });

  it("lets the user confirm an assumption, which is not offered for confirmed facts", async () => {
    vi.mocked(api.confirmMemory).mockResolvedValue(fact({ provenance: "confirmed" }));
    const { onChanged } = renderMemory(true, [FACTS[1], fact({ id: "f9", key: "city", value: "Chennai", provenance: "confirmed", quote: null })]);
    expect(screen.getAllByRole("button", { name: "Confirm" })).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await waitFor(() => expect(api.confirmMemory).toHaveBeenCalledWith("s1", "rent_inr"));
    expect(onChanged).toHaveBeenCalled();
  });

  it("requires a second click before deleting, and can back out", async () => {
    vi.mocked(api.deleteMemory).mockResolvedValue(undefined);
    renderMemory(true, [FACTS[0]]);
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(api.deleteMemory).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Keep" }));
    expect(screen.getByRole("button", { name: "Delete" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, delete" }));
    await waitFor(() => expect(api.deleteMemory).toHaveBeenCalledWith("s1", "budget_inr"));
  });

  it("shows earlier versions on request", async () => {
    vi.mocked(api.memoryHistory).mockResolvedValue([fact({ id: "old", value: "250000", version: 1 }), fact({ id: "new", value: "300000", version: 2 })]);
    renderMemory(true, [fact({ version: 2 })]);
    fireEvent.click(screen.getByRole("button", { name: "History" }));
    expect(await screen.findByText(/v1: 250000/)).toBeInTheDocument();
    expect(screen.getByText(/v2: 300000/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Hide history" }));
    expect(screen.queryByText(/v1: 250000/)).not.toBeInTheDocument();
  });

  it("shows the server's reason when a change is refused", async () => {
    vi.mocked(api.confirmMemory).mockRejectedValue(new api.ApiError(403, "You have view-only access."));
    renderMemory(true, [FACTS[1]]);
    fireEvent.click(screen.getByRole("button", { name: "Confirm" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You have view-only access.");
  });

  it("adds a fact from the form", async () => {
    vi.mocked(api.saveMemory).mockResolvedValue(fact({ key: "rent" }));
    const { onChanged } = renderMemory(true, []);
    const submit = screen.getByRole("button", { name: "Remember this" });
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Topic/), { target: { value: "rent" } });
    fireEvent.change(screen.getByLabelText(/What to remember/), { target: { value: "₹40,000 a month" } });
    fireEvent.click(submit);
    await waitFor(() => expect(api.saveMemory).toHaveBeenCalledWith("s1", "rent", "₹40,000 a month"));
    expect(onChanged).toHaveBeenCalled();
  });

  it("is read-only for a viewer: facts and history only", () => {
    renderMemory(false);
    expect(screen.getAllByRole("button", { name: "History" }).length).toBeGreaterThan(0);
    for (const name of ["Edit", "Confirm", "Delete", "Remember this"]) {
      expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
    }
  });

  it("has no detectable accessibility violations", async () => {
    const { container } = renderMemory();
    expect(await axe(container)).toHaveNoViolations();
  });
});

const MEMBERS: Member[] = [
  { user_id: "u2", email: "mentor@example.com", display_name: "Maya", primary_role: "mentor", access: "viewer", created_at: "" },
];

describe("SharePanel", () => {
  beforeEach(() => {
    vi.mocked(api.listMembers).mockReset().mockResolvedValue(MEMBERS);
    vi.mocked(api.shareVenture).mockReset().mockResolvedValue(undefined as never);
    vi.mocked(api.revokeMember).mockReset().mockResolvedValue(undefined);
  });

  const renderShare = () =>
    render(
      <LanguageProvider>
        <SharePanel startupId="s1" />
      </LanguageProvider>,
    );

  it("lists who has access and says so when nobody does", async () => {
    vi.mocked(api.listMembers).mockResolvedValueOnce([]);
    const { unmount } = renderShare();
    expect(await screen.findByText("Only you can open this venture.")).toBeInTheDocument();
    unmount();
    renderShare();
    expect(await screen.findByText("Maya")).toBeInTheDocument();
    expect(screen.getByText("mentor@example.com")).toBeInTheDocument();
  });

  it("shares by email with the chosen access level", async () => {
    renderShare();
    await screen.findByText("Maya");
    fireEvent.change(screen.getByLabelText("Their email"), { target: { value: " cofounder@example.com " } });
    fireEvent.change(screen.getByLabelText("Access"), { target: { value: "editor" } });
    fireEvent.click(screen.getByRole("button", { name: "Share" }));
    await waitFor(() => expect(api.shareVenture).toHaveBeenCalledWith("s1", "cofounder@example.com", "editor"));
    expect(await screen.findByRole("status")).toHaveTextContent("Access saved.");
  });

  it("changes a member's access and revokes it", async () => {
    renderShare();
    const select = await screen.findByLabelText(/Access for Maya/);
    fireEvent.change(select, { target: { value: "editor" } });
    await waitFor(() => expect(api.shareVenture).toHaveBeenCalledWith("s1", "mentor@example.com", "editor"));
    fireEvent.click(screen.getByRole("button", { name: /Remove access for Maya/ }));
    await waitFor(() => expect(api.revokeMember).toHaveBeenCalledWith("s1", "u2"));
    expect(await screen.findByText("Access removed.")).toBeInTheDocument();
  });

  it("shows the server's reason when the person has no account", async () => {
    vi.mocked(api.shareVenture).mockRejectedValue(new api.ApiError(404, "No account with that email."));
    renderShare();
    await screen.findByText("Maya");
    fireEvent.change(screen.getByLabelText("Their email"), { target: { value: "nobody@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Share" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("No account with that email.");
  });
});
