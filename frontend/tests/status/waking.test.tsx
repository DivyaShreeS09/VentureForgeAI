import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const away = () => new Response("<html>502</html>", { status: 502 });
const session = { user: { id: "u1", email: "a@example.com" }, csrf_token: "t" };

beforeEach(() => {
  vi.stubEnv("VITE_HOSTED", "1");
  vi.resetModules();
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

it("asks again while the host is away, so a signed-in person is not shown as signed out", async () => {
  const fetch = vi.fn().mockResolvedValueOnce(away()).mockRejectedValueOnce(new TypeError()).mockResolvedValue(Response.json(session));
  vi.stubGlobal("fetch", fetch);
  const api = await import("../../src/services/api");
  const answer = api.getSession();
  await vi.advanceTimersByTimeAsync(5_000);
  expect((await answer)?.user.id).toBe("u1");
  expect(fetch).toHaveBeenCalledTimes(3);
});

it("never repeats a change, and passes on errors that the API itself reports", async () => {
  const fetch = vi.fn().mockImplementation(async () => away());
  vi.stubGlobal("fetch", fetch);
  const api = await import("../../src/services/api");
  await expect(api.login("a@example.com", "x")).rejects.toThrow("waking up");
  fetch.mockImplementation(async () => Response.json({ detail: "Source unavailable." }, { status: 502 }));
  await expect(api.getStartup("s1")).rejects.toThrow("Source unavailable.");
  expect(fetch).toHaveBeenCalledTimes(2);
});

it("tells the visitor why the first answer is slow, then goes away", async () => {
  let answer!: (r: Response) => void;
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((r) => (answer = r))));
  const { AuthProvider } = await import("../../src/context/AuthContext");
  const { LanguageProvider } = await import("../../src/context/LanguageContext");
  const { WakingNotice } = await import("../../src/components/status/WakingNotice");
  render(<LanguageProvider><AuthProvider><WakingNotice /></AuthProvider></LanguageProvider>);
  expect(screen.queryByText(/waking up/)).not.toBeInTheDocument();
  await act(() => vi.advanceTimersByTimeAsync(3_100));
  expect(screen.getByText(/waking up/)).toBeInTheDocument();
  await act(async () => { answer(Response.json(session)); await vi.advanceTimersByTimeAsync(10); });
  expect(screen.queryByText(/waking up/)).not.toBeInTheDocument();
});
