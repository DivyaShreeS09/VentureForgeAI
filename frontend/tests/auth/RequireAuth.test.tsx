import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RequireAuth } from "../../src/app/RequireAuth";
import { AuthProvider } from "../../src/context/AuthContext";
import * as api from "../../src/services/api";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  getSession: vi.fn(),
}));

const user = { id: "u1", email: "a@example.com", display_name: "A", primary_role: "founder", roles: ["founder"], age_group: "adult", created_at: "" };

function Where() {
  const location = useLocation();
  return <p>at {location.pathname + location.search}</p>;
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Routes>
          <Route path="/sign-in" element={<Where />} />
          <Route
            path="/new/idea"
            element={
              <RequireAuth>
                <p>private page</p>
              </RequireAuth>
            }
          />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("RequireAuth", () => {
  beforeEach(() => vi.mocked(api.getSession).mockReset());

  it("sends signed-out visitors to sign in and remembers where they were going", async () => {
    vi.mocked(api.getSession).mockResolvedValue(null);
    renderAt("/new/idea");
    expect(await screen.findByText("at /sign-in?next=%2Fnew%2Fidea")).toBeInTheDocument();
    expect(screen.queryByText("private page")).not.toBeInTheDocument();
  });

  it("shows the page to a signed-in user", async () => {
    vi.mocked(api.getSession).mockResolvedValue({ user, csrf_token: "c" } as never);
    renderAt("/new/idea");
    await waitFor(() => expect(screen.getByText("private page")).toBeInTheDocument());
  });

  it("shows a loading state, not the page, while the session is being checked", async () => {
    let finish: (value: null) => void = () => {};
    vi.mocked(api.getSession).mockReturnValue(new Promise((resolve) => (finish = resolve)));
    renderAt("/new/idea");
    expect(screen.getByText("Loading…")).toBeInTheDocument();
    expect(screen.queryByText("private page")).not.toBeInTheDocument();
    finish(null);
    expect(await screen.findByText(/at \/sign-in/)).toBeInTheDocument();
  });
});
