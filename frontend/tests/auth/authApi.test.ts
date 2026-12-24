import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  changePassword,
  getSession,
  getStartup,
  login,
  logout,
  setCsrfToken,
  setUnauthorizedHandler,
} from "../../src/services/api";

const session = {
  user: { id: "u1", email: "ada@example.com", display_name: "Ada", primary_role: "founder", roles: ["founder"], age_group: "adult", created_at: "" },
  csrf_token: "csrf-123",
};

function respond(status: number, body: unknown = {}) {
  return { ok: status >= 200 && status < 300, status, json: async () => body };
}

describe("authenticated API client", () => {
  beforeEach(() => {
    setCsrfToken(null);
    setUnauthorizedHandler(null);
    vi.stubGlobal("fetch", vi.fn());
  });
  afterEach(() => vi.unstubAllGlobals());

  const lastCall = () => (fetch as ReturnType<typeof vi.fn>).mock.calls.at(-1) as [string, RequestInit];

  it("always sends the session cookie", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue(respond(200, { id: "s1" }));
    await getStartup("s1");
    expect(lastCall()[1].credentials).toBe("include");
  });

  it("echoes the CSRF token from login on state-changing requests only", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(respond(200, session));
    await login("ada@example.com", "Correct-Horse-9");

    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(respond(200, { id: "s1" }));
    await getStartup("s1");
    expect((lastCall()[1].headers as Record<string, string>)["X-CSRF-Token"]).toBeUndefined();

    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(respond(204));
    await changePassword("old-password-1", "new-password-2");
    expect((lastCall()[1].headers as Record<string, string>)["X-CSRF-Token"]).toBe("csrf-123");
  });

  it("returns nothing for a 204 response", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue(respond(204));
    await expect(changePassword("a", "b")).resolves.toBeUndefined();
  });

  it("reports signed-out as null rather than an error", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue(respond(401, { detail: "Sign in to continue." }));
    await expect(getSession()).resolves.toBeNull();
  });

  it("surfaces other session-check failures", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue(respond(503, { detail: "Database unavailable." }));
    await expect(getSession()).rejects.toBeInstanceOf(ApiError);
  });

  it("notifies the app when a normal request is rejected because the session ended", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue(respond(401, { detail: "Sign in to continue." }));
    await expect(getStartup("s1")).rejects.toMatchObject({ status: 401 });
    expect(handler).toHaveBeenCalledTimes(1);
  });

  it("does not treat a failed login as an ended session", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue(respond(401, { detail: "Invalid email or password." }));
    await expect(login("ada@example.com", "wrong-password")).rejects.toMatchObject({
      detail: "Invalid email or password.",
    });
    expect(handler).not.toHaveBeenCalled();
  });

  it("forgets the CSRF token after logout", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(respond(200, session));
    await login("ada@example.com", "Correct-Horse-9");
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(respond(204));
    await logout();
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(respond(204));
    await changePassword("a", "b");
    expect((lastCall()[1].headers as Record<string, string>)["X-CSRF-Token"]).toBeUndefined();
  });
});
