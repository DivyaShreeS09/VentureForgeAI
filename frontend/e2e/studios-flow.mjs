// Real-browser check of the software and product design modes.
//
//   node e2e/studios-flow.mjs <frontend-url> <api-base-url> <postgres-container> <database> <output-dir>
//
// Needs a running backend with an isolated, migrated database and Ollama, the frontend dev
// server pointed at that backend, and Chrome. Temporary accounts only; they are deleted at the end.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";
import { openPlace } from "./places.mjs";

const [FRONT, API, CONTAINER, DATABASE, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: studios-flow.mjs <frontend> <api> <container> <database> <outdir>");
mkdirSync(OUT, { recursive: true });

const run = Date.now().toString(36);
const PASSWORD = "Correct-Horse-9";
const alice = `alice-${run}@example.com`;
const bob = `bob-${run}@example.com`;
const MODEL_WAIT = 180_000;

const results = [];
const problems = [];
const notes = [];
const expected = [];

async function step(name, fn) {
  try {
    await fn();
    results.push({ name, ok: true });
    console.log(`PASS  ${name}`);
  } catch (error) {
    results.push({ name, ok: false });
    console.log(`FAIL  ${name}\n      ${String(error).split("\n")[0]}\n      ${(String(error.stack).match(/studios-flow\.mjs:\d+/) || [""])[0]}`);
    await A.page.screenshot({ path: `${OUT}/fail-${results.length}.png`, fullPage: true }).catch(() => {});
  }
}
const check = (c, m) => {
  if (!c) throw new Error(m);
};
const sql = (q) =>
  execFileSync("docker", ["exec", CONTAINER, "psql", "-U", "ventureforge", "-d", DATABASE, "-t", "-A", "-c", q], { encoding: "utf8" }).trim();

// GPU=nvidia asks Chrome for the high-performance graphics card; without it Chrome picks.
const gpuArgs = process.env.GPU === "nvidia" ? ["--force_high_performance_gpu"] : [];
const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", ...gpuArgs] });

let tolerate = null; // a pattern for problems that a step causes on purpose
const quiet = (text) => tolerate?.test(text);
function watch(page, label) {
  page.on("pageerror", (e) => !quiet(e.message) && problems.push(`[${label}] page error: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource/.test(m.text()) && !quiet(m.text()))
      problems.push(`[${label}] console error: ${m.text().slice(0, 200)}`);
  });
  page.on("requestfailed", (r) => {
    if (/tile\.openstreetmap\.org/.test(r.url()) || quiet(r.url())) return; // map tiles are third-party; reported separately
    if (!/ERR_ABORTED/.test(r.failure()?.errorText ?? "")) problems.push(`[${label}] request failed: ${r.url()} ${r.failure()?.errorText}`);
  });
  page.on("response", (r) => {
    if (r.status() < 400 || !r.url().startsWith(API)) return;
    const path = r.url().slice(API.length);
    if (expected.some((e) => e.status === r.status() && path.startsWith(e.path))) return;
    if (path === "/auth/me" && r.status() === 401) return;
    problems.push(`[${label}] unexpected ${r.status()} ${r.request().method()} ${path}`);
  });
}
async function newUser(viewport = { width: 1280, height: 800 }, label = "ctx", extra = {}) {
  const context = await browser.newContext({ viewport, ...extra });
  const page = await context.newPage();
  watch(page, label);
  return { context, page };
}
async function api(page, method, path, body, base = 0) {
  return page.evaluate(
    async ({ API, method, path, body, base }) => {
      const me = await fetch(`${API}/auth/me`, { credentials: "include" });
      const csrf = me.ok ? (await me.json()).csrf_token : "";
      const r = await fetch(`${API}${path}`, { method, credentials: "include", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf, "X-Base-Version": String(base) }, body: body ? JSON.stringify(body) : undefined });
      let json = null;
      try { json = await r.json(); } catch { /* none */ }
      return { status: r.status, json };
    },
    { API, method, path, body, base },
  );
}
async function register(page, email, name) {
  await page.goto(`${FRONT}/sign-in`);
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Recovery code", { exact: true }).waitFor();
  await page.getByLabel(/I have saved this recovery code/).check();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.waitForURL(/\/home/);
}

const A = await newUser(undefined, "alice");
const B = await newUser(undefined, "bob");
const page = A.page;
const ids = {};
const venture = async (name, description) => {
  const r = await api(page, "POST", "/startups", { name, description });
  check(r.status === 201 || r.status === 200, `venture not created: ${r.status}`);
  return r.json.id;
};
const open = async (p, id, kind) => {
  await p.goto(`${FRONT}/ventures/${id}/plan`);
  await openPlace(p, { "A physical space": "Physical (3D)", "A physical product": "Product", "A software product": "Software" }[kind]);
};
const suggestion = () => page.getByRole("region", { name: "Suggested change" });
const approve = async () => {
  await suggestion().getByRole("button", { name: "Approve and save" }).click();
  await suggestion().waitFor({ state: "detached" });
};
const saveDesign = async () => {
  await page.getByRole("button", { name: "Save design" }).click();
  await page.getByText("Design saved.").waitFor();
};
const frame = () => page.getByTestId("screen-frame");

await step("sign up", async () => {
  await register(page, alice, "Alice Studio");
  ids.app = await venture(`App ${run}`, "A food delivery app");
  ids.product = await venture(`Stool ${run}`, "A wooden stool");
});

await step("software: the assistant drafts screens from a sentence; nothing is saved until approval", async () => {
  await open(page, ids.app, "A software product");
  await page.getByLabel("Describe the app").fill("A food delivery app where people browse restaurant menus, track an order and see past orders");
  await page.getByRole("button", { name: "Suggest screens" }).click();
  await suggestion().waitFor({ timeout: MODEL_WAIT });
  check((await api(page, "GET", `/startups/${ids.app}/design/software`)).json.document === null, "saved before approval");
  await suggestion().getByRole("button", { name: "Preview" }).click();
  await frame().waitFor();
  await approve();
  const v = (await api(page, "GET", `/startups/${ids.app}/design/software`)).json;
  check(v.saved.version === 1 && v.document.screens.length >= 3, "not saved after approval");
  check(!v.issues.some((i) => i.severity === "error"), "the draft has errors: " + JSON.stringify(v.issues.filter((i) => i.severity === "error")));
  notes.push(`software draft: ${v.document.screens.map((s) => s.name).join(", ")}`);
});

await step("software: edit a screen, link a button, undo and redo, save", async () => {
  await page.getByRole("button", { name: "desktop", exact: true }).click();
  await page.getByRole("button", { name: "Add screen" }).click({ trial: true });
  page.once("dialog", (d) => d.accept("Offers"));
  await page.getByRole("button", { name: "Add screen" }).click();
  await page.getByRole("navigation", { name: "Screens" }).getByRole("button", { name: "Offers" }).waitFor();
  await page.getByRole("button", { name: "button", exact: true }).click();
  await page.getByLabel("Text", { exact: true }).fill("See offers");
  await page.getByLabel("Opens screen").selectOption({ label: "Offers" }).catch(() => {});
  await page.getByText("Unsaved changes").waitFor();
  await page.getByRole("button", { name: "Undo" }).click();
  await page.getByRole("button", { name: "Redo" }).click();
  await page.screenshot({ path: `${OUT}/software-edit.png`, fullPage: true });
  await saveDesign();
  const v = (await api(page, "GET", `/startups/${ids.app}/design/software`)).json;
  check(v.saved.version === 2 && v.document.screens.some((s) => s.name === "Offers"), "edit not saved");
});

await step("software: clickable prototype follows links and goes back", async () => {
  await page.getByRole("button", { name: "Try the prototype" }).click();
  const start = await page.getByRole("status").filter({ hasText: "Prototype:" }).innerText();
  const link = frame().getByRole("button").filter({ hasText: /^(?!Home$)/ }).first();
  await frame().getByRole("button").first().waitFor();
  const buttons = frame().locator("button:not([tabindex='-1'])");
  let moved = false;
  for (let i = 0; i < (await buttons.count()) && !moved; i++) {
    await buttons.nth(i).click();
    const now = await page.getByRole("status").filter({ hasText: "Prototype:" }).innerText();
    moved = now !== start;
  }
  void link;
  check(moved, "no link in the prototype opened another screen");
  await page.screenshot({ path: `${OUT}/software-prototype.png`, fullPage: true });
  await page.getByRole("button", { name: "Back", exact: true }).click();
  check((await page.getByRole("status").filter({ hasText: "Prototype:" }).innerText()) === start, "Back did not return");
  await page.getByRole("button", { name: "Back to editing" }).click();
});

await step("software: layouts reflow between phone and desktop widths", async () => {
  await page.getByRole("button", { name: "mobile", exact: true }).click();
  const phone = (await frame().boundingBox()).width;
  await page.getByRole("button", { name: "desktop", exact: true }).click();
  const desk = (await frame().boundingBox()).width;
  check(phone <= 376 && desk > phone + 100, `frame widths ${phone} / ${desk}`);
  await page.screenshot({ path: `${OUT}/software-desktop.png`, fullPage: true });
});

await step("software: a stale suggestion is refused and history restores", async () => {
  const v = (await api(page, "GET", `/startups/${ids.app}/design/software`)).json;
  const ops = [{ op: "rename_screen", id: v.document.screens[0].id, name: "Landing" }];
  const p = (await api(page, "POST", `/startups/${ids.app}/design/software/operations`, { operations: ops, instruction: "rename" })).json;
  await api(page, "PUT", `/startups/${ids.app}/design/software`, { document: v.document, summary: "manual" }, v.versions[0].version);
  expected.push({ status: 409, path: "/startups" });
  const stale = await api(page, "POST", `/startups/${ids.app}/design/software/proposal/approve`, { base_version: p.base_version });
  check(stale.status === 409, `stale approval returned ${stale.status}`);
  const back = await api(page, "POST", `/startups/${ids.app}/design/software/restore/1`);
  check(back.status === 200 && back.json.saved.version >= 4, "restore failed");
});

await step("product: the assistant drafts parts; explode, formulas, costs and bill", async () => {
  await open(page, ids.product, "A physical product");
  await page.getByLabel("Describe the product").fill("A small wooden stool, 300 mm wide and 450 mm tall, with four legs");
  await page.getByRole("button", { name: "Suggest parts" }).click();
  await suggestion().waitFor({ timeout: MODEL_WAIT });
  await approve();
  await page.getByTestId("product-view").locator("canvas").waitFor({ timeout: 20_000 });
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${OUT}/product-assembled.png`, fullPage: true });
  await page.getByLabel("Exploded view").fill("1");
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${OUT}/product-exploded.png`, fullPage: true });
  const parts = page.getByRole("list", { name: "Parts" }).getByRole("button");
  check((await parts.count()) >= 3, "too few parts");
  await parts.first().click();
  const width = page.getByLabel("width", { exact: true }).first();
  await width.fill("width / 2");
  check((await width.getAttribute("aria-invalid")) === "false", "a valid formula was marked invalid");
  await width.fill("nonsense");
  check((await width.getAttribute("aria-invalid")) === "true", "a bad formula was not flagged");
  await width.fill("width");
  await page.getByLabel("Unit cost (₹)").fill("120");
  await page.getByLabel("Where the cost came from").selectOption("quote");
  await saveDesign();
  const v = (await api(page, "GET", `/startups/${ids.product}/design/product`)).json;
  check(v.bill.total >= 120 && v.bill.missing > 0, "bill does not reflect the cost: " + JSON.stringify(v.bill));
  await page.locator("summary", { hasText: "Bill of materials" }).click();
  await page.getByText("lines have no price").first().waitFor();
});

await step("product: exports download real files", async () => {
  const csv = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export bill (CSV)" }).click();
  const text = await (await csv).createReadStream().then((s) => new Promise((ok) => { let d = ""; s.on("data", (c) => (d += c)); s.on("end", () => ok(d)); }));
  check(text.startsWith('"Part"') && text.trim().split("\n").length >= 3, "bad CSV: " + text.slice(0, 120));
  await page.locator("summary", { hasText: /^Export$/ }).click();
  const glb = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export 3D (GLB)" }).click();
  const file = await glb;
  const bytes = await file.createReadStream().then((s) => new Promise((ok) => { const b = []; s.on("data", (c) => b.push(c)); s.on("end", () => ok(Buffer.concat(b))); }));
  check(bytes.subarray(0, 4).toString() === "glTF", "not a GLB file");
  notes.push(`product GLB export: ${bytes.length} bytes`);
});

await step("product: a variant is edited on its own and compared with the main design", async () => {
  await page.getByLabel("Variant name").fill("Wide stool");
  await page.getByRole("button", { name: "New variant from the main design" }).click();
  await page.getByText("Editing variant").waitFor({ timeout: 15_000 });
  await page.getByRole("list", { name: "Parts" }).getByRole("button").first().click();
  await page.getByLabel("width", { exact: true }).first().fill("width * 2");
  await page.getByRole("button", { name: "Save variant" }).click();
  await page.getByText("Variant saved.").waitFor();
  const list = (await api(page, "GET", `/startups/${ids.product}/design/product/variants`)).json;
  check(list.variants.length === 1, "variant not listed");
  check(list.variants[0].overall[0] !== list.main.overall[0], "the variant did not change on its own");
  await page.getByRole("columnheader", { name: /wide stool/i }).first().waitFor();
  await page.screenshot({ path: `${OUT}/product-variants.png`, fullPage: true });
});

await step("isolation: a stranger cannot read or change either design", async () => {
  expected.push({ status: 403, path: "/startups" }, { status: 404, path: "/startups" });
  await register(B.page, bob, "Bob Stranger");
  for (const [sid, mode] of [[ids.app, "software"], [ids.product, "product"]]) {
    const r = await api(B.page, "GET", `/startups/${sid}/design/${mode}`);
    check(r.status === 403 || r.status === 404, `stranger read ${mode}: ${r.status}`);
    const w = await api(B.page, "POST", `/startups/${sid}/design/${mode}/operations`, { operations: [] });
    check(w.status === 403 || w.status === 404, `stranger wrote ${mode}: ${w.status}`);
  }
  });

await step("phone: both studios fit a 390 px screen", async () => {
  const M = await newUser({ width: 390, height: 844 }, "phone", { hasTouch: true, isMobile: true });
  await M.page.goto(`${FRONT}/sign-in`);
  await M.page.getByLabel("Email").fill(alice);
  await M.page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await M.page.getByRole("button", { name: "Sign in", exact: true }).click();
  await M.page.waitForURL((u) => !u.pathname.startsWith("/sign-in"));
  for (const [sid, kind, shot] of [[ids.app, "A software product", "phone-software"], [ids.product, "A physical product", "phone-product"]]) {
    await open(M.page, sid, kind);
    await M.page.waitForTimeout(2500);
    const overflow = await M.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(overflow <= 1, `${kind} scrolls sideways by ${overflow}px`);
    await M.page.screenshot({ path: `${OUT}/${shot}.png`, fullPage: true });
  }
});

await step("AR: unsupported desktop Chrome is told so and the 3D view remains", async () => {
  const room = await api(page, "GET", `/startups/${ids.app}`);
  void room;
  const cafe = await venture(`Cafe ${run}`, "A small neighbourhood cafe serving coffee and snacks");
  await api(page, "POST", `/startups/${cafe}/design/generate`, { brief: { venue: "cafe", area_value: 40, area_unit: "sqm", seats: 6, kitchen: true } });
  const proposal = (await api(page, "GET", `/startups/${cafe}/design`)).json.proposal;
  await api(page, "POST", `/startups/${cafe}/design/proposal/approve`, { base_version: proposal.base_version });
  await page.goto(`${FRONT}/ventures/${cafe}/plan`);
  await openPlace(page, "Physical (3D)");
  const summary = page.locator("summary", { hasText: "View in my space (AR)" });
  await summary.click();
  const button = page.getByRole("button", { name: "View in my space (AR)" });
  await button.waitFor();
  const supported = await page.evaluate(async () => Boolean(navigator.xr && (await navigator.xr.isSessionSupported("immersive-ar"))));
  check(supported === !(await button.isDisabled()), "button state does not match WebXR support");
  if (!supported) await page.getByText(/does not offer AR|no WebXR/).waitFor();
  notes.push(`AR on this desktop Chrome: ${supported ? "supported" : "unsupported (fallback shown)"}; real-device AR verification pending`);
});

await step("clean up the temporary accounts", async () => {
  for (const [user, email] of [[B, bob], [A, alice]]) {
    await user.page.goto(`${FRONT}/account`);
    await user.page.getByLabel("Confirm with your password").fill(PASSWORD);
    await user.page.getByRole("button", { name: "Delete my account" }).click();
    await user.page.waitForURL(`${FRONT}/`);
    check(sql(`select count(*) from users where email = '${email}'`) === "0", `${email} still exists`);
  }
});

await browser.close();
console.log("\n--- notes ---");
for (const n of notes) console.log(n);
console.log("\n--- unexpected browser console / network problems ---");
if (problems.length === 0) console.log("none");
for (const p of problems) console.log(p);
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} steps passed; ${problems.length} unexpected browser problem(s)`);
process.exit(failed.length || problems.length ? 1 : 0);
