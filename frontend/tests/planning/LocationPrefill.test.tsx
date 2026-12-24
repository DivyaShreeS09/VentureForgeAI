import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { LocationPanel } from "../../src/components/planning/LocationPanel";
import { LanguageProvider } from "../../src/context/LanguageContext";
import * as api from "../../src/services/api";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  listPlaceCategories: vi.fn(),
  listSavedSearches: vi.fn(),
  listMemory: vi.fn(),
  getStartup: vi.fn(),
  suggestSignals: vi.fn(),
  getGuide: vi.fn(),
}));

describe("location panel prefill", () => {
  it("keeps what was typed when saved memory arrives afterwards", async () => {
    const mocked = vi.mocked(api);
    mocked.listPlaceCategories.mockResolvedValue({ categories: [] } as never);
    mocked.listSavedSearches.mockResolvedValue([]);
    let arrive: (facts: never) => void = () => undefined;
    mocked.listMemory.mockReturnValue(new Promise((resolve) => (arrive = resolve)));
    render(
      <LanguageProvider>
        <LocationPanel startupId="s1" canWrite />
      </LanguageProvider>,
    );
    const field = screen.getByLabelText("Your business, in a sentence");
    fireEvent.change(field, { target: { value: "A bakery" } });
    await act(async () => arrive([{ key: "idea", value: "open a cafe" }] as never));
    expect(field).toHaveValue("A bakery");
  });

  it("suggests kinds of place from the venture's own description when nothing was told to the assistant", async () => {
    const mocked = vi.mocked(api);
    mocked.listPlaceCategories.mockResolvedValue({ categories: [{ id: "bakery", label: "Bakery" }] } as never);
    mocked.listSavedSearches.mockResolvedValue([]);
    mocked.listMemory.mockResolvedValue([]);
    mocked.getStartup.mockResolvedValue({ description: "A small bakery" } as never);
    mocked.getGuide.mockResolvedValue({ discovery: { locations: [{ label: "T. Nagar, Chennai" }] } } as never);
    const signals = { competitors: ["bakery"], complements: [], demand: [], access: [], suppliers: [] };
    let suggest: (found: never) => void = () => undefined;
    mocked.suggestSignals.mockReturnValue(new Promise((resolve) => (suggest = resolve)));
    render(
      <LanguageProvider>
        <LocationPanel startupId="s1" canWrite />
      </LanguageProvider>,
    );
    expect(await screen.findByText("Choose a kind of place to look for, then search.")).toBeInTheDocument();
    await act(async () => suggest({ signals } as never));
    await screen.findByRole("button", { name: "Remove Bakery" });
    expect(mocked.suggestSignals).toHaveBeenCalledWith("s1", "A small bakery");
    expect(screen.getByLabelText(/^Area 1/)).toHaveValue("T. Nagar, Chennai");
    expect(screen.getByRole("button", { name: "Search the map" })).toBeEnabled();
  });
});
