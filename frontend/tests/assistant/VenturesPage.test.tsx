import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { axe } from "jest-axe";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { VenturesPage } from "../../src/pages/VenturesPage";
import * as api from "../../src/services/api";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  listVentures: vi.fn(),
  createVenture: vi.fn(),
  getHome: vi.fn(),
}));
const roles = vi.hoisted(() => ({ current: ["founder"] }));
vi.mock("../../src/context/AuthContext", () => ({ useAuth: () => ({ user: { roles: roles.current } }) }));

function renderPage() {
  return render(
    <LanguageProvider>
      <MemoryRouter initialEntries={["/ventures"]}>
        <Routes>
          <Route path="/ventures" element={<VenturesPage />} />
          <Route path="/ventures/:id/assistant" element={<p>assistant for the new venture</p>} />
        </Routes>
      </MemoryRouter>
    </LanguageProvider>,
  );
}

describe("VenturesPage", () => {
  beforeEach(() => {
    vi.mocked(api.listVentures).mockReset().mockResolvedValue([]);
    vi.mocked(api.createVenture).mockReset();
    vi.mocked(api.getHome).mockReset().mockResolvedValue({ role: "founder", sections: [] });
    roles.current = ["founder"];
  });

  it("lists ventures with how the person can use each one", async () => {
    vi.mocked(api.listVentures).mockResolvedValue([
      { id: "a", name: "Campus Cafe", created_at: "", access: "owner" },
      { id: "b", name: "Tutor App", created_at: "", access: "viewer" },
    ]);
    renderPage();
    expect(await screen.findByText("Campus Cafe")).toBeInTheDocument();
    expect(screen.getByText("Yours", { selector: "span" })).toBeInTheDocument();
    expect(screen.getByText("Shared with you, view only")).toBeInTheDocument();
    const open = screen.getAllByRole("link", { name: "Assistant" });
    expect(open.map((a) => a.getAttribute("href"))).toEqual(["/ventures/a/assistant", "/ventures/b/assistant"]);
  });

  it("asks for a founder's progress only for a founder", async () => {
    roles.current = ["supplier"];
    const { unmount } = renderPage();
    await screen.findByText("You have no ventures yet. Start one below.");
    expect(api.getHome).not.toHaveBeenCalled();
    unmount();
    roles.current = ["founder"];
    renderPage();
    await waitFor(() => expect(api.getHome).toHaveBeenCalledWith("founder"));
  });

  it("shows an empty state", async () => {
    renderPage();
    expect(await screen.findByText("You have no ventures yet. Start one below.")).toBeInTheDocument();
  });

  it("says so when the list cannot be loaded", async () => {
    vi.mocked(api.listVentures).mockRejectedValue(new Error("down"));
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load your ventures");
  });

  it("creates a venture and opens its assistant", async () => {
    vi.mocked(api.createVenture).mockResolvedValue({ id: "new1", name: "Cafe", created_at: "", access: "owner" });
    renderPage();
    await screen.findByText(/no ventures yet/);
    const create = screen.getByRole("button", { name: "Create and start talking" });
    expect(create).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: " Cafe " } });
    fireEvent.change(screen.getByLabelText("In a sentence or two, what is it?"), { target: { value: "A cafe near a college in Chennai" } });
    fireEvent.click(create);
    await waitFor(() => expect(api.createVenture).toHaveBeenCalledWith("Cafe", "A cafe near a college in Chennai"));
    expect(await screen.findByText("assistant for the new venture")).toBeInTheDocument();
  });

  it("shows why creation failed and stays on the page", async () => {
    vi.mocked(api.createVenture).mockRejectedValue(new api.ApiError(429, "Too many requests. Try again later."));
    renderPage();
    await screen.findByText(/no ventures yet/);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Cafe" } });
    fireEvent.change(screen.getByLabelText("In a sentence or two, what is it?"), { target: { value: "A cafe near a college" } });
    fireEvent.click(screen.getByRole("button", { name: "Create and start talking" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too many requests");
    expect(screen.getByRole("button", { name: "Create and start talking" })).toBeEnabled();
  });

  it("has no detectable accessibility violations", async () => {
    const { container } = renderPage();
    await screen.findByText(/no ventures yet/);
    expect(await axe(container)).toHaveNoViolations();
  });
});
