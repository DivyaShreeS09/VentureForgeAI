/** Each of these was seen going wrong on the live site. */
import { render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Safe3D } from "../../src/components/design/Safe3D";
import { ProductStudio } from "../../src/components/design/ProductStudio";
import { DiscoverTab } from "../../src/components/network/DiscoverTab";
import { DesignPicture, Still } from "../../src/components/planning/DeckVisuals";
import { SetAsideList } from "../../src/components/planning/Sources";
import { LanguageProvider } from "../../src/context/LanguageContext";
import * as api from "../../src/services/api";
import type { Product } from "../../src/types/product";

vi.mock("../../src/context/AuthContext", () => ({ useAuth: () => ({ user: { id: "me", role: "founder" } }) }));
vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  getProductDesign: vi.fn(), findListings: vi.fn(), findPeople: vi.fn(), getMatches: vi.fn(),
}));
const mocked = vi.mocked(api);
vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null); // no WebGL
const wrap = (node: ReactNode) => render(<LanguageProvider><MemoryRouter>{node}</MemoryRouter></LanguageProvider>);

const part = (id: string, name: string, size: number[]) => ({
  id, name, parent: null, shape: "box", size, axis: "upright", side: null, slide: [0, 0], joint: "fixed", rotate: [0, 0, 0], at: [0, 0, 0],
  material: "wood", quantity: 1, step: 1, explode: [0, 0, 0], unit_cost: null, cost_source: "unknown", cost_note: "",
});
const BENCH = { name: "Bench", parameters: {}, parts: [part("p1", "Seat", [1800, 500, 40])] } as unknown as Product;

beforeEach(() => vi.clearAllMocks());

describe("a browser without 3D", () => {
  it("keeps the page when a 3D picture fails while drawing", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValueOnce({ getExtension: () => null } as never);
    const Broken = () => { throw new Error("Error creating WebGL context."); };
    const failed = vi.fn();
    render(<Safe3D fallback={<p>Floor plan</p>} onFail={failed}><Broken /></Safe3D>);
    expect(screen.getByText("Floor plan")).toBeInTheDocument();
    expect(failed).toHaveBeenCalled();
  });

  it("draws the product with its size and bill, and hides what cannot work", async () => {
    mocked.getProductDesign.mockResolvedValue({
      saved: { version: 1, created_at: "2026-12-01T10:00:00Z", summary: "" }, document: BENCH, issues: [], versions: [], proposal: null,
      bill: { lines: [], total: 0, missing: 1, estimated: 0 }, needs: [],
    } as never);
    wrap(<ProductStudio startupId="s1" canWrite />);
    expect(await screen.findByRole("img", { name: /Drawing of Bench, 1800 × 500 × 40 mm/ })).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Turn the drawing" })).toBeEnabled();
    expect(screen.getByText("Bill of materials")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Move" })).not.toBeInTheDocument();
  });

  it("gives the pitch deck a drawing instead of taking the page down", () => {
    wrap(<><Still product={BENCH} onImage={vi.fn()} /><DesignPicture records={{ product: BENCH }} still="" /></>);
    expect(screen.getByRole("img", { name: /Drawing of Bench/ })).toBeInTheDocument();
    expect(screen.getByText("Saved product model: Bench, 1800 × 500 × 40 mm")).toBeInTheDocument();
  });
});

it("does not offer to send a request to yourself", async () => {
  const listing = (id: string, owner: string) => ({ id, kind: "collaboration", title: `Listing ${id}`, summary: "", industries: [], skills: [], location: "", details: {}, status: "active", demonstration: false, verification: "", owner: { user_id: owner, name: owner } });
  mocked.findListings.mockResolvedValue([listing("mine", "me"), listing("theirs", "you")] as never);
  mocked.findPeople.mockResolvedValue([]);
  mocked.getMatches.mockResolvedValue({ matches: [], note: "" });
  // eslint-disable-next-line jsx-a11y/aria-role -- the account's role, not an ARIA one
  wrap(<DiscoverTab role="collaborator" ventures={[]} onOpen={vi.fn()} />);
  const card = async (name: string) => within((await screen.findByText(name)).closest("li")!);
  const send = { name: "Send collaboration request" };
  expect((await card("Listing mine")).queryByRole("button", send)).toBeNull();
  expect((await card("Listing mine")).getByText("Your listing. Others can send you a request about it.")).toBeInTheDocument();
  expect((await card("Listing theirs")).getByRole("button", send)).toBeInTheDocument();
});

it("lists what a search left out, with the reason", () => {
  wrap(<SetAsideList items={[{ title: "Smart charging of electric vehicles", url: "https://doi.org/x", reason: "This looks to be about electric vehicles, not phones." }]} />);
  expect(screen.getByText(/1 left out as being about something else/)).toBeInTheDocument();
  expect(screen.getByText(/electric vehicles, not phones/)).toBeInTheDocument();
});
