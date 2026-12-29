import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { AssistantPage } from "../../src/pages/AssistantPage";
import * as api from "../../src/services/api";
import type { ConversationSummary, VentureSummary } from "../../src/types/assistant";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  listVentures: vi.fn(),
  listMemory: vi.fn(),
  listMemoryChanges: vi.fn(),
  listConversations: vi.fn(),
  createConversation: vi.fn(),
  getConversation: vi.fn(),
  deleteConversation: vi.fn(),
  getAssistantStatus: vi.fn(),
  getPreferences: vi.fn(),
  setPreferences: vi.fn(),
  listMembers: vi.fn(),
  listCapabilities: vi.fn(),
}));

const conversation = (id: string, title = "Cafe near a college"): ConversationSummary => ({
  id,
  startup_id: "s1",
  title,
  skipped_topics: [],
  created_at: "",
  updated_at: "",
});

function setup(access: VentureSummary["access"], conversations: ConversationSummary[] = [conversation("c1")], online = true, change = () => {}) {
  vi.mocked(api.listVentures).mockResolvedValue([{ id: "s1", name: "Campus Cafe", created_at: "", access }]);
  vi.mocked(api.listMemoryChanges).mockResolvedValue([]);
  vi.mocked(api.listMemory).mockResolvedValue([
    { id: "f1", key: "city", kind: "fact", value: "Chennai", provenance: "user_provided", source: null, quote: "in Chennai", version: 1, is_current: true, created_at: "" },
  ]);
  vi.mocked(api.listConversations).mockResolvedValue(conversations);
  vi.mocked(api.createConversation).mockResolvedValue(conversation("c-new", "New conversation"));
  vi.mocked(api.getConversation).mockImplementation(async (id: string) => ({ ...conversation(id), summary: "", messages: [] }));
  vi.mocked(api.deleteConversation).mockResolvedValue(undefined);
  vi.mocked(api.getAssistantStatus).mockResolvedValue({ available: online, model: "qwen3:8b" } as never);
  vi.mocked(api.getPreferences).mockResolvedValue({});
  vi.mocked(api.setPreferences).mockResolvedValue({} as never);
  vi.mocked(api.listMembers).mockResolvedValue([]);
  vi.mocked(api.listCapabilities).mockResolvedValue([]);
  change();
  return render(
    <LanguageProvider>
      <MemoryRouter initialEntries={["/ventures/s1/assistant"]}>
        <Routes>
          <Route path="/ventures/:startupId/assistant" element={<AssistantPage />} />
        </Routes>
      </MemoryRouter>
    </LanguageProvider>,
  );
}

describe("AssistantPage", () => {
  beforeEach(() => vi.clearAllMocks());

  it("opens the newest conversation and shows the venture's memory beside it", async () => {
    setup("owner");
    expect(await screen.findByRole("heading", { name: "Campus Cafe" })).toBeInTheDocument();
    await waitFor(() => expect(api.getConversation).toHaveBeenCalledWith("c1"));
    expect(await screen.findByText("Chennai")).toBeInTheDocument();
    expect(await screen.findByText("Ready")).toBeInTheDocument();
    expect(api.createConversation).not.toHaveBeenCalled();
  });

  it("starts a conversation when an editor opens a venture that has none", async () => {
    setup("editor", []);
    await waitFor(() => expect(api.createConversation).toHaveBeenCalledWith("s1"));
    await waitFor(() => expect(api.getConversation).toHaveBeenCalledWith("c-new"));
  });

  it("a viewer gets memory but no conversation is created for them", async () => {
    setup("viewer", []);
    expect(await screen.findByText(/view-only access to this venture/)).toBeInTheDocument();
    expect(api.createConversation).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "New conversation" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Share" })).not.toBeInTheDocument();
    expect(await screen.findByText("Chennai")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  });

  it("only the owner sees the Share tab", async () => {
    setup("owner");
    await screen.findByRole("heading", { name: "Campus Cafe" });
    const tabs = screen.getAllByRole("tab", { name: "Share" });
    fireEvent.click(tabs[0]);
    await waitFor(() => expect(api.listMembers).toHaveBeenCalledWith("s1"));
  });

  it("says when the venture does not exist or is not shared, without revealing which", async () => {
    vi.mocked(api.listVentures).mockResolvedValue([]);
    render(
      <LanguageProvider>
        <MemoryRouter initialEntries={["/ventures/other/assistant"]}>
          <Routes>
            <Route path="/ventures/:startupId/assistant" element={<AssistantPage />} />
          </Routes>
        </MemoryRouter>
      </LanguageProvider>,
    );
    expect(await screen.findByText("Venture not found")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("may not exist, or it has not been shared with you");
    expect(api.listMemory).not.toHaveBeenCalled();
    expect(api.createConversation).not.toHaveBeenCalled();
  });

  it("shows the model as offline and lets the person check again", async () => {
    setup("owner", [conversation("c1")], false);
    expect(await screen.findByText("Local model offline")).toBeInTheDocument();
    vi.mocked(api.getAssistantStatus).mockResolvedValue({ available: true, model: "qwen3:8b" } as never);
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    expect(await screen.findByText("Ready")).toBeInTheDocument();
  });

  it("says that the model is switched off, not that an allowance ran out", async () => {
    setup("owner", [conversation("c1")], false, () => vi.mocked(api.getAssistantStatus).mockResolvedValue({ available: false, model: "", reason: "off" } as never));
    expect(await screen.findByText("AI switched off")).toBeInTheDocument();
    expect(await screen.findByText(/switched off on this site/)).toBeInTheDocument();
    expect(screen.queryByText(/allowance/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Check again" })).toBeNull();
  });

  it("marks answers given before the records were saved again", async () => {
    const said = (id: string, at: string) => ({ id, seq: 1, role: "assistant", status: "complete", tool_calls: [], content: `Answer ${id}`, created_at: at });
    setup("owner", undefined, true, () => vi.mocked(api.getConversation).mockResolvedValue({
      ...conversation("c1"), summary: "", records_changed_at: "2026-12-20T00:00:00Z",
      messages: [said("old", "2026-12-19T00:00:00Z"), said("new", "2026-12-21T00:00:00Z")],
    } as never));
    const note = await screen.findByText(/may be out of date/);
    expect(screen.getByText("Answer old").compareDocumentPosition(note) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(note.compareDocumentPosition(screen.getByText("Answer new")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("saves reply-length preference", async () => {
    setup("owner");
    await screen.findByRole("heading", { name: "Campus Cafe" });
    fireEvent.change(screen.getByLabelText("Replies"), { target: { value: "detailed" } });
    await waitFor(() => expect(api.setPreferences).toHaveBeenCalledWith({ length: "detailed" }));
  });

  it("deletes the active conversation and falls back to the next one", async () => {
    setup("owner", [conversation("c1", "First"), conversation("c2", "Second")]);
    await screen.findByRole("heading", { name: "Campus Cafe" });
    vi.mocked(api.listConversations).mockResolvedValue([conversation("c2", "Second")]);
    fireEvent.click(screen.getByRole("button", { name: "Delete conversation" }));
    await waitFor(() => expect(api.deleteConversation).toHaveBeenCalledWith("c1"));
    await waitFor(() => expect(api.getConversation).toHaveBeenCalledWith("c2"));
  });

  it("has no detectable accessibility violations", async () => {
    const { container } = setup("owner");
    await screen.findByText("Ready");
    await screen.findByText("Chennai");
    expect(await axe(container)).toHaveNoViolations();
    expect(within(container).getAllByRole("tablist").length).toBeGreaterThan(0);
  });
});
