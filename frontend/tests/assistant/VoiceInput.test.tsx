import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { VoiceInput } from "../../src/components/assistant/Voice";
import { LanguageProvider } from "../../src/context/LanguageContext";
import * as api from "../../src/services/api";

vi.mock("../../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../src/services/api")>()),
  voiceStatus: vi.fn(),
}));

const HOSTED = { available: false, browser: true, note: "Voice typing is not available in this browser. Please type your message.", languages: { "en-IN": "English", "ta-IN": "Tamil (Tamil script)" } };
let last: Fake;
class Fake {
  lang = "";
  onresult: ((e: unknown) => void) | null = null;
  onerror: ((e: unknown) => void) | null = null;
  onend: (() => void) | null = null;
  constructor() { last = this; } // eslint-disable-line @typescript-eslint/no-this-alias
  start() {}
  stop() { this.onend?.(); }
  abort() { this.onend?.(); }
}
const show = async (onText = vi.fn()) => {
  render(<LanguageProvider><VoiceInput disabled={false} onText={onText} /></LanguageProvider>);
  await screen.findByRole("button", { name: "Speak" });
  return onText;
};
afterEach(() => vi.unstubAllGlobals());

it("says voice typing is unavailable online when the browser has no speech recognition", async () => {
  vi.mocked(api.voiceStatus).mockResolvedValue(HOSTED);
  await show();
  expect(screen.getByRole("button", { name: "Speak" })).toBeDisabled();
  expect(screen.getByRole("status")).toHaveTextContent(HOSTED.note);
});

it("uses the browser online, says where audio may go, and hands back text to check", async () => {
  vi.stubGlobal("webkitSpeechRecognition", Fake);
  vi.mocked(api.voiceStatus).mockResolvedValue(HOSTED);
  const onText = await show();
  expect(screen.getByRole("status")).toHaveTextContent("may send the audio to its own provider");
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Speak" })); });
  expect(last.lang).toBe("en-IN");
  act(() => last.onresult?.({ results: [[{ transcript: "open a" }], [{ transcript: " bakery" }]] }));
  fireEvent.click(screen.getByRole("button", { name: /Stop recording/ }));
  expect(onText).toHaveBeenCalledWith("open a bakery");

  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Speak" })); });
  act(() => { last.onerror?.({ error: "network" }); last.onend?.(); });
  expect(screen.getByRole("status")).toHaveTextContent("speech service did not respond");
  expect(onText).toHaveBeenCalledTimes(1);
});

it("never uses the browser's service when the server is local", async () => {
  vi.stubGlobal("webkitSpeechRecognition", Fake);
  vi.mocked(api.voiceStatus).mockResolvedValue({ ...HOSTED, browser: false, note: "Local speech recognition is not set up." });
  await show();
  expect(screen.getByRole("button", { name: "Speak" })).toBeDisabled();
});
