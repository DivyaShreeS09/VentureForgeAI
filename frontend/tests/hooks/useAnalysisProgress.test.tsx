import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAnalysisProgress } from "../../src/hooks/useAnalysisProgress";
import * as api from "../../src/services/api";
import { MockEventSource } from "../testUtils/mockEventSource";
import { makeAnalysis } from "../testUtils/analysisFixture";

describe("useAnalysisProgress", () => {
  beforeEach(() => {
    MockEventSource.reset();
    vi.stubGlobal("EventSource", MockEventSource);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("parses real SSE messages into the analysis state", async () => {
    const { result } = renderHook(() => useAnalysisProgress("a1"));
    const source = MockEventSource.instances[0];

    act(() => {
      source.emit(makeAnalysis({ status: "RUNNING", current_stage: "Reading Your Idea" }));
    });

    await waitFor(() => expect(result.current.analysis?.current_stage).toBe("Reading Your Idea"));
    expect(result.current.connected).toBe(true);
  });

  it("reflects each new real event as it arrives, not just the first", async () => {
    const { result } = renderHook(() => useAnalysisProgress("a1"));
    const source = MockEventSource.instances[0];

    act(() => source.emit(makeAnalysis({ status: "RUNNING", current_stage: "Reading Your Idea" })));
    await waitFor(() => expect(result.current.analysis?.current_stage).toBe("Reading Your Idea"));

    act(() => source.emit(makeAnalysis({ status: "RUNNING", current_stage: "Scoring Your Readiness" })));
    await waitFor(() => expect(result.current.analysis?.current_stage).toBe("Scoring Your Readiness"));
  });

  it("closes the connection once a terminal status arrives", async () => {
    const { result } = renderHook(() => useAnalysisProgress("a1"));
    const source = MockEventSource.instances[0];

    act(() => source.emit(makeAnalysis({ status: "COMPLETED" })));

    await waitFor(() => expect(result.current.analysis?.status).toBe("COMPLETED"));
    expect(source.closed).toBe(true);
  });

  it("does nothing when there is no analysis id yet", () => {
    const { result } = renderHook(() => useAnalysisProgress(null));
    expect(result.current.analysis).toBeNull();
    expect(MockEventSource.instances).toHaveLength(0);
  });

  it("ignores a malformed event instead of crashing", async () => {
    const { result } = renderHook(() => useAnalysisProgress("a1"));
    const source = MockEventSource.instances[0];

    act(() => {
      source.onmessage?.({ data: "not json" });
    });
    act(() => source.emit(makeAnalysis({ status: "RUNNING", current_stage: "Reading Your Idea" })));

    await waitFor(() => expect(result.current.analysis?.current_stage).toBe("Reading Your Idea"));
  });

  it("gives up with a visible pollError after too many consecutive poll failures, instead of retrying forever", async () => {
    vi.useFakeTimers();
    vi.spyOn(api, "getAnalysis").mockRejectedValue(new Error("network down"));
    const { result } = renderHook(() => useAnalysisProgress("a1"));

    // Never emits a real SSE event, so the stale watchdog falls back to polling — every poll tick
    // then fails, and after MAX_CONSECUTIVE_POLL_FAILURES ticks the hook must stop instead of
    // silently retrying on forever, which is exactly the "infinite loading screen" this fix closes.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(8_000 + 5 * 1_500 + 500);
    });

    expect(result.current.pollError).toBe(true);
    expect(result.current.analysis).toBeNull();
  });

  it("gives up once the absolute max-wait ceiling is hit, even if individual polls keep succeeding", async () => {
    vi.useFakeTimers();
    vi.spyOn(api, "getAnalysis").mockResolvedValue(makeAnalysis({ status: "RUNNING" }));
    const { result } = renderHook(() => useAnalysisProgress("a1"));

    // Real SSE events never terminate the run (simulates a genuinely hung backend node) — only
    // the absolute max-wait timeout should end this, never leaving the founder stuck forever.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3 * 60_000 + 1_000);
    });

    expect(result.current.pollError).toBe(true);
  });
});
