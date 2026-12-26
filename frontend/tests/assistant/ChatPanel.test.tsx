import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ChatPanel } from "../../src/components/assistant/ChatPanel";
import { LanguageProvider } from "../../src/context/LanguageContext";
import * as api from "../../src/services/api";
import type { ChatMessage, StreamEvent, ToolRecord } from "../../src/types/assistant";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  getConversation: vi.fn(),
  streamMessage: vi.fn(),
  resumeRun: vi.fn(),
  cancelTurn: vi.fn(),
  decideApproval: vi.fn(),
  listCapabilities: vi.fn(),
}));

const CAPABILITIES = [
  { key: "strategy", title: "Strategy", summary: "Reads your saved idea analysis.", available: true, unavailable_reason: "" },
  { key: "finance", title: "Finance", summary: "Break-even and revenue ranges.", available: true, unavailable_reason: "" },
  { key: "design", title: "Design", summary: "Layouts.", available: false, unavailable_reason: "not built" },
  { key: "network", title: "Network", summary: "People.", available: false, unavailable_reason: "not built" },
];

const message = (over: Partial<ChatMessage>): ChatMessage => ({
  id: "m1",
  seq: 1,
  role: "assistant",
  content: "",
  status: "complete",
  tool_calls: [],
  created_at: "",
  ...over,
});

function detail(messages: ChatMessage[]) {
  return { id: "c1", startup_id: "s1", title: "t", skipped_topics: [], created_at: "", updated_at: "", summary: "", messages };
}

function renderPanel(props: Partial<React.ComponentProps<typeof ChatPanel>> = {}) {
  const onMemoryChanged = vi.fn();
  const onConversationChanged = vi.fn();
  const view = render(
    <LanguageProvider>
      <ChatPanel
        conversationId="c1"
        canWrite
        assistantOnline
        onMemoryChanged={onMemoryChanged}
        onConversationChanged={onConversationChanged}
        {...props}
      />
    </LanguageProvider>,
  );
  return { ...view, onMemoryChanged, onConversationChanged };
}

const send = (text: string) => {
  fireEvent.change(screen.getByLabelText("Message"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
};

describe("ChatPanel", () => {
  beforeEach(() => {
    vi.mocked(api.getConversation).mockReset().mockResolvedValue(detail([]));
    vi.mocked(api.streamMessage).mockReset();
    vi.mocked(api.resumeRun).mockReset();
    vi.mocked(api.cancelTurn).mockReset().mockResolvedValue(undefined);
    vi.mocked(api.decideApproval).mockReset();
    vi.mocked(api.listCapabilities).mockReset().mockResolvedValue(CAPABILITIES);
  });

  it("shows a welcome prompt for an empty conversation", async () => {
    renderPanel();
    expect(await screen.findByText(/I can read what you have saved/)).toBeInTheDocument();
  });

  it("says what it can do today and what is not built, instead of promising more", async () => {
    renderPanel();
    const list = await screen.findByText("I can help with:");
    expect(list).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Strategy/ })).toBeInTheDocument();
    expect(screen.getByText(/Not built yet:/).closest("p")).toHaveTextContent("Design, Network");
  });

  it("still works when the capability list cannot be loaded", async () => {
    vi.mocked(api.listCapabilities).mockRejectedValue(new Error("down"));
    renderPanel();
    expect(await screen.findByText(/I can read what you have saved/)).toBeInTheDocument();
    expect(screen.queryByText("I can help with:")).not.toBeInTheDocument();
  });

  it("shows what the assistant is doing while it has not started writing", async () => {
    let finish: () => void = () => undefined;
    vi.mocked(api.streamMessage).mockImplementation(async (_id, _text, onEvent) => {
      onEvent({ type: "step", name: "understand", status: "done", detail: "1 item(s) remembered", at: "" });
      onEvent({ type: "step", name: "plan", status: "done", detail: "Finance", at: "" });
      await new Promise<void>((resolve) => (finish = resolve));
    });
    renderPanel();
    await screen.findByText(/I can read what you have saved/);
    send("is 3 lakh enough?");
    expect(await screen.findByText("Working on your answer…")).toBeInTheDocument();
    vi.mocked(api.getConversation).mockResolvedValue(detail([]));
    finish();
  });

  it("offers Resume on the last interrupted reply and continues it without a new message", async () => {
    const interrupted = message({
      id: "m2",
      seq: 2,
      status: "error",
      content: "This reply was interrupted when the server restarted. Your message was saved; use Resume to continue it.",
      run: {
        id: "r9",
        status: "interrupted",
        plan: {},
        steps: [{ name: "interrupted", status: "error", detail: "The server stopped", at: "" }],
        notes: [],
        started_at: "",
        finished_at: "",
      },
    });
    vi.mocked(api.getConversation).mockResolvedValue(
      detail([message({ id: "m1", role: "user", content: "What should I do first?" }), interrupted]),
    );
    vi.mocked(api.resumeRun).mockImplementation(async (_c, _r, onEvent) => {
      onEvent({ type: "token", text: "Start with the saved analysis." });
      onEvent({ type: "done", message_id: "m3", status: "complete" });
    });
    renderPanel();
    fireEvent.click(await screen.findByRole("button", { name: "Resume" }));
    await waitFor(() => expect(api.resumeRun).toHaveBeenCalledWith("c1", "r9", expect.any(Function), expect.any(AbortSignal)));
    expect(api.streamMessage).not.toHaveBeenCalled();
  });

  it("offers no Resume to a viewer or on an older message", async () => {
    const run = (id: string) => ({
      id,
      status: "failed" as const,
      plan: {},
      steps: [],
      notes: [],
      started_at: "",
      finished_at: "",
    });
    vi.mocked(api.getConversation).mockResolvedValue(
      detail([
        message({ id: "a", seq: 1, status: "error", content: "old failure", run: run("r1") }),
        message({ id: "b", seq: 2, role: "user", content: "again" }),
        message({ id: "c", seq: 3, status: "error", content: "new failure", run: run("r2") }),
      ]),
    );
    const { unmount } = renderPanel();
    expect(await screen.findAllByRole("button", { name: "Resume" })).toHaveLength(1);
    unmount();
    renderPanel({ canWrite: false });
    await screen.findByText("new failure");
    expect(screen.queryByRole("button", { name: "Resume" })).not.toBeInTheDocument();
  });

  it("keeps checks visible and the plan and steps one click away", async () => {
    vi.mocked(api.getConversation).mockResolvedValue(
      detail([
        message({
          content: "Rent could be about ₹12,000.",
          run: {
            id: "r1",
            status: "completed",
            plan: { capabilities: ["finance"], unavailable: [], tools: [], fallback: false },
            steps: [
              { name: "understand", status: "done", detail: "0 item(s) remembered", at: "" },
              { name: "plan", status: "done", detail: "Finance", at: "" },
              { name: "tool:break_even", status: "done", detail: "About 800 sales", at: "" },
              { name: "validate", status: "flagged", detail: "1 figure(s) could not be traced", at: "" },
            ],
            notes: ["Not from your answers or a calculation: ₹12,000. Treat these as the assistant's own estimates and check them."],
            started_at: "",
            finished_at: null,
          },
        }),
      ]),
    );
    renderPanel();
    expect(await screen.findByText(/Not from your answers or a calculation: ₹12,000/)).toBeVisible();
    const details = screen.getByText("How this was answered").closest("details")!;
    expect(details.open).toBe(false);
    fireEvent.click(screen.getByText("How this was answered"));
    expect(within(details).getByText("Ran Break-even")).toBeInTheDocument();
    expect(within(details).getByText(/Chose what to use/)).toBeInTheDocument();
    expect(within(details).getByText(/1 figure\(s\) could not be traced/)).toBeInTheDocument();
  });

  it("shows a check as soon as it arrives, before the reply has finished", async () => {
    let finish: () => void = () => undefined;
    vi.mocked(api.streamMessage).mockImplementation(async (_id, _text, onEvent) => {
      onEvent({ type: "token", text: "Rent is ₹12,000." });
      onEvent({ type: "note", text: "Not from your answers or a calculation: ₹12,000." });
      await new Promise<void>((resolve) => (finish = resolve));
    });
    renderPanel();
    await screen.findByText(/I can read what you have saved/);
    send("what about rent?");
    expect(await screen.findByText(/Not from your answers or a calculation/)).toBeInTheDocument();
    vi.mocked(api.getConversation).mockResolvedValue(detail([]));
    finish();
  });

  it("shows the user's message at once, streams the reply and refreshes from the server", async () => {
    let finish: () => void = () => undefined;
    vi.mocked(api.streamMessage).mockImplementation(async (_id, _text, onEvent) => {
      onEvent({ type: "memory", facts: [{ key: "budget_inr", value: "300000", provenance: "user_provided", version: 1 }] });
      onEvent({ type: "token", text: "A lean cafe " });
      onEvent({ type: "token", text: "can work." });
      await new Promise<void>((resolve) => (finish = resolve));
    });
    const { onMemoryChanged } = renderPanel();
    await screen.findByText(/I can read what you have saved/);
    send("I have 3 lakh");

    expect(await screen.findByText("I have 3 lakh")).toBeInTheDocument();
    expect(await screen.findByText(/A lean cafe can work\./)).toBeInTheDocument();
    expect(screen.getByText(/Remembered: budget_inr/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stop" })).toBeInTheDocument();
    expect(onMemoryChanged).toHaveBeenCalled();

    vi.mocked(api.getConversation).mockResolvedValue(
      detail([message({ id: "u", seq: 1, role: "user", content: "I have 3 lakh" }), message({ id: "a", seq: 2, content: "A lean cafe can work." })]),
    );
    finish();
    await waitFor(() => expect(screen.getByRole("button", { name: "Send" })).toBeInTheDocument());
    expect(screen.getAllByText("I have 3 lakh")).toHaveLength(1);
  });

  it("renders a calculation with its source, and never raw markup from the model", async () => {
    const tool: ToolRecord = {
      call_id: "t1",
      name: "monthly_revenue_scenario",
      arguments: {},
      status: "ok",
      summary: "Expected Rs.187,000 a month.",
      data: {},
      evidence: ["calculated from the user's inputs"],
      error: null,
    };
    vi.mocked(api.getConversation).mockResolvedValue(
      detail([message({ content: "**Bold** claim <img src=x onerror=alert(1)>\n\n- one\n- two", tool_calls: [tool] })]),
    );
    const { container } = renderPanel();
    expect(await screen.findByText("Revenue scenario")).toBeInTheDocument();
    expect(screen.getByText("Expected Rs.187,000 a month.")).toBeInTheDocument();
    expect(screen.getByText(/Source: calculated from the user's inputs/)).toBeInTheDocument();
    expect(screen.getByText("Bold").tagName).toBe("STRONG");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText(/<img src=x/)).toBeInTheDocument();
  });

  it("asks before a destructive action and only runs it on approval", async () => {
    const pending: ToolRecord = {
      call_id: "t9",
      name: "forget_fact",
      arguments: { key: "idea" },
      status: "needs_approval",
      summary: null,
      data: null,
      evidence: [],
      error: null,
    };
    vi.mocked(api.getConversation).mockResolvedValue(detail([message({ status: "awaiting_approval", tool_calls: [pending] })]));
    vi.mocked(api.decideApproval).mockResolvedValue(message({ id: "x", content: "Removed 'idea'." }));
    const { onMemoryChanged } = renderPanel();
    expect(await screen.findByText(/will not do this unless you approve/)).toBeInTheDocument();
    expect(api.decideApproval).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(api.decideApproval).toHaveBeenCalledWith("c1", "t9", true));
    await waitFor(() => expect(onMemoryChanged).toHaveBeenCalled());
  });

  it("can decline an approval", async () => {
    const pending: ToolRecord = { call_id: "t9", name: "forget_fact", arguments: { key: "idea" }, status: "needs_approval", summary: null, data: null, evidence: [], error: null };
    vi.mocked(api.getConversation).mockResolvedValue(detail([message({ status: "awaiting_approval", tool_calls: [pending] })]));
    vi.mocked(api.decideApproval).mockResolvedValue(message({ id: "x", content: "Okay." }));
    renderPanel();
    fireEvent.click(await screen.findByRole("button", { name: "Decline" }));
    await waitFor(() => expect(api.decideApproval).toHaveBeenCalledWith("c1", "t9", false));
  });

  it("the Stop button asks the server to cancel and keeps what was written", async () => {
    let finish: () => void = () => undefined;
    vi.mocked(api.streamMessage).mockImplementation(async (_i, _t, onEvent) => {
      onEvent({ type: "token", text: "Partial answer" });
      await new Promise<void>((resolve) => (finish = resolve));
    });
    renderPanel();
    await screen.findByText(/I can read what you have saved/);
    send("write a long checklist");
    fireEvent.click(await screen.findByRole("button", { name: "Stop" }));
    expect(api.cancelTurn).toHaveBeenCalledWith("c1");
    vi.mocked(api.getConversation).mockResolvedValue(detail([message({ content: "Partial answer", status: "cancelled" })]));
    finish();
    expect(await screen.findByText("Stopped before finishing.")).toBeInTheDocument();
    expect(screen.getByText("Partial answer")).toBeInTheDocument();
  });

  it("shows the server's honest reason when the model is unavailable", async () => {
    vi.mocked(api.streamMessage).mockImplementation(async (_i, _t, onEvent) => {
      onEvent({ type: "error", code: "model_unavailable", message: "The local model server (Ollama) is not running." } as StreamEvent);
    });
    renderPanel({ assistantOnline: false });
    expect(screen.getByRole("status")).toHaveTextContent(/local model is not running/);
    await screen.findByText(/I can read what you have saved/);
    send("hello");
    expect(await screen.findByRole("alert")).toHaveTextContent("The local model server (Ollama) is not running.");
  });

  it("reports a network failure instead of hanging", async () => {
    vi.mocked(api.streamMessage).mockRejectedValue(new api.ApiError(0, "Could not reach the server. Check that the backend is running."));
    renderPanel();
    await screen.findByText(/I can read what you have saved/);
    send("hello");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not reach the server");
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled(); // the draft was cleared
  });

  it("lets the user skip a question with one click, once one was asked", async () => {
    vi.mocked(api.streamMessage).mockResolvedValue(undefined);
    renderPanel();
    await screen.findByText(/I can read what you have saved/);
    expect(screen.queryByRole("button", { name: "Skip this question" })).toBeNull();
    cleanup();
    vi.mocked(api.getConversation).mockResolvedValue(detail([message({ role: "assistant", content: "Which city?" })]));
    renderPanel();
    fireEvent.click(await screen.findByRole("button", { name: "Skip this question" }));
    await waitFor(() => expect(api.streamMessage).toHaveBeenCalled());
    expect(vi.mocked(api.streamMessage).mock.calls[0][1]).toMatch(/Skip that question/);
  });

  it("Enter sends and Shift+Enter does not", async () => {
    vi.mocked(api.streamMessage).mockResolvedValue(undefined);
    renderPanel();
    const box = await screen.findByLabelText("Message");
    fireEvent.change(box, { target: { value: "line one" } });
    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    expect(api.streamMessage).not.toHaveBeenCalled();
    fireEvent.keyDown(box, { key: "Enter" });
    await waitFor(() => expect(api.streamMessage).toHaveBeenCalledTimes(1));
  });

  it("a viewer can read the conversation but has no composer", async () => {
    vi.mocked(api.getConversation).mockResolvedValue(detail([message({ content: "Earlier answer" })]));
    renderPanel({ canWrite: false });
    expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
    expect(screen.queryByLabelText("Message")).not.toBeInTheDocument();
    expect(screen.getByText(/view-only access/)).toBeInTheDocument();
  });

  it("has no detectable accessibility violations", async () => {
    vi.mocked(api.getConversation).mockResolvedValue(detail([message({ role: "user", content: "hi" }), message({ id: "b", seq: 2, content: "Hello" })]));
    const { container } = renderPanel();
    await screen.findByText("Hello");
    expect(await axe(container)).toHaveNoViolations();
  });
});
