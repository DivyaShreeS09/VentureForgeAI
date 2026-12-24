import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, readEventStream, streamMessage } from "../../src/services/api";
import type { StreamEvent } from "../../src/types/assistant";

function bodyOf(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

const event = (e: StreamEvent) => `event: ${e.type}\ndata: ${JSON.stringify(e)}\n\n`;

describe("server-sent event reader", () => {
  it("parses events even when they are split across network chunks", async () => {
    const whole = event({ type: "token", text: "Hello" }) + event({ type: "token", text: " ₹3 lakh" });
    const cut = whole.indexOf("lakh") - 3; // split inside the second event, mid-character run
    const seen: StreamEvent[] = [];
    await readEventStream(bodyOf([whole.slice(0, 20), whole.slice(20, cut), whole.slice(cut)]), (e) => seen.push(e));
    expect(seen).toEqual([
      { type: "token", text: "Hello" },
      { type: "token", text: " ₹3 lakh" },
    ]);
  });

  it("does not emit an incomplete trailing event", async () => {
    const seen: StreamEvent[] = [];
    await readEventStream(bodyOf([event({ type: "token", text: "a" }), 'event: token\ndata: {"type":"tok']), (e) => seen.push(e));
    expect(seen).toHaveLength(1);
  });
});

describe("streamMessage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("sends the message with credentials and reports each event", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(bodyOf([event({ type: "start", message_id: "m1" }), event({ type: "done", message_id: "m2", status: "complete" })]), {
        status: 200,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const seen: string[] = [];
    await streamMessage("c1", "hello", (e) => seen.push(e.type));
    expect(seen).toEqual(["start", "done"]);
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/conversations\/c1\/messages$/);
    expect(init.credentials).toBe("include");
    expect(JSON.parse(init.body)).toEqual({ text: "hello" });
  });

  it("turns an HTTP error into an ApiError with the server's reason", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Too many attempts." }), { status: 429 })));
    await expect(streamMessage("c1", "hi", () => undefined)).rejects.toMatchObject({ status: 429, detail: "Too many attempts." });
  });

  it("reports an unreachable server honestly", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(streamMessage("c1", "hi", () => undefined)).rejects.toBeInstanceOf(ApiError);
  });
});
