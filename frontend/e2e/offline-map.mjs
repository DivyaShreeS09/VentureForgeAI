// Real-browser check that the location map draws with the internet cut off for the browser.
//
//   node e2e/offline-map.mjs <frontend-url> <api-base-url> <output-dir>
//
// Needs imported geographic data, a built basemap (scripts/build_basemap.py), a backend with
// an isolated database and Chrome. Every request to another host is blocked and recorded.
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const [FRONT, API, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: offline-map.mjs <frontend> <api> <outdir>");
mkdirSync(OUT, { recursive: true });

const PASSWORD = "Correct-Horse-9";
const email = `map-${Date.now().toString(36)}@example.com`;
const check = (c, m) => {
  if (!c) throw new Error(m);
};

const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-angle=d3d11", "--enable-gpu"] });
const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
const blocked = [];
await context.route(/^https?:\/\/(?!localhost|127\.0\.0\.1)/, (route) => {
  blocked.push(new URL(route.request().url()).hostname);
  return route.abort();
});
const page = await context.newPage();
const problems = [];
page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
page.on("console", (m) => {
  if (m.type() === "error" && !/Failed to load resource/.test(m.text())) problems.push(`console: ${m.text().slice(0, 200)}`);
});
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

let failed = false;
try {
  await page.goto(`${FRONT}/sign-in`);
  const made = await api("POST", "/auth/register", { email, password: PASSWORD, display_name: "Map Tester", role: "founder", age_group: "adult" });
  check(made.status === 201, `register ${made.status}`);
  const venture = await api("POST", "/startups", { name: "Map cafe", description: "A cafe near a college in Chennai for students." });
  await page.goto(`${FRONT}/ventures/${venture.json.id}/plan?tab=location`);
  await page.getByLabel("Area 1").fill("Adyar, Chennai, India");
  await page.getByLabel("Area 2").fill("T Nagar, Chennai, India");
  await page.getByText("More to look for, preferences and saving").click();
  await page.getByLabel("Your business, in a sentence").fill("A cafe near a college for students");
  await page.getByRole("button", { name: "Suggest kinds of place" }).click();
  await page.getByRole("button", { name: /Remove Cafe/ }).first().waitFor({ timeout: 60_000 });
  const started = Date.now();
  await page.getByRole("button", { name: "Search the map" }).click();
  await page.getByText("What is mapped in each area").waitFor({ timeout: 150_000 });
  console.log(`two-area search: ${((Date.now() - started) / 1000).toFixed(1)} s`);
  const shown = Date.now();
  await page.locator('[data-map-source="offline"]').waitFor({ timeout: 30_000 });
  await page.locator("canvas.maplibregl-canvas").waitFor();
  console.log(`basemap loaded and map created: ${((Date.now() - shown) / 1000).toFixed(1)} s`);
  await page.waitForTimeout(3000);
  check((await page.getByText(/The map could not be/).count()) === 0, "the map reported a drawing failure");
  await page.locator("canvas.maplibregl-canvas").scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${OUT}/offline-map.png` });
  check(blocked.length === 0, `the page tried to reach: ${[...new Set(blocked)].join(", ")}`);
  check(problems.length === 0, problems.join("; "));
  console.log("PASS  the map drew from local data with every other host blocked");
} catch (error) {
  failed = true;
  console.log(`FAIL  ${String(error).split("\n")[0]}`);
  await page.screenshot({ path: `${OUT}/fail.png`, fullPage: true }).catch(() => {});
} finally {
  const gone = await api("POST", "/auth/delete-account", { password: PASSWORD }).catch(() => ({ status: 0 }));
  console.log(`temporary account removed: ${gone.status === 204}`);
  await browser.close();
}
process.exit(failed ? 1 : 0);
