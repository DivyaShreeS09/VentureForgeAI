import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, createStartup, saveFinance, setConflictQuestion } from "../src/services/api";

describe("api client error handling", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("throws ApiError with the backend's detail message on a 422", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false,
      status: 422,
      json: async () => ({ detail: "description too short" }),
    });

    await expect(
      createStartup({ name: "", description: "x", funding_answers: {} }),
    ).rejects.toMatchObject({ status: 422, detail: "description too short" });
  });

  it("throws a network-error ApiError when fetch itself rejects", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockRejectedValue(new TypeError("network down"));

    await expect(
      createStartup({ name: "Nova", description: "A long enough description.", funding_answers: {} }),
    ).rejects.toBeInstanceOf(ApiError);
  });

  it("throws a friendly timeout ApiError when the request is aborted", async () => {
    // Simulates the abort fetch would raise once the client's own request timeout fires —
    // asserting on that reaction directly rather than waiting out the real timeout duration.
    (fetch as ReturnType<typeof vi.fn>).mockRejectedValue(new DOMException("The operation was aborted.", "AbortError"));

    await expect(
      createStartup({ name: "Nova", description: "A long enough description.", funding_answers: {} }),
    ).rejects.toMatchObject({ detail: "The request took too long to respond. Please try again." });
  });
});


describe("received backend responses", () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each([500, 502, 503])("preserves HTTP %i instead of reporting the backend offline", async (status) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status,
      json: async () => ({ detail: "The service could not complete this request." }) }));
    await expect(createStartup({ name: "Test", description: "A business description", funding_answers: {} }))
      .rejects.toMatchObject({ status, message: "The service could not complete this request." });
  });

  it("preserves a plain-text server failure as an HTTP error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500,
      statusText: "Internal Server Error", json: async () => { throw new SyntaxError("not JSON"); } }));
    await expect(createStartup({ name: "Test", description: "A business description", funding_answers: {} }))
      .rejects.toMatchObject({ status: 500, message: "Internal Server Error" });
  });

  it("distinguishes an unreadable successful response from an offline server", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200,
      json: async () => { throw new SyntaxError("not JSON"); } }));
    await expect(createStartup({ name: "Test", description: "A business description", funding_answers: {} }))
      .rejects.toMatchObject({ status: 200, message: "The server returned an invalid response. Please try again." });
  });
});


describe("saving over a newer version", () => {
  const conflict = { ok: false, status: 409, json: async () => ({ detail: "A newer version was saved", version: 4 }) };
  const saved = { ok: true, status: 200, json: async () => ({ saved: { version: 5 } }) };
  const doc = {} as Parameters<typeof saveFinance>[1];
  const sent = () => (fetch as ReturnType<typeof vi.fn>).mock.calls.map(([, init]) => (init.headers as Record<string, string>)["X-Base-Version"]);
  beforeEach(() => vi.stubGlobal("fetch", vi.fn()));
  afterEach(() => { vi.unstubAllGlobals(); setConflictQuestion(() => false); });

  it("says which version was on screen and stops when the answer is no", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValue(conflict);
    setConflictQuestion(() => false);
    await expect(saveFinance("v1", doc, 3)).rejects.toMatchObject({ status: 409 });
    expect(sent()).toEqual(["3"]);
  });

  it("saves on top only after being told to", async () => {
    (fetch as ReturnType<typeof vi.fn>).mockResolvedValueOnce(conflict).mockResolvedValueOnce(saved);
    setConflictQuestion(() => true);
    await expect(saveFinance("v1", doc, 3)).resolves.toMatchObject({ saved: { version: 5 } });
    expect(sent()).toEqual(["3", "4"]);
  });
});
