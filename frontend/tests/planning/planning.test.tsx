import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FinancePanel } from "../../src/components/planning/FinancePanel";
import { LocationPanel } from "../../src/components/planning/LocationPanel";
import { ProcurementPanel } from "../../src/components/planning/ProcurementPanel";
import { ResearchPanel } from "../../src/components/planning/ResearchPanel";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { WorkspacePage } from "../../src/pages/WorkspacePage";
import * as api from "../../src/services/api";
import type { FinanceResult, LocationResult } from "../../src/types/planning";

// Maps are not drawn in tests: the map component needs a real browser (WebGL).
import { POSITION } from "../testUtils/positionFixture";

vi.mock("../../src/components/planning/PlacesMap", () => ({ default: () => <div>map</div> }));
vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  getFinance: vi.fn(),
  calculateFinance: vi.fn(),
  saveFinance: vi.fn(),
  restoreFinance: vi.fn(),
  getProcurement: vi.fn(),
  saveProcurement: vi.fn(),
  listPlaceCategories: vi.fn(),
  suggestSignals: vi.fn(),
  searchLocations: vi.fn(),
  listSavedSearches: vi.fn(),
  getSavedSearch: vi.fn(),
  saveSearch: vi.fn(),
  listMemory: vi.fn(),
  searchPublications: vi.fn(),
  listVentures: vi.fn(),
  getCheckup: vi.fn(),
  getStartup: vi.fn(),
}));
const mocked = vi.mocked(api);

const RESULT: FinanceResult = {
  missing_inputs: ["sales per month"],
  capital: { total: 150000, one_time_costs: 100000, working_capital: 30000, emergency_reserve: 20000, available: 120000, surplus_or_shortfall: -30000 },
  break_even: { available: true, units_per_month: 500, revenue_per_month: 50000 },
  cash_flow: {
    conservative: { months: [{ month: 1, units: 1, revenue: 1, operating_profit: 1, cash_at_end: -5000 }], lowest_cash: -5000, lowest_cash_month: 1, cash_runs_out_in_month: 1, setup_cost_recovered_in_month: null },
    expected: { months: [{ month: 1, units: 1, revenue: 1, operating_profit: 1, cash_at_end: 8000 }], lowest_cash: 8000, lowest_cash_month: 1, cash_runs_out_in_month: null, setup_cost_recovered_in_month: 1 },
    optimistic: { months: [{ month: 1, units: 1, revenue: 1, operating_profit: 1, cash_at_end: 12000 }], lowest_cash: 12000, lowest_cash_month: 1, cash_runs_out_in_month: null, setup_cost_recovered_in_month: 1 },
  },
  fit_to_budget: { fits: false, needed_after: 140000, still_short_by: 20000, steps: [{ action: "Postpone or skip 'sound system'", saves: 10000 }] },
  cost_sources: { note: "None of these figures is a verified market price." },
};

const wrap = (ui: React.ReactElement) => render(<LanguageProvider>{ui}</LanguageProvider>);

beforeEach(() => {
  vi.clearAllMocks();
  mocked.getFinance.mockResolvedValue({
    saved: null,
    document: { inputs: { one_time_costs: [], monthly_fixed_costs: [], price_per_unit: null } as never, include_procurement: true },
    result: RESULT,
    summary: "",
    versions: [],
  });
});

describe("FinancePanel", () => {
  it("shows the server's results, what is missing and the unverified-price note", async () => {
    const { container } = wrap(<FinancePanel startupId="s1" canWrite />);
    expect(await screen.findByText(/₹1,50,000/)).toBeInTheDocument();
    expect(screen.getByText(/sales per month/)).toBeInTheDocument();
    expect(screen.getByText("Shortfall").parentElement).toHaveTextContent("₹30,000");
    expect(screen.getByText("Break-even").parentElement).toHaveTextContent(/500.*sales a month/);
    expect(screen.getByText(/cash runs out in month 1/)).toBeInTheDocument();
    expect(screen.getByText(/Postpone or skip 'sound system'/)).toBeInTheDocument();
    expect(screen.getByText(/not a verified market price|verified market price/)).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("recalculates on the server with the entered numbers and does not save", async () => {
    mocked.calculateFinance.mockResolvedValue({ result: RESULT, summary: "" });
    wrap(<FinancePanel startupId="s1" canWrite />);
    await screen.findByText(/₹1,50,000/);
    fireEvent.change(screen.getByLabelText("Price per sale (₹)"), { target: { value: "120" } });
    await waitFor(() => expect(mocked.calculateFinance).toHaveBeenCalled(), { timeout: 2000 });
    expect(mocked.calculateFinance.mock.calls[0][1].inputs.price_per_unit).toBe(120);
    expect(mocked.saveFinance).not.toHaveBeenCalled();
  });

  it("saves a version, and a viewer sees no save button", async () => {
    mocked.saveFinance.mockResolvedValue({ saved: { version: 2, created_at: "2026-01-01T00:00:00Z", summary: "" }, document: { inputs: {} as never, include_procurement: true }, result: RESULT, summary: "", versions: [] });
    const { unmount } = wrap(<FinancePanel startupId="s1" canWrite />);
    await screen.findByText(/₹1,50,000/);
    fireEvent.click(screen.getByRole("button", { name: "Save this version" }));
    expect(await screen.findByText(/Saved version 2/)).toBeInTheDocument();
    unmount();
    wrap(<FinancePanel startupId="s1" canWrite={false} />);
    await screen.findByText(/₹1,50,000/);
    expect(screen.queryByRole("button", { name: "Save this version" })).toBeNull();
  });

  it("shows a server error instead of failing silently", async () => {
    mocked.calculateFinance.mockRejectedValue(new api.ApiError(422, "Price must be above zero."));
    wrap(<FinancePanel startupId="s1" canWrite />);
    await screen.findByText(/₹1,50,000/);
    fireEvent.change(screen.getByLabelText("Price per sale (₹)"), { target: { value: "0" } });
    expect(await screen.findByRole("alert", {}, { timeout: 2000 })).toHaveTextContent("Price must be above zero.");
  });
});

describe("ProcurementPanel", () => {
  it("lists items needing a quote and shows rent-versus-buy readings from the server", async () => {
    mocked.getProcurement.mockResolvedValue({
      saved: null,
      document: { items: [], horizon_months: 12 },
      result: {
        items: [{ name: "oven", chosen: { kind: "used", upfront: 22000, monthly: 0, source: "quote" }, chosen_by: "lowest total cost", rent_vs_buy: { reading: "Renting costs less than buying for the first 7 months; after that buying costs less." } }],
        totals: { one_time: 22000, monthly: 0, essential_one_time: 22000, optional_one_time: 0 },
        needs_a_quote: ["signage"],
        note: "none is a verified market price",
      },
      summary: "",
      versions: [],
    });
    const { container } = wrap(<ProcurementPanel startupId="s1" canWrite />);
    expect(await screen.findByText(/Needs a price: signage/)).toBeInTheDocument();
    expect(screen.getByText(/first 7 months/)).toBeInTheDocument();
    expect(screen.getByText(/none is a verified market price/)).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("adds an item and saves the document", async () => {
    mocked.getProcurement.mockResolvedValue({ saved: null, document: { items: [], horizon_months: 12 }, result: { items: [], totals: { one_time: 0, monthly: 0, essential_one_time: 0, optional_one_time: 0 }, needs_a_quote: [], note: "" }, summary: "", versions: [] });
    mocked.saveProcurement.mockImplementation(async (_id, doc) => ({ saved: { version: 1, created_at: "2026-01-01T00:00:00Z", summary: "" }, document: doc, result: { items: [], totals: { one_time: 0, monthly: 0, essential_one_time: 0, optional_one_time: 0 }, needs_a_quote: [], note: "" }, summary: "", versions: [] }));
    wrap(<ProcurementPanel startupId="s1" canWrite />);
    await screen.findByRole("button", { name: "Add an item" });
    fireEvent.click(screen.getByRole("button", { name: "Add an item" }));
    fireEvent.change(screen.getByLabelText("Item"), { target: { value: "oven" } });
    fireEvent.click(screen.getByRole("button", { name: "Save this version" }));
    await waitFor(() => expect(mocked.saveProcurement).toHaveBeenCalled());
    expect(mocked.saveProcurement.mock.calls[0][1].items[0].name).toBe("oven");
  });
});

const LOCATION: LocationResult = {
  areas: [
    {
      label: "Adyar",
      resolved: { method: "place search", matched: "Adyar, Chennai, India", ambiguous: true },
      profile: {
        radius_m: 1500,
        area: { lat: 13, lon: 80 },
        roles: { competitors: { count: 0, nearest: null }, demand: { count: 3, nearest: null } },
        coverage: { places_found: 3, named_share: 1 },
        warnings: ["No competitors are mapped here. That may mean there are none, or that they have not been mapped; check on the ground before treating it as a gap."],
        freshness: { retrieved_at: "2026-12-10T00:00:00Z", data_as_of: "2026-07-24T11:04:51Z", stale: true, truncated: false },
      },
      competitors: [],
      places: [],
    },
    {
      label: "T Nagar",
      resolved: { method: "place search" },
      profile: { radius_m: 1500, area: { lat: 13.04, lon: 80.23 }, roles: { competitors: { count: 1, nearest: { name: "Kaapi", distance_m: 163 } }, demand: { count: 1, nearest: null } }, coverage: { places_found: 2, named_share: 1 }, warnings: [], freshness: { retrieved_at: "2026-12-10T00:00:00Z", data_as_of: null, stale: false, truncated: false } },
      competitors: [{ id: "node/1", name: "Kaapi", categories: ["Cafe"], distance_m: 163, address: "", website: "", opening_hours: "", osm_url: "https://www.openstreetmap.org/node/1", price_note: null }],
      places: [],
    },
  ],
  comparison: { areas: [{ label: "Adyar", score: 0.83, rank: 1, explanation: "Adyar: scores up for 3 mapped customer sources." }, { label: "T Nagar", score: -0.17, rank: 2, explanation: "T Nagar: scores down." }], method: "Each factor is a share of the highest count; relative to these areas only; not a forecast.", note: "" },
  errors: [{ area: "Atlantis", kind: "not_found", message: "No place matching 'Atlantis' was found on the map." }],
  attribution: "© OpenStreetMap contributors (ODbL)",
  limitations: ["These are counts of places mapped in OpenStreetMap."],
};

describe("LocationPanel", () => {
  beforeEach(() => {
    mocked.listPlaceCategories.mockResolvedValue({ categories: [{ id: "cafe", label: "Cafe" }, { id: "college", label: "College or university" }], roles: [] });
    mocked.listSavedSearches.mockResolvedValue([]);
    mocked.listMemory.mockResolvedValue([]);
  });

  it("will not search until an area and a kind of place are chosen, then sends exactly that", async () => {
    mocked.searchLocations.mockResolvedValue(LOCATION);
    wrap(<LocationPanel startupId="s1" canWrite />);
    const search = await screen.findByRole("button", { name: "Search the map" });
    expect(search).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Area 1"), { target: { value: "Adyar, Chennai" } });
    fireEvent.change(screen.getByLabelText("Add a kind of place: Competitors"), { target: { value: "cafe" } });
    expect(search).toBeEnabled();
    fireEvent.click(search);
    await screen.findByText(/What is mapped in each area/);
    const sent = mocked.searchLocations.mock.calls[0][1];
    expect(sent.areas).toEqual([{ label: "Adyar, Chennai", query: { text: "Adyar, Chennai" } }]);
    expect(sent.signals.competitors).toEqual(["cafe"]);
  });

  it("presents evidence with its limits: warnings, data date, stale copy, partial failure, no tiles until asked", async () => {
    mocked.searchLocations.mockResolvedValue(LOCATION);
    const { container } = wrap(<LocationPanel startupId="s1" canWrite />);
    fireEvent.change(await screen.findByLabelText("Area 1"), { target: { value: "x" } });
    fireEvent.change(screen.getByLabelText("Add a kind of place: Competitors"), { target: { value: "cafe" } });
    fireEvent.click(screen.getByRole("button", { name: "Search the map" }));
    expect(await screen.findByText(/No competitors are mapped here/)).toBeInTheDocument();
    expect(screen.getByText(/check on the ground/)).toBeInTheDocument();
    expect(screen.getByText(/Atlantis: No place matching/)).toBeInTheDocument();
    expect(screen.getByText(/saved copy/)).toBeInTheDocument();
    expect(screen.getByText(/relative to these areas only; not a forecast/)).toBeInTheDocument();
    expect(screen.getByText("© OpenStreetMap contributors (ODbL)")).toBeInTheDocument();
    expect(screen.queryByText("map")).toBeNull(); // the map is loaded only on request
    fireEvent.click(screen.getByRole("button", { name: /Show the map/ }));
    expect(await screen.findByText("map")).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("keeps a typed price note as the person's own and sends it with the next search", async () => {
    mocked.searchLocations.mockResolvedValue(LOCATION);
    wrap(<LocationPanel startupId="s1" canWrite />);
    fireEvent.change(await screen.findByLabelText("Area 1"), { target: { value: "x" } });
    fireEvent.change(screen.getByLabelText("Add a kind of place: Competitors"), { target: { value: "cafe" } });
    fireEvent.click(screen.getByRole("button", { name: "Search the map" }));
    await screen.findByText(/What is mapped in each area/);
    fireEvent.click(screen.getByText(/Mapped competitors: 1/));
    fireEvent.change(screen.getByLabelText("Price note for Kaapi"), { target: { value: "about 120 per cup" } });
    fireEvent.click(screen.getByRole("button", { name: "Search the map" }));
    await waitFor(() => expect(mocked.searchLocations).toHaveBeenCalledTimes(2));
    expect(mocked.searchLocations.mock.calls[1][1].competitor_notes).toEqual({ "node/1": "about 120 per cup" });
  });

  it("opens a saved search and warns when it is out of date; a viewer cannot search", async () => {
    mocked.listSavedSearches.mockResolvedValue([{ name: "Chennai", version: 2, saved_at: "2026-01-01T00:00:00Z", outdated: true, age_days: 40 }]);
    mocked.getSavedSearch.mockResolvedValue({ name: "Chennai", version: 2, saved_at: "2026-01-01T00:00:00Z", outdated: true, age_days: 40, request: { areas: [{ label: "Adyar", query: { text: "Adyar" } }], radius_m: 1500, signals: { competitors: ["cafe"], complements: [], demand: [], access: [], suppliers: [] }, weights: {}, competitor_notes: {} }, snapshot: LOCATION });
    wrap(<LocationPanel startupId="s1" canWrite={false} />);
    fireEvent.click(await screen.findByRole("button", { name: /Chennai · v2 · out of date/ }));
    expect(await screen.findByText(/40 days old/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Search the map" })).toBeNull();
    expect(screen.getByText(/Viewers can open saved searches/)).toBeInTheDocument();
  });

  it("reports a map outage in words", async () => {
    mocked.searchLocations.mockRejectedValue(new api.ApiError(503, { kind: "offline", message: "The map service could not be reached. Saved results can still be used." }));
    wrap(<LocationPanel startupId="s1" canWrite />);
    fireEvent.change(await screen.findByLabelText("Area 1"), { target: { value: "x" } });
    fireEvent.change(screen.getByLabelText("Add a kind of place: Competitors"), { target: { value: "cafe" } });
    fireEvent.click(screen.getByRole("button", { name: "Search the map" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be reached");
    // The search is not a dead end: try again, try closer, or look at the area yourself.
    expect(screen.getByRole("link", { name: "x" })).toHaveAttribute("href", "https://www.openstreetmap.org/search?query=x");
    mocked.searchLocations.mockClear().mockResolvedValue(LOCATION);
    fireEvent.click(screen.getByRole("button", { name: "Search within 1 km" }));
    await screen.findByText(/What is mapped in each area/);
    expect(mocked.searchLocations.mock.calls[0][1].radius_m).toBe(1000);
    expect(screen.queryByRole("button", { name: "Search within 1 km" })).toBeNull();
  });
});

describe("ResearchPanel", () => {
  it("shows how each publication was published and the limits of the search", async () => {
    mocked.searchPublications.mockResolvedValue({
      query: "tb", total_matches: 1234, retrieved_at: "2026-12-10T00:00:00Z", stale: false,
      license_note: "Bibliographic data from OpenAlex (CC0).", limitations: "This is not a systematic review.",
      publications: [{ openalex_id: "W1", title: "A rapid test", year: 2023, doi: "https://doi.org/10.1/1", authors: ["A", "B", "C", "D"], venue: "arXiv", kind: "preprint or repository copy", peer_review_note: "Not peer reviewed unless a journal version is cited separately.", cited_by: 4, url: "" }],
    });
    const { container } = wrap(<ResearchPanel startupId="s1" canWrite />);
    fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "tuberculosis tests" } });
    fireEvent.click(screen.getByRole("button", { name: "Search publications" }));
    expect(await screen.findByText("A rapid test")).toBeInTheDocument();
    expect(screen.getByText(/preprint or repository copy/)).toBeInTheDocument();
    expect(screen.getByText(/Not peer reviewed/)).toBeInTheDocument();
    expect(screen.getByText(/1,234 records match/)).toBeInTheDocument();
    expect(screen.getByText(/not a systematic review/)).toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();
  });

  it("explains a used-up free allowance", async () => {
    mocked.searchPublications.mockRejectedValue(new api.ApiError(429, { kind: "quota", message: "The free daily allowance is used up. Set OPENALEX_API_KEY." }));
    wrap(<ResearchPanel startupId="s1" canWrite />);
    fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "tuberculosis tests" } });
    fireEvent.click(screen.getByRole("button", { name: "Search publications" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("OPENALEX_API_KEY");
  });
});

describe("WorkspacePage", () => {
  it("opens on the overview and switches workspaces and sections", async () => {
    mocked.listVentures.mockResolvedValue([{ id: "s1", name: "Campus cafe", description: "", access: "owner" } as never]);
    mocked.getCheckup.mockResolvedValue({ position: POSITION, checks: [], note: "These rules read your own saved records. They are not a prediction of success." });
    mocked.getStartup.mockResolvedValue({ description: "A cafe near a college." } as never);
    mocked.getProcurement.mockResolvedValue({ saved: null, document: { items: [], horizon_months: 12 }, result: { items: [], totals: { one_time: 0, monthly: 0, essential_one_time: 0, optional_one_time: 0 }, needs_a_quote: [], note: "" }, summary: "", versions: [] });
    render(
      <LanguageProvider>
        <MemoryRouter initialEntries={["/ventures/s1/plan"]}>
          <Routes>
            <Route path="/ventures/:startupId/plan" element={<WorkspacePage />} />
          </Routes>
        </MemoryRouter>
      </LanguageProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Campus cafe" })).toBeInTheDocument();
    const tabs = screen.getByRole("tablist");
    expect(within(tabs).getAllByRole("tab").map((x) => x.textContent)).toEqual(["Overview", "Research", "Design studio", "Finance", "Network", "Launch plan"]);
    expect(within(tabs).getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByText("A cafe near a college.")).toBeInTheDocument();
    expect(screen.getByText("Ask ten people")).toBeInTheDocument();
    fireEvent.click(within(tabs).getByRole("tab", { name: "Finance" }));
    expect(within(tabs).getByRole("tab", { name: "Finance" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("button", { name: "Procurement" }));
    expect(await screen.findByRole("heading", { name: "Procurement" })).toBeInTheDocument();
  });

  it("says so when the venture is not visible to the user", async () => {
    mocked.listVentures.mockResolvedValue([]);
    render(
      <LanguageProvider>
        <MemoryRouter initialEntries={["/ventures/zzz/plan"]}>
          <Routes>
            <Route path="/ventures/:startupId/plan" element={<WorkspacePage />} />
          </Routes>
        </MemoryRouter>
      </LanguageProvider>,
    );
    expect(await screen.findByText("Venture not found")).toBeInTheDocument();
  });
});
