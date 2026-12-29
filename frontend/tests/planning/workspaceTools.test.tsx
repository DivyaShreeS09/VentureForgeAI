import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { axe } from "jest-axe";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EvidencePanel } from "../../src/components/evidence/EvidencePanel";
import { PatentSearch } from "../../src/components/planning/PatentSearch";
import { ReadinessPanel } from "../../src/components/planning/ReadinessPanel";
import { SuppliersTab } from "../../src/components/network/SuppliersTab";
import { LanguageProvider } from "../../src/context/LanguageContext";
import * as api from "../../src/services/api";
import { ApiError } from "../../src/services/api";
import type { ReadinessView } from "../../src/types/workspace";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  listEvidence: vi.fn(),
  uploadEvidence: vi.fn(),
  describeEvidence: vi.fn(),
  deleteEvidence: vi.fn(),
  getExecution: vi.fn(),
  searchPatents: vi.fn(),
  getReadiness: vi.fn(),
  saveReadiness: vi.fn(),
  savedSuppliers: vi.fn(),
  removeSupplier: vi.fn(),
}));
const mocked = vi.mocked(api);
const wrap = (ui: React.ReactElement) => render(<LanguageProvider><MemoryRouter>{ui}</MemoryRouter></LanguageProvider>);

const FILE = {
  id: "e1", filename: "bench.pdf", media_type: "application/pdf", size: 2048, description: "Bench test", source: "Lab",
  dated: "2026-11-02", record: "readiness" as const, record_ref: "4", uploaded_by: "Asha", uploaded_by_id: "u2", created_at: "",
};

beforeEach(() => {
  vi.clearAllMocks();
  mocked.listEvidence.mockResolvedValue({ items: [FILE], max_bytes: 10_000_000, accepted: "PDF, PNG" });
  mocked.getExecution.mockResolvedValue({ document: null } as never);
});

describe("EvidencePanel", () => {
  it("uploads a file with its details and lists where it came from", async () => {
    mocked.uploadEvidence.mockResolvedValue({ ...FILE, id: "e2" });
    mocked.describeEvidence.mockResolvedValue(FILE);
    const { container } = wrap(<EvidencePanel startupId="s1" canWrite isOwner={false} />);
    expect(await screen.findByText("bench.pdf")).toBeInTheDocument();
    expect(screen.getByText(/Technology readiness, level 4 · from Lab · dated 2026-11-02 · added by Asha/)).toBeInTheDocument();
    // Not the owner and not the person who added it: no delete button.
    expect(screen.queryByRole("button", { name: /Delete bench.pdf/ })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download bench.pdf" })).toHaveAttribute("href", expect.stringContaining("/startups/s1/evidence/e1/file"));
    const file = new File(["%PDF-1"], "quote.pdf", { type: "application/pdf" });
    fireEvent.change(screen.getByLabelText("File"), { target: { files: [file] } });
    fireEvent.change(screen.getByLabelText("What it shows"), { target: { value: "Supplier quote" } });
    fireEvent.click(screen.getByRole("button", { name: "Add evidence" }));
    await waitFor(() => expect(mocked.describeEvidence).toHaveBeenCalledWith("s1", "e2", expect.objectContaining({ description: "Supplier quote", record: "venture" })));
    expect(mocked.uploadEvidence).toHaveBeenCalledWith("s1", file);
    expect(await axe(container)).toHaveNoViolations();
  });

  it("viewers can download but not add", async () => {
    wrap(<EvidencePanel startupId="s1" canWrite={false} isOwner={false} />);
    expect(await screen.findByText("bench.pdf")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add evidence" })).not.toBeInTheDocument();
  });
});

describe("PatentSearch", () => {
  it("labels each document's stage and links to official searches", async () => {
    mocked.searchPatents.mockResolvedValue({
      query: "filter", total_matches: 12, retrieved_at: "", stale: false, source: "Europe PMC", limitations: "Not a patentability opinion.",
      documents: [{ number: "EP1", title: "Filter bottle", stage: "application", stage_note: "Published application: not a granted patent", kind_code: "A1", country: "EPO", year: "2012", application_number: "", application_date: "2011-08-14", applicant: "ACME", inventors: [], abstract: "", url: "https://worldwide.espacenet.com/x" }],
      search_elsewhere: [{ name: "Espacenet", url: "https://worldwide.espacenet.com/patent/search?q=filter" }],
    });
    wrap(<PatentSearch startupId="s1" canWrite />);
    fireEvent.change(screen.getByLabelText("What the invention is about"), { target: { value: "filter bottle" } });
    fireEvent.click(screen.getByRole("button", { name: "Search patents" }));
    // Once in the summary of what came back, once on the document itself.
    expect(await screen.findAllByText("Published application: not a granted patent")).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Espacenet" })).toBeInTheDocument();
  });

  it("shows nothing invented when the source fails, only where else to look", async () => {
    mocked.searchPatents.mockRejectedValue(new ApiError(502, { message: "Nothing was searched.", search_elsewhere: [{ name: "Google Patents", url: "https://patents.google.com/?q=x" }] }));
    wrap(<PatentSearch startupId="s1" canWrite />);
    fireEvent.change(screen.getByLabelText("What the invention is about"), { target: { value: "filter bottle" } });
    fireEvent.click(screen.getByRole("button", { name: "Search patents" }));
    expect(await screen.findByText("Nothing was searched.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Google Patents" })).toBeInTheDocument();
    expect(screen.queryByText(/records match/)).not.toBeInTheDocument();
  });
});

describe("ReadinessPanel", () => {
  const level = (n: number, supported: boolean) => ({ level: n, title: `Level ${n}`, criteria: ["A", "B"], met: [supported, supported], helpful_evidence: "Notes", files: 0, claimed: supported, supported, missing: supported ? [] : ["B"] });
  const view: ReadinessView = {
    saved: null, document: { technology: "", levels: {} },
    assessment: { supported_level: 1, claimed_level: 3, next: { ...level(2, false), missing: ["Evidence attached to this level (notes)"] }, levels: [level(1, true), level(2, false)], note: "A self-assessment, not an official certification." },
  };
  it("reports the evidenced level separately from what was claimed", async () => {
    mocked.getReadiness.mockResolvedValue(view);
    mocked.saveReadiness.mockResolvedValue(view);
    wrap(<ReadinessPanel startupId="s1" canWrite isOwner />);
    expect(await screen.findByText("Supported by evidence up to level 1 of 9")).toBeInTheDocument();
    expect(screen.getByText(/You ticked every criterion up to level 3/)).toBeInTheDocument();
    expect(screen.getByText("Evidence attached to this level (notes)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /2\. Level 2/ }));
    fireEvent.click(screen.getByLabelText("A"));
    fireEvent.click(screen.getByRole("button", { name: "Save assessment" }));
    await waitFor(() => expect(mocked.saveReadiness).toHaveBeenCalledWith("s1", { technology: "", levels: { 2: { met: [true, false], note: "", links: [] } } }, view.saved?.version ?? 0));
  });
});

describe("SuppliersTab", () => {
  it("keeps a saved supplier that is no longer listed, without its details, so it can be removed", async () => {
    mocked.savedSuppliers.mockResolvedValue([{ listing_id: "l1", note: "Good", saved_at: "", listing: null }]);
    mocked.removeSupplier.mockResolvedValue([]);
    wrap(<SuppliersTab />);
    expect(await screen.findByText("This listing is no longer available.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByText(/No saved suppliers/)).toBeInTheDocument();
  });
});
