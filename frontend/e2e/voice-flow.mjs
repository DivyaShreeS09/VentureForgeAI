// Real-browser check of local speech input and spoken replies.
//
//   node e2e/voice-flow.mjs <frontend-url> <api-base-url> <clip.wav> <output-dir>
//
// Chrome's fake microphone plays <clip.wav> (16-bit PCM). Needs the voice environment
// (backend/scripts/voice_setup.py), a backend with an isolated database, Ollama and Chrome.
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const [FRONT, API, CLIP, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: voice-flow.mjs <frontend> <api> <clip.wav> <outdir>");
mkdirSync(OUT, { recursive: true });

const PASSWORD = "Correct-Horse-9";
const email = `voice-${Date.now().toString(36)}@example.com`;
const results = [];
const problems = [];
const notes = [];
const check = (c, m) => {
  if (!c) throw new Error(m);
};

const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
  args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-audio-capture=${CLIP}`],
});
const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, permissions: ["microphone"] });
const page = await context.newPage();
page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
page.on("console", (m) => {
  if (m.type() === "error" && !/Failed to load resource/.test(m.text())) problems.push(`console: ${m.text().slice(0, 200)}`);
});
const outside = [];
page.on("request", (r) => {
  const host = new URL(r.url()).hostname;
  if (!["localhost", "127.0.0.1", ""].includes(host)) outside.push(host);
});

async function step(name, fn) {
  try {
    await fn();
    results.push(true);
    console.log(`PASS  ${name}`);
  } catch (error) {
    results.push(false);
    console.log(`FAIL  ${name}\n      ${String(error).split("\n")[0]}`);
    await page.screenshot({ path: `${OUT}/fail-${results.length}.png`, fullPage: true }).catch(() => {});
  }
}
const api = (method, path, body) =>
  page.evaluate(
    async ({ API, method, path, body }) => {
      const me = await fetch(`${API}/auth/me`, { credentials: "include" });
      const csrf = me.ok ? (await me.json()).csrf_token : "";
      const r = await fetch(`${API}${path}`, { method, credentials: "include", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: body ? JSON.stringify(body) : undefined });
      return { status: r.status, json: await r.json().catch(() => null) };
    },
    { API, method, path, body },
  );
const box = () => page.getByPlaceholder(/Write a message/);
let venture;

await step("sign up and open the assistant", async () => {
  await page.goto(`${FRONT}/sign-in`);
  const made = await api("POST", "/auth/register", { email, password: PASSWORD, display_name: "Voice Tester", role: "founder", age_group: "adult" });
  check(made.status === 201, `register ${made.status}`);
  const v = await api("POST", "/startups", { name: "Voice cafe", description: "A small cafe serving filter coffee near a college" });
  venture = v.json.id;
  await page.goto(`${FRONT}/ventures/${venture}/assistant`);
  await page.getByRole("button", { name: "Speak" }).waitFor();
});

await step("record, transcribe locally, and leave the text for the person to check", async () => {
  await page.getByLabel("Spoken language").selectOption("en");
  const started = Date.now();
  await page.getByRole("button", { name: "Speak" }).click();
  await page.waitForTimeout(8000);
  await page.getByRole("button", { name: /Stop recording/ }).click();
  await page.getByText("Check the text and correct it before sending.").waitFor({ timeout: 180_000 });
  const text = await box().inputValue();
  check(text.length > 10, `transcript: "${text}"`);
  notes.push(`transcript: ${text}`);
  notes.push(`8 s recording to transcript: ${((Date.now() - started - 8000) / 1000).toFixed(1)} s`);
  check((await page.getByRole("log").locator("p.whitespace-pre-wrap").count()) === 0, "the transcript was sent on its own");
  await page.screenshot({ path: `${OUT}/transcript.png` });
});

await step("cancel discards the recording", async () => {
  await box().fill("");
  await page.getByRole("button", { name: "Speak" }).click();
  await page.waitForTimeout(1500);
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await page.getByRole("button", { name: "Speak" }).waitFor();
  check((await box().inputValue()) === "", "a cancelled recording still produced text");
});

await step("a reply can be read aloud with an installed voice", async () => {
  await box().fill("In one short sentence, what is break-even?");
  await box().press("Enter");
  const read = page.getByRole("button", { name: "Read aloud" });
  const none = page.getByText(/No voice for this language is installed/);
  await read.or(none).first().waitFor({ timeout: 180_000 });
  const local = await page.evaluate(() => window.speechSynthesis.getVoices().filter((v) => v.localService).map((v) => `${v.name} (${v.lang})`));
  notes.push(`local voices in this Chrome: ${local.join("; ") || "none"}`);
  if (await read.count()) {
    // Listen to the speech engine itself: what it was given and whether it finished.
    await page.evaluate(() => {
      window.__spoken = { words: 0 };
      const speak = window.speechSynthesis.speak.bind(window.speechSynthesis);
      window.speechSynthesis.speak = (u) => {
        const started = performance.now();
        const log = window.__spoken;
        u.addEventListener("start", () => Object.assign(log, { started: true, text: u.text, voice: u.voice?.name }));
        u.addEventListener("boundary", () => (log.words += 1));
        u.addEventListener("error", (e) => (log.error = e.error));
        u.addEventListener("end", () => (log.seconds = (performance.now() - started) / 1000));
        speak(u);
      };
    });
    await read.first().click();
    await page.waitForFunction(() => window.__spoken.seconds || window.__spoken.error, null, { timeout: 90_000 });
    const spoken = await page.evaluate(() => window.__spoken);
    check(spoken.started && !spoken.error && spoken.seconds > 1 && spoken.words > 3, `speech: ${JSON.stringify(spoken)}`);
    notes.push(`spoken aloud by ${spoken.voice ?? "the default voice"}: ${spoken.words} word events in ${spoken.seconds.toFixed(1)} s for ${spoken.text.length} characters`);
    await read.first().click();
    await page.getByRole("button", { name: "Stop reading" }).click();
    check(!(await page.evaluate(() => window.speechSynthesis.speaking)), "still speaking after Stop");
  }
  await page.screenshot({ path: `${OUT}/reply.png` });
});

await step("delete the temporary account", async () => {
  const gone = await api("POST", "/auth/delete-account", { password: PASSWORD });
  check(gone.status === 204, `delete ${gone.status}`);
});

await browser.close();
for (const n of notes) console.log(n);
console.log(`requests to other hosts: ${[...new Set(outside)].join(", ") || "none"}`);
console.log(problems.length ? problems.join("\n") : "no browser errors");
const passed = results.filter(Boolean).length;
console.log(`${passed}/${results.length} steps passed; ${problems.length} unexpected browser problem(s)`);
process.exit(passed < results.length || problems.length ? 1 : 0);
