import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TranslationNotice } from "../../src/components/language/TranslationNotice";
import { AuthProvider } from "../../src/context/AuthContext";
import { LanguageProvider } from "../../src/context/LanguageContext";
import { SignInPage } from "../../src/pages/SignInPage";
import * as api from "../../src/services/api";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  getSession: vi.fn(),
}));

const user = { id: "u1", email: "a@example.com", display_name: "A", primary_role: "founder", roles: ["founder"], age_group: "adult", created_at: "" };

describe("localization of account screens", () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.mocked(api.getSession).mockResolvedValue(null);
  });

  it("renders the sign-in page in the saved language", async () => {
    window.localStorage.setItem("ventureforge-language", "hi");
    render(
      <MemoryRouter>
        <LanguageProvider>
          <AuthProvider>
            <SignInPage />
          </AuthProvider>
        </LanguageProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByRole("heading", { name: "वापसी पर स्वागत है" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "साइन इन करें" })).toBeInTheDocument();
  });

  it("explains why analysis text stays in English for a language other than English", async () => {
    window.localStorage.setItem("ventureforge-language", "ta");
    vi.mocked(api.getSession).mockResolvedValue({ user, csrf_token: "c" } as never);
    render(
      <LanguageProvider>
        <AuthProvider>
          <TranslationNotice />
        </AuthProvider>
      </LanguageProvider>,
    );
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("ஆங்கிலத்தில்"));
  });

  it("shows nothing in English", async () => {
    vi.mocked(api.getSession).mockResolvedValue({ user, csrf_token: "c" } as never);
    render(
      <LanguageProvider>
        <AuthProvider>
          <TranslationNotice />
        </AuthProvider>
      </LanguageProvider>,
    );
    await waitFor(() => expect(api.getSession).toHaveBeenCalled());
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });
});
