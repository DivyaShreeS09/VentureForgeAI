import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PositioningCorrection } from "../../src/components/planning/PositioningCorrection";
import { LanguageProvider } from "../../src/context/LanguageContext";

function mockFetch(handlers: { taxonomy?: () => unknown }) {
  return vi.fn((url: string) => {
    if (typeof url === "string" && url.includes("/taxonomy")) {
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => handlers.taxonomy?.() ?? { taxonomy_version: "v1", domains: [], allowed_secondary_domains: [] },
      });
    }
    return Promise.resolve({ ok: false, status: 404, json: async () => ({ detail: "not found" }) });
  });
}

describe("PositioningCorrection — taxonomy loading", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows a loading state, then populates the dropdown from the live taxonomy endpoint", async () => {
    vi.stubGlobal(
      "fetch",
      mockFetch({
        taxonomy: () => ({
          taxonomy_version: "v1",
          domains: [
            { id: "Payments Infrastructure", label: "Payments Infrastructure", description: "", deployment_sectors: [] },
            { id: "EdTech", label: "EdTech", description: "", deployment_sectors: [] },
          ],
          allowed_secondary_domains: ["Payments Infrastructure", "EdTech"],
        }),
      }),
    );

    render(<LanguageProvider><PositioningCorrection analysisId="a1" currentPrimaryDomain="Payments Infrastructure" onCorrected={vi.fn()} /></LanguageProvider>);
    expect(screen.getByText("Loading…")).toBeInTheDocument();

    await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());
    const select = screen.getByLabelText("Industry") as HTMLSelectElement;
    expect(Array.from(select.options).map((o) => o.value)).toEqual(["Payments Infrastructure", "EdTech"]);
  });

  it("degrades to a minimal fallback list and surfaces an error when the taxonomy fetch fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new TypeError("network down"))),
    );

    render(<LanguageProvider><PositioningCorrection analysisId="a1" currentPrimaryDomain="Payments Infrastructure" onCorrected={vi.fn()} /></LanguageProvider>);
    await waitFor(() => expect(screen.getByText(/full list could not be loaded/)).toBeInTheDocument());
    expect((screen.getByLabelText("Industry") as HTMLSelectElement).options.length).toBeGreaterThan(0);
  });
});
