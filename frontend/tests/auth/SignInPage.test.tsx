import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { userEvent } from "../testUtils/interact";
import { axe } from "jest-axe";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../../src/context/AuthContext";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { SignInPage, safeNext } from "../../src/pages/SignInPage";
import * as api from "../../src/services/api";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  getSession: vi.fn(),
  login: vi.fn(),
  register: vi.fn(),
  recoverAccount: vi.fn(),
}));

const user = { id: "u1", email: "ada@example.com", display_name: "Ada", primary_role: "founder", roles: ["founder"], age_group: "adult", created_at: "" };

function renderPage(path = "/sign-in?next=%2Fhistory") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <LanguageProvider>
        <AuthProvider>
          <Routes>
            <Route path="/sign-in" element={<SignInPage />} />
            <Route path="/history" element={<p>history page</p>} />
          </Routes>
        </AuthProvider>
      </LanguageProvider>
    </MemoryRouter>,
  );
}

describe("SignInPage", () => {
  beforeEach(() => {
    vi.mocked(api.getSession).mockResolvedValue(null);
    vi.mocked(api.login).mockReset();
    vi.mocked(api.register).mockReset();
    vi.mocked(api.recoverAccount).mockReset();
  });

  it("signs in and continues to the page the person was heading to", async () => {
    vi.mocked(api.login).mockResolvedValue({ user, csrf_token: "c" } as never);
    renderPage();
    await userEvent.type(await screen.findByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Correct-Horse-9");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("history page")).toBeInTheDocument();
    expect(api.login).toHaveBeenCalledWith("ada@example.com", "Correct-Horse-9");
  });

  it("shows the server's reason when sign-in fails and stays on the page", async () => {
    vi.mocked(api.login).mockRejectedValue(new api.ApiError(401, "Invalid email or password."));
    renderPage();
    await userEvent.type(await screen.findByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
    expect(screen.queryByText("history page")).not.toBeInTheDocument();
  });

  it("makes the person save the one-time recovery code before continuing", async () => {
    vi.mocked(api.register).mockResolvedValue({
      user,
      csrf_token: "c",
      recovery_code: "ABCD-EFGH-JKLM-NPQR-STUV",
    } as never);
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Create an account" }));
    await userEvent.type(screen.getByLabelText("Your name"), "Ada");
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Correct-Horse-9");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText("ABCD-EFGH-JKLM-NPQR-STUV")).toBeInTheDocument();
    const proceed = screen.getByRole("button", { name: "Continue" });
    expect(proceed).toBeDisabled();
    await userEvent.click(screen.getByLabelText(/I have saved this recovery code/));
    await userEvent.click(proceed);
    expect(await screen.findByText("history page")).toBeInTheDocument();
    expect(api.register).toHaveBeenCalledWith(
      expect.objectContaining({ role: "founder", age_group: "adult", display_name: "Ada" }),
    );
  });

  it("blocks financial roles for minors", async () => {
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Create an account" }));
    await userEvent.click(screen.getByLabelText("I am 18 or older"));
    const role = (name: RegExp) => screen.getByRole("radio", { name });
    await userEvent.click(role(/^investor/i));
    expect(role(/^investor/i)).toBeChecked();
    await userEvent.click(screen.getByLabelText("I am under 18"));
    expect(role(/^investor/i)).toBeDisabled();
    expect(role(/^supplier/i)).toBeDisabled();
    expect(role(/^founder/i)).toBeChecked();
  });

  it("resets a password with the recovery code", async () => {
    vi.mocked(api.recoverAccount).mockResolvedValue({ user, csrf_token: "c", recovery_code: "NEWW-CODE-2222-3333-4444" } as never);
    renderPage();
    await userEvent.click(await screen.findByRole("button", { name: "Forgot password" }));
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Recovery code"), "abcd-efgh");
    await userEvent.type(screen.getByLabelText("New password"), "Brand-New-Pass-5");
    fireEvent.click(screen.getByRole("button", { name: "Reset password" }));
    await waitFor(() =>
      expect(api.recoverAccount).toHaveBeenCalledWith("ada@example.com", "abcd-efgh", "Brand-New-Pass-5"),
    );
    expect(await screen.findByText("NEWW-CODE-2222-3333-4444")).toBeInTheDocument();
  });

  it("has no accessibility violations in any mode", async () => {
    const { container } = renderPage();
    await screen.findByRole("button", { name: "Sign in" });
    expect(await axe(container)).toHaveNoViolations();
    await userEvent.click(screen.getByRole("button", { name: "Create an account" }));
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe("safeNext", () => {
  it.each([
    ["/history", "/history"],
    ["/analyses/1?x=2", "/analyses/1?x=2"],
    [null, "/home"],
    ["//evil.example", "/home"],
    ["https://evil.example", "/home"],
    ["javascript:alert(1)", "/home"],
    ["/\\evil.example", "/home"],
    ["/ok\nSet-Cookie", "/home"],
  ])("%s -> %s", (input, expected) => {
    expect(safeNext(input)).toBe(expected);
  });
});
