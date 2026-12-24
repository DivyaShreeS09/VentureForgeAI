import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { axe } from "jest-axe";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LanguageProvider } from "../src/context/LanguageContext";
import { AnalysisStatusPage } from "../src/pages/AnalysisStatusPage";
import * as api from "../src/services/api";
import { MockEventSource } from "./testUtils/mockEventSource";
import { makeAnalysis } from "./testUtils/analysisFixture";

function renderPage(startupId = "startup-1") {
  return render(
    <LanguageProvider><MemoryRouter initialEntries={[`/startups/${startupId}/status`]}>
      <Routes>
        <Route path="/startups/:startupId/status" element={<AnalysisStatusPage />} />
        <Route path="/analyses/:analysisId" element={<p>Reveal (stub)</p>} />
      </Routes>
    </MemoryRouter></LanguageProvider>,
  );
}

/** Same route element, no `key` — React Router reuses the AnalysisStatusPage instance across a
 * param change instead of remounting it, which is exactly the setup that exposed the "stuck on
 * an old analysis" bug: a `useRef` guard that isn't reset on startupId change silently skips
 * starting the new analysis entirely. */
function renderPageWithInAppNavigation(firstStartupId: string) {
  function Harness() {
    const navigate = useNavigate();
    return (
      <>
        <button onClick={() => navigate(`/startups/startup-2/status`)}>go-to-startup-2</button>
        <Routes>
          <Route path="/startups/:startupId/status" element={<AnalysisStatusPage />} />
          <Route path="/analyses/:analysisId" element={<p>Reveal (stub)</p>} />
        </Routes>
      </>
    );
  }
  return render(
    <LanguageProvider><MemoryRouter initialEntries={[`/startups/${firstStartupId}/status`]}>
      <Harness />
    </MemoryRouter></LanguageProvider>,
  );
}

describe("AnalysisStatusPage", () => {
  beforeEach(() => {
    MockEventSource.reset();
    vi.stubGlobal("EventSource", MockEventSource);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  // `analyzeStartup` resolves on its own microtask; the heading renders before that resolves, so
  // a test that returns as soon as the heading appears can let that resolution (and the
  // `EventSource` construction it triggers via `useAnalysisProgress`) land after this test's own
  // `afterEach` has already run `vi.unstubAllGlobals()` — intermittently throwing "EventSource is
  // not defined" under load. Every test that expects the subscription to actually exist waits for
  // it explicitly first, so nothing outstanding leaks past the test boundary.
  async function waitForEventSourceConnected() {
    await vi.waitFor(() => expect(MockEventSource.instances.length).toBeGreaterThan(0));
  }

  it("kicks off analysis immediately and shows the Forging sequence", async () => {
    vi.spyOn(api, "analyzeStartup").mockResolvedValue(makeAnalysis({ id: "a1", status: "RUNNING" }));
    renderPage();
    expect(await screen.findByText(/thinking through your venture/i)).toBeInTheDocument();
    expect(api.analyzeStartup).toHaveBeenCalledWith("startup-1");
    await waitForEventSourceConnected();
  });

  it("navigates to the Reveal the moment the real analysis completes", async () => {
    vi.spyOn(api, "analyzeStartup").mockResolvedValue(makeAnalysis({ id: "a1", status: "RUNNING" }));
    renderPage();
    await screen.findByText(/thinking through your venture/i);
    await waitForEventSourceConnected();

    const source = MockEventSource.instances[0];
    act(() => {
      source.emit(makeAnalysis({ id: "a1", status: "COMPLETED" }));
    });

    expect(await screen.findByText(/reveal \(stub\)/i)).toBeInTheDocument();
  });

  it("shows a retry control when the request itself fails", async () => {
    vi.spyOn(api, "analyzeStartup").mockRejectedValue(new Error("network down"));
    renderPage();
    expect(await screen.findByRole("button", { name: /retry analysis/i })).toBeInTheDocument();
  });

  it("starts a fresh analysis when navigated to a new startupId without an unmount, never showing the old one's progress", async () => {
    vi.spyOn(api, "analyzeStartup").mockImplementation(async (startupId: string) =>
      makeAnalysis({ id: startupId === "startup-1" ? "a1" : "a2", startup_id: startupId, status: "RUNNING" }),
    );
    renderPageWithInAppNavigation("startup-1");
    await screen.findByText(/thinking through your venture/i);
    await waitForEventSourceConnected();
    expect(api.analyzeStartup).toHaveBeenCalledWith("startup-1");
    expect(api.analyzeStartup).toHaveBeenCalledTimes(1);

    // Navigate in-app to a second startup's status route — same route element, same component
    // instance (no remount). Before the fix, the `started` ref stayed `true` from the first
    // analysis and this second call was silently skipped, leaving the page stuck polling (or
    // displaying) startup-1's analysis under startup-2's URL.
    fireEvent.click(screen.getByRole("button", { name: /go-to-startup-2/i }));

    await vi.waitFor(() => expect(api.analyzeStartup).toHaveBeenCalledWith("startup-2"));
    expect(api.analyzeStartup).toHaveBeenCalledTimes(2);
  });

  it("has no accessibility violations", async () => {
    vi.spyOn(api, "analyzeStartup").mockResolvedValue(makeAnalysis({ id: "a1", status: "RUNNING" }));
    const { container } = renderPage();
    await screen.findByText(/thinking through your venture/i);
    await waitForEventSourceConnected();
    expect(await axe(container)).toHaveNoViolations();
  });
});
