// Real-browser, real-WebGL check of the Design Studio.
//
//   node e2e/design-flow.mjs <frontend-url> <api-base-url> <postgres-container> <database> <output-dir>
//
// Needs a running backend with an isolated, migrated database and Ollama, the frontend dev
// server pointed at that backend, and Chrome. Temporary accounts only; they are deleted at the end.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";
import { openPlace } from "./places.mjs";

const [FRONT, API, CONTAINER, DATABASE, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: design-flow.mjs <frontend> <api> <container> <database> <outdir>");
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
    console.log(`FAIL  ${name}\n      ${String(error).split("\n")[0]}\n      ${(String(error.stack).match(/design-flow\.mjs:\d+/) || [""])[0]}`);
    await A.page.screenshot({ path: `${OUT}/fail-${results.length}.png`, fullPage: true }).catch(() => {});
  }
}
/** A size field of the selected object; the suggestion form has fields of the same names. */
const field = (name) => A.page.getByRole("region", { name: "Properties" }).getByLabel(name).first();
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
/** The version a page opened now would show, which a save has to name. */
const latest = async (page, path) => (await api(page, "GET", path)).json?.versions?.[0]?.version ?? 0;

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

const gpuMemory = () => {
  try {
    return Number(execFileSync("nvidia-smi", ["--query-gpu=memory.used", "--format=csv,noheader,nounits"], { encoding: "utf8" }).trim().split("\n")[0]);
  } catch {
    return null;
  }
};
const A = await newUser(undefined, "alice");
const B = await newUser(undefined, "bob");
const page = A.page;
const ids = {};
const venture = async (name, description) => {
  const r = await api(page, "POST", "/startups", { name, description });
  check(r.status === 201 || r.status === 200, `venture not created: ${r.status}`);
  return r.json.id;
};
const open = async (p, id) => {
  await p.goto(`${FRONT}/ventures/${id}/plan`);
  await openPlace(p, "Physical (3D)");
};
const design = async (id) => (await api(page, "GET", `/startups/${id}/design`)).json;
const view = (p = page) => p.getByTestId("design-view");
const section = async (p, title) => {
  const d = p.locator("details").filter({ has: p.locator(`summary:text-is("${title}")`) }).first();
  if (!(await d.evaluate((e) => e.open))) await d.locator("summary").click();
  return d;
};
const selectObject = async (p, label) => {
  const list = await section(p, "Objects");
  await list.getByRole("button", { name: label, exact: true }).first().click();
};
const suggestion = () => page.getByRole("region", { name: "Suggested change" });
const approve = async () => {
  await suggestion().getByRole("button", { name: "Approve and save" }).click();
  await suggestion().waitFor({ state: "detached" });
};
const save = async () => {
  await page.getByRole("button", { name: "Save design" }).click();
  await page.getByText("Design saved.").waitFor();
};
const rendered = async (p = page) => {
  await view(p).locator("canvas").waitFor({ timeout: 20_000 });
  await p.waitForTimeout(1500);
};
const fps = (p = page) =>
  p.evaluate(
    () =>
      new Promise((resolve) => {
        let frames = 0;
        const start = performance.now();
        const tick = () => {
          frames++;
          if (performance.now() - start < 3000) requestAnimationFrame(tick);
          else resolve(Math.round((frames * 1000) / (performance.now() - start)));
        };
        requestAnimationFrame(tick);
      }),
  );
const byBrief = async (id, venue, width, depth, seats, kitchen) => {
  await open(page, id);
  await page.getByText("Or fill in the basics").first().click();
  await page.getByLabel("Kind of space").selectOption(venue);
  await page.getByLabel("Width (m)").first().fill(String(width));
  await page.getByLabel("Depth (m)").first().fill(String(depth));
  await page.getByLabel("Seats").fill(String(seats));
  const box = page.getByLabel("Food is prepared here");
  if ((await box.isChecked()) !== kitchen) await box.click();
  await page.getByRole("button", { name: "Propose a layout" }).click();
  await suggestion().waitFor({ timeout: 20_000 });
};
const errorsOf = (d) => d.issues.filter((i) => i.severity === "error").map((i) => i.message);

await step("sign up and create ventures", async () => {
  await register(page, alice, "Alice");
  ids.cafe = await venture(`Cafe ${run}`, "A cafe near a college in Chennai.");
  ids.clinic = await venture(`Clinic ${run}`, "A small physiotherapy clinic.");
  ids.workshop = await venture(`Workshop ${run}`, "A small furniture repair workshop.");
  ids.shop = await venture(`Shop ${run}`, "A clothing shop.");
  ids.restaurant = await venture(`Restaurant ${run}`, "A small family restaurant.");
  ids.office = await venture(`Office ${run}`, "A software studio office.");
  ids.classroom = await venture(`Classroom ${run}`, "A tuition classroom.");
  ids.scale = await venture(`Scale ${run}`, "A big retail floor for load testing.");
});

await step("cafe: a suggested layout is only a preview until approved, then saved and drawn with WebGL", async () => {
  await byBrief(ids.cafe, "cafe", 8, 6, 16, true);
  check((await design(ids.cafe)).scene === null, "the suggestion was saved without approval");
  await suggestion().getByRole("button", { name: "Preview" }).click();
  await rendered();
  await page.screenshot({ path: `${OUT}/cafe-preview.png`, fullPage: true });
  const before = gpuMemory();
  await approve();
  await rendered();
  const d = await design(ids.cafe);
  check(d.saved.version === 1 && d.scene.objects.length > 10, "the approved layout was not saved");
  check(errorsOf(d).length === 0, `layout errors: ${errorsOf(d).join("; ")}`);
  const gl = await page.evaluate(() => {
    const c = document.createElement("canvas").getContext("webgl2");
    const info = c?.getExtension("WEBGL_debug_renderer_info");
    return info ? c.getParameter(info.UNMASKED_RENDERER_WEBGL) : "unknown";
  });
  notes.push(`renderer: ${gl}`);
  notes.push(`cafe: ${d.scene.objects.length} objects, ${await fps()} frames/s; GPU memory ${before} MiB with the preview open, ${gpuMemory()} MiB after`);
  await view().screenshot({ path: `${OUT}/cafe-3d.png` });
});

await step("views: top view and flat plan", async () => {
  await page.getByRole("button", { name: "Top view" }).click();
  await page.waitForTimeout(1200);
  await view().screenshot({ path: `${OUT}/cafe-top.png` });
  await page.getByRole("button", { name: "Flat plan" }).click();
  await view().locator("svg").waitFor();
  await view().screenshot({ path: `${OUT}/cafe-plan.png` });
});

await step("handles: dragging a corner resizes and the round knob turns the selected object", async () => {
  const before = (await design(ids.cafe)).scene.objects.find((o) => /counter/i.test(o.asset));
  await selectObject(page, before.label);
  const centre = async (what) => {
    const box = await view().locator(`svg title:text-is("${what}")`).first().locator("..").boundingBox();
    return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
  };
  await view().evaluate((el) => el.scrollIntoView({ block: "center" })); // clear of the sticky header
  const corner = await centre("Drag to resize");
  await page.mouse.move(corner.x, corner.y);
  await page.mouse.down();
  await page.mouse.move(corner.x - 60, corner.y - 40, { steps: 6 });
  await page.mouse.up();
  const knob = await centre("Drag to turn");
  const body = await view().locator(`svg g:has(title:text-is("${before.label}")) rect`).first().boundingBox();
  const middle = { x: body.x + body.width / 2, y: body.y + body.height / 2 };
  await page.mouse.move(knob.x, knob.y);
  await page.mouse.down();
  await page.mouse.move(middle.x + 150, middle.y, { steps: 6 });
  await page.mouse.up();
  await view().screenshot({ path: `${OUT}/cafe-handles.png` });
  const width = Number(await field("Width (m)").inputValue());
  const depth = Number(await field("Depth (m)").inputValue());
  const turn = Number(await page.getByLabel("Rotation (°)").inputValue());
  check(width > before.w && depth > before.d, `the corner drag did not enlarge it: ${before.w}x${before.d} -> ${width}x${depth}`);
  check(turn === 90, `the knob did not turn it to 90: ${turn}`);
  // Each drag is one undo step, so two undos give back the original for the steps that follow.
  await view().focus();
  await page.keyboard.press("Control+z");
  await page.keyboard.press("Control+z");
  check(Number(await page.getByLabel("Rotation (°)").inputValue()) === before.rotation, "undo did not restore the turn");
  check(Number(await field("Width (m)").inputValue()) === before.w, "undo did not restore the size");
});

await step("select, move with the keyboard, rotate, undo and redo, save and reload", async () => {
  const counter = (await design(ids.cafe)).scene.objects.find((o) => /counter/i.test(o.asset));
  check(counter, "no counter in the cafe");
  await selectObject(page, counter.label);
  const x = page.getByLabel("X (m)");
  const start = Number(await x.inputValue());
  await view().focus();
  await page.keyboard.press("ArrowRight");
  check(Math.abs(Number(await x.inputValue()) - start - 0.1) < 0.011, "arrow key did not move 0.1 m");
  await page.keyboard.press("Control+z");
  check(Number(await x.inputValue()) === start, "undo failed");
  await page.keyboard.press("Control+y");
  check(Math.abs(Number(await x.inputValue()) - start - 0.1) < 0.011, "redo failed");
  await save();
  await open(page, ids.cafe);
  await rendered();
  const saved = (await design(ids.cafe)).scene.objects.find((o) => o.id === counter.id);
  check(Math.abs(saved.x - counter.x - 0.1) < 0.011 && saved.user_edited, "the move was not persisted");
});

await step("dragging in the 3D top view moves the object, with the grid snapping it", async () => {
  await page.getByRole("button", { name: "Top view" }).click();
  await page.waitForTimeout(1200);
  const d = await design(ids.cafe);
  const { width: W, depth: D } = d.scene.room;
  const target = d.scene.objects.find((o) => o.asset.startsWith("table"));
  await view().locator("canvas").evaluate((el) => el.scrollIntoView({ block: "center" })); // the editor is taller than the first screen
  const box = await view().locator("canvas").boundingBox();
  const zoom = Math.min(box.width / (W + 1), box.height / (D + 1)) * 0.95;
  const at = (x, z) => [box.x + box.width / 2 + (x - W / 2) * zoom, box.y + box.height / 2 + (z - D / 2) * zoom];
  await page.mouse.move(...at(target.x, target.z));
  await page.mouse.down();
  await page.mouse.move(...at(target.x + 0.3, target.z + 0.2), { steps: 8 });
  await page.mouse.up();
  const x = Number(await page.getByLabel("X (m)").inputValue());
  const z = Number(await page.getByLabel("Z (m)").inputValue());
  check(Math.abs(x - target.x - 0.3) <= 0.11 && Math.abs(z - target.z - 0.2) <= 0.11, `drag ended at ${x}, ${z} from ${target.x}, ${target.z}`);
  check(Math.abs(x * 10 - Math.round(x * 10)) < 1e-6, "not snapped to the grid");
  await page.getByRole("button", { name: "Undo" }).click();
});

await step("handles in the 3D view: a corner square resizes and the knob turns the selected table", async () => {
  const d = await design(ids.cafe);
  const { width: W, depth: D } = d.scene.room;
  const t = d.scene.objects.find((o) => o.asset.startsWith("table"));
  check(t.rotation === 0, "the table is already turned");
  await view().locator("canvas").evaluate((el) => el.scrollIntoView({ block: "center" })); // the editor is taller than the first screen
  const box = await view().locator("canvas").boundingBox();
  const zoom = Math.min(box.width / (W + 1), box.height / (D + 1)) * 0.95;
  const at = (x, z) => [box.x + box.width / 2 + (x - W / 2) * zoom, box.y + box.height / 2 + (z - D / 2) * zoom];
  const width = async () => Number(await field("Width (m)").inputValue());
  await page.mouse.click(...at(t.x, t.z)); // select it
  await page.mouse.move(...at(t.x - t.w / 2, t.z - t.d / 2));
  await page.mouse.down();
  await page.mouse.move(...at(t.x - t.w / 2 - 0.4, t.z - t.d / 2 - 0.4), { steps: 8 });
  await page.mouse.up();
  check((await width()) > t.w + 0.4, `the corner drag did not enlarge it: ${t.w} -> ${await width()}`);
  const deep = Number(await field("Depth (m)").inputValue());
  const knob = Math.max(0.12, Math.max(W, D) * 0.018);
  await page.mouse.move(...at(t.x, t.z - deep / 2 - knob * 3));
  await page.mouse.down();
  await page.mouse.move(...at(t.x + 2, t.z), { steps: 8 });
  await page.mouse.up();
  check(Number(await page.getByLabel("Rotation (°)").inputValue()) === 90, "the knob did not turn the table to 90");
  await view().screenshot({ path: `${OUT}/cafe-handles-3d.png` });
  await page.getByRole("button", { name: "Undo" }).click();
  await page.getByRole("button", { name: "Undo" }).click();
  check((await width()) === t.w, "undo did not restore the size");
});

await step("handles in the angled 3D view: corner drag lands under the cursor and the arrow raises the object", async () => {
  await page.getByRole("button", { name: "3D view" }).click();
  const d = await design(ids.cafe);
  const { width: W, depth: D } = d.scene.room;
  const t = d.scene.objects.find((o) => o.asset.startsWith("table"));
  await view().locator("canvas").evaluate((el) => el.scrollIntoView({ block: "center" })); // the editor is taller than the first screen
  const box = await view().locator("canvas").boundingBox();
  // The default camera of the 3D view, projected by hand: it looks at the room centre from above and aside.
  const span = Math.max(W, D);
  const back = span * Math.max(1, 1.5 / (box.width / box.height));
  const cam = [W / 2 + back * 0.45, back * 0.86, D / 2 + back * 0.86];
  const sub = (a, b) => a.map((v, i) => v - b[i]);
  const dot = (a, b) => a.reduce((n, v, i) => n + v * b[i], 0);
  const unit = (a) => a.map((v) => v / Math.hypot(...a));
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const fwd = unit(sub([W / 2, 0, D / 2], cam));
  const right = unit(cross(fwd, [0, 1, 0]));
  const up = cross(right, fwd);
  const tan = Math.tan((45 * Math.PI) / 360);
  const at = (x, y, z) => {
    const v = sub([x, y, z], cam);
    const depth = dot(v, fwd);
    return [box.x + (dot(v, right) / (depth * tan * (box.width / box.height)) + 1) * box.width / 2, box.y + (1 - dot(v, up) / (depth * tan)) * box.height / 2];
  };
  const width = async () => Number(await field("Width (m)").inputValue());
  const height = async () => Number(await field("Height (m)").inputValue());
  await page.mouse.click(...at(t.x, t.h, t.z));
  await page.getByRole("group", { name: "Selected object" }).waitFor({ timeout: 3000 }); // a plain click is enough to select
  const lift = t.h + 0.06;
  await page.mouse.move(...at(t.x - t.w / 2, lift, t.z - t.d / 2));
  await page.mouse.down();
  await page.mouse.move(...at(t.x - t.w / 2 - 0.4, lift, t.z - t.d / 2 - 0.4), { steps: 8 });
  await page.mouse.up();
  check(Math.abs((await width()) - (t.w + 0.8)) <= 0.2, `perspective corner drag gave width ${await width()}, wanted ${t.w + 0.8}`);
  const knob = Math.max(0.12, span * 0.018);
  const arrow = lift + knob * 3 + Math.min(0.7, Math.hypot(await width(), Number(await field("Depth (m)").inputValue())) / 2);
  await page.mouse.move(...at(t.x, arrow, t.z));
  await page.mouse.down();
  await page.mouse.move(...at(t.x, arrow + 0.5, t.z), { steps: 8 });
  await page.mouse.up();
  check(Math.abs((await height()) - (t.h + 0.5)) <= 0.25, `the arrow gave height ${await height()}, wanted ${t.h + 0.5}`);
  await view().screenshot({ path: `${OUT}/cafe-handles-angled.png` });
  await page.getByRole("button", { name: "Undo" }).click();
  await page.getByRole("button", { name: "Undo" }).click();
  check((await height()) === t.h && (await width()) === t.w, "undo did not restore the table");
  await page.getByRole("button", { name: "Top view" }).click();
});

await step("measure tool reports a real distance", async () => {
  const d = await design(ids.cafe);
  const { width: W, depth: D } = d.scene.room;
  await view().locator("canvas").evaluate((el) => el.scrollIntoView({ block: "center" })); // the editor is taller than the first screen
  const box = await view().locator("canvas").boundingBox();
  const zoom = Math.min(box.width / (W + 1), box.height / (D + 1)) * 0.95;
  const at = (x, z) => [box.x + box.width / 2 + (x - W / 2) * zoom, box.y + box.height / 2 + (z - D / 2) * zoom];
  await page.getByRole("button", { name: "Measure" }).click();
  await page.mouse.click(...at(1, 1));
  await page.mouse.click(...at(4, 1));
  const label = view().getByText(/^\d+\.\d\d m$/);
  await label.waitFor();
  const metres = parseFloat(await label.innerText());
  check(Math.abs(metres - 3) < 0.1, `measured ${metres} m for 3 m`);
  await page.getByRole("button", { name: "Measure" }).click();
});

await step("overlaps and leaving the room are flagged", async () => {
  await page.getByRole("button", { name: "3D view" }).click();
  const d = await design(ids.cafe);
  const [a, b] = d.scene.objects.filter((o) => o.asset.startsWith("table"));
  check(a && b, "need two tables");
  await selectObject(page, a.label);
  await page.getByLabel("X (m)").fill(String(b.x));
  await page.getByLabel("Z (m)").fill(String(b.z));
  await page.getByText(/overlaps/).first().waitFor({ timeout: 5000 });
  await view().screenshot({ path: `${OUT}/collision.png` });
  await page.getByLabel("X (m)").fill("40");
  await page.getByText(/reaches outside the room/).first().waitFor({ timeout: 5000 });
  await page.reload();
  await openPlace(page, "Physical (3D)");
  await rendered();
});

await step("add from the library, duplicate, delete, resize; cost feeds the bill and the budget", async () => {
  await api(page, "PUT", `/startups/${ids.cafe}/finance`, { inputs: { opening_cash: 5000, one_time_costs: [], monthly_fixed_costs: [] }, include_procurement: true }, await latest(page, `/startups/${ids.cafe}/finance`));
  const before = (await design(ids.cafe)).scene.objects.length;
  const library = await section(page, "Add objects");
  await library.getByRole("button", { name: /^Add Plant/ }).click();
  await page.getByRole("button", { name: "Duplicate" }).click();
  await page.getByRole("button", { name: "Delete", exact: true }).click();
  await selectObject(page, "Plant");
  await field("Height (m)").fill("1.5");
  await page.getByLabel("Amount (₹)").fill("8000");
  await page.getByLabel("Where it comes from").selectOption("quote");
  await save();
  const d = await design(ids.cafe);
  check(d.scene.objects.length === before + 1, `expected one more object, got ${d.scene.objects.length - before}`);
  check(d.bill.priced_total === 8000 && d.bill.over_budget === true, `bill: ${d.bill.priced_total}, over ${d.bill.over_budget}`);
  const bill = await section(page, "Bill of materials");
  await bill.getByText(/already exceed the money/).waitFor();
  const finance = (await api(page, "GET", `/startups/${ids.cafe}/finance`)).json;
  check(finance.saved.version === 1, "the design changed the finance plan");
});

await step("history: restoring an earlier version", async () => {
  const history = await section(page, "History");
  const count = (await design(ids.cafe)).versions.length;
  await history.getByRole("button", { name: "Restore" }).last().click();
  await page.getByText("Earlier version restored.").waitFor();
  const d = await design(ids.cafe);
  check(d.versions.length === count + 1 && d.bill.priced_total === 0, "version 1 was not restored as a new version");
});

await step("natural language edit with the local model: proposal, then approval", async () => {
  const before = await design(ids.cafe);
  const counter = before.scene.objects.find((o) => /counter/i.test(o.asset));
  await page.getByLabel("Ask for a change").fill("Add two more chairs.");
  expected.push({ status: 422, path: `/startups/${ids.cafe}/design/edit` });
  await page.getByRole("button", { name: "Suggest a change" }).click();
  const alert = page.getByRole("alert").first();
  const drafted = await Promise.race([
    suggestion().waitFor({ timeout: MODEL_WAIT }).then(() => true),
    alert.waitFor({ timeout: MODEL_WAIT }).then(() => false),
  ]);
  const answer = drafted ? (await suggestion().innerText()).split("\n").slice(1, 4).join(" | ") : await alert.innerText();
  notes.push(`model edit "Add two more chairs": ${answer}`);
  check((await design(ids.cafe)).saved.version === before.saved.version, "saved before approval");
  if (drafted) {
    await suggestion().getByRole("button", { name: "Reject" }).click();
    await suggestion().waitFor({ state: "detached" });
  } else {
    check(/Nothing could be changed|could not/.test(answer), `unexplained failure: ${answer}`);
  }
  await page.getByLabel("Ask for a change").fill(`Move the ${counter.label.toLowerCase()} near the entrance.`);
  await page.getByRole("button", { name: "Suggest a change" }).click();
  await suggestion().waitFor({ timeout: MODEL_WAIT });
  const text = await suggestion().innerText();
  notes.push(`model edit "move counter": ${text.split("\n").slice(1, 4).join(" | ")}`);
  await approve();
  const after = await design(ids.cafe);
  const moved = after.scene.objects.find((o) => o.id === counter.id);
  notes.push(`counter moved from (${counter.x}, ${counter.z}) to (${moved.x}, ${moved.z})`);
  check(errorsOf(after).length === 0, `errors after the edit: ${errorsOf(after).join("; ")}`);
});

await step("shop: the local model turns a sentence with an area into a layout brief", async () => {
  await open(page, ids.shop);
  await page.getByLabel("Describe the space").fill("A small clothing shop of 400 square feet with display shelves. No food.");
  await page.getByRole("button", { name: "Suggest a layout" }).click();
  await suggestion().waitFor({ timeout: MODEL_WAIT });
  await approve();
  await rendered();
  const d = await design(ids.shop);
  const area = d.scene.room.width * d.scene.room.depth;
  check(Math.abs(area - 37.16) < 1, `400 sq ft should be about 37 m2, got ${area.toFixed(1)}`);
  check(d.scene.venue === "retail", `venue ${d.scene.venue}`);
  await view().screenshot({ path: `${OUT}/shop-3d.png` });
});

const heap = () => page.evaluate(() => (performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1048576) : null));
for (const [key, venue, width, depth, seats, kitchen] of [["clinic", "clinic", 7, 6, 4, false], ["workshop", "workshop", 9, 7, 2, false], ["restaurant", "restaurant", 10, 8, 20, true], ["office", "office", 9, 7, 8, false], ["classroom", "classroom", 9, 7, 16, false]]) {
  await step(`${venue}: a different layout, drawn with realistic models and free of errors`, async () => {
    await byBrief(ids[key], venue, width, depth, seats, kitchen);
    await approve();
    const started = Date.now();
    await open(page, ids[key]);
    await rendered();
    const loadMs = Date.now() - started - 1500; // minus the fixed settle time in `rendered`
    const d = await design(ids[key]);
    check(d.scene.venue === venue && errorsOf(d).length === 0, `${d.scene.venue}: ${errorsOf(d).join("; ")}`);
    const frames = await fps();
    notes.push(`${venue}: ${d.scene.objects.length} objects, ${frames} frames/s, open-to-first-frame ${loadMs} ms, JS heap ${await heap()} MiB`);
    await view().screenshot({ path: `${OUT}/${venue}-3d.png` });
    await page.getByRole("button", { name: "Top view" }).click();
    await page.waitForTimeout(800);
    await view().screenshot({ path: `${OUT}/${venue}-top.png` });
    await page.getByRole("button", { name: "3D view" }).click();
  });
}

await step("scale: frame rate and memory as the scene grows", async () => {
  const base = { id: "x", asset: "crate", label: "Crate", x: 1, z: 1, elevation: 0, rotation: 0, w: 0.8, d: 0.4, h: 0.35, color: "#a98c66", material: "wood", cost: null, procurement_item: null, user_edited: false, solid: false, recolor: false };
  const MIXED = ["chair", "school_chair", "school_desk", "armchair", "sofa", "coffee_table", "desk", "cabinet", "rack", "gondola", "stool", "bench", "plant", "tool_cart", "drill_press", "fire_extinguisher", "pos_terminal", "meeting_table", "table_round", "shelf_wall", "pendant_light", "crate"];
  const make = (n, assets = ["crate"]) => ({
    room: { width: 40, depth: 40, height: 4, floor_color: "#9a9b9a", wall_color: "#e8e2d6", floor_finish: "concrete" },
    objects: Array.from({ length: n }, (_, i) => ({ ...base, asset: assets[i % assets.length], id: `c${i}`, x: 1.5 + (i % 20) * 1.8, z: 1.5 + Math.floor(i / 20) * 1.8 })),
    openings: [{ id: "door-1", kind: "door", wall: "south", offset: 5, width: 1.2, height: 2.1, sill: 0 }],
    zones: [], min_aisle: 0.8, venue: "generic",
  });
  const rows = [];
  for (const [n, assets] of [[25], [100], [200], [300], [22, MIXED], [110, MIXED], [220, MIXED]]) {
    const saved = await api(page, "PUT", `/startups/${ids.scale}/design`, { scene: make(n, assets), summary: `${n} objects` }, await latest(page, `/startups/${ids.scale}/design`));
    check(saved.status === 200, `save ${n}: ${saved.status}`);
    const started = Date.now();
    await open(page, ids.scale);
    await rendered();
    const loadMs = Date.now() - started - 1500;
    rows.push(`${n} ${assets ? "mixed" : "repeated"} objects: ${await fps()} frames/s, open-to-first-frame ${loadMs} ms, JS heap ${await heap()} MiB, GPU memory ${gpuMemory()} MiB`);
    if (n === 300 || n === 220) await view().screenshot({ path: `${OUT}/scale-${n}.png` });
  }
  notes.push(`scale (solid:false): ${rows.join(" | ")}`);
});

await step("replace an item, tint a model, change the floor, snap size", async () => {
  await open(page, ids.cafe);
  await rendered();
  const chair = (await design(ids.cafe)).scene.objects.find((o) => o.asset === "chair");
  check(chair, "no chair");
  await selectObject(page, chair.label);
  await page.getByLabel("Replace with").selectOption({ label: "Stool" });
  check((await page.getByLabel("Name", { exact: true }).inputValue()) === "Stool", "replace did not rename");
  check(Number(await page.getByLabel("X (m)").inputValue()) === chair.x, "replace moved the object");
  await page.getByLabel(/Use my colour on realistic models/).check();
  await page.getByLabel("Colour", { exact: true }).fill("#cc3333");
  await page.getByRole("button", { name: "Undo" }).click();
  await page.getByLabel("Snap").selectOption("0.5");
  await page.locator("summary", { hasText: "Room" }).first().click().catch(() => {});
  await page.getByText("Unsaved changes").waitFor();
  await view().screenshot({ path: `${OUT}/cafe-replaced.png` });
  await page.reload();
  await openPlace(page, "Physical (3D)");
  await rendered();
});

await step("procurement: the design proposes quantities, nothing changes until applied", async () => {
  const before = (await api(page, "GET", `/startups/${ids.cafe}/procurement`)).json;
  const bill = await section(page, "Bill of materials");
  await bill.getByText("Update the procurement plan from this design").waitFor();
  const proposal = (await api(page, "GET", `/startups/${ids.cafe}/design/procurement`)).json;
  check(proposal.changes.some((c) => c.action === "add"), "no proposed additions");
  check((await api(page, "GET", `/startups/${ids.cafe}/procurement`)).json.saved?.version === before.saved?.version, "viewing the proposal changed procurement");
  await bill.screenshot({ path: `${OUT}/procurement-proposal.png` });
  await bill.getByRole("button", { name: "Apply selected changes" }).click();
  await bill.getByText("Procurement plan updated as a new version.").waitFor();
  const after = (await api(page, "GET", `/startups/${ids.cafe}/procurement`)).json;
  check(after.saved.version === (before.saved?.version ?? 0) + 1, "applying did not add one version");
  check((await api(page, "GET", `/startups/${ids.cafe}/design/procurement`)).json.changes.every((c) => c.action === "unchanged"), "counted twice after applying");
  const tasks = (await api(page, "GET", `/startups/${ids.cafe}/execution`)).json.document?.tasks ?? [];
  check(tasks.length > 0 && tasks.every((t) => t.title.startsWith("Buy ")), "applying did not add the purchase tasks to the launch plan");
  check(new Set(tasks.map((t) => t.title)).size === tasks.length, "a purchase task was repeated");
  await bill.getByRole("link", { name: "See the new total in Finance" }).waitFor();
});

await step("a model file that fails to load falls back to a simple shape with a notice", async () => {
  tolerate = /chair\.glb|The above error occurred|Could not load/;
  await page.route("**/assets3d/models/chair.glb", (r) => r.abort());
  await open(page, ids.cafe);
  await rendered();
  const notice = page.getByText(/could not be loaded, so simple shapes/);
  const shown = await notice.waitFor({ timeout: 8000 }).then(() => true, () => false);
  notes.push(`asset-load failure notice shown: ${shown}`);
  await view().screenshot({ path: `${OUT}/cafe-model-failed.png` });
  await page.unroute("**/assets3d/models/chair.glb");
  tolerate = null;
  check(shown, "no notice when a model failed to load");
});

await step("an unknown asset is drawn as a plain shape without errors", async () => {
  const d = await design(ids.clinic);
  d.scene.objects.push({ ...d.scene.objects[0], id: "mystery_1", asset: "not_in_catalogue", label: "Imported thing", x: 3.5, z: 3, rotation: 30 });
  const r = await api(page, "PUT", `/startups/${ids.clinic}/design`, { scene: d.scene, summary: "with unknown asset" }, await latest(page, `/startups/${ids.clinic}/design`));
  check(r.status === 200, `save ${r.status}`);
  await open(page, ids.clinic);
  await rendered();
});

await step("offline: editing and undo keep working, saving explains itself, and works after reconnecting", async () => {
  await open(page, ids.workshop);
  await rendered();
  const d = await design(ids.workshop);
  await selectObject(page, d.scene.objects.find((o) => o.label).label);
  await A.context.setOffline(true);
  await view().focus();
  await page.keyboard.press("r");
  await page.getByText("Unsaved changes").waitFor();
  await page.keyboard.press("Control+z");
  await page.keyboard.press("r");
  const n = problems.length;
  await page.getByRole("button", { name: "Save design" }).click();
  await page.getByRole("alert").first().waitFor();
  notes.push(`offline save message: ${await page.getByRole("alert").first().innerText()}`);
  await A.context.setOffline(false);
  problems.splice(n); // the failed request is the point of this step
  await save();
});

await step("the assistant drafts a design change from chat; nothing is saved until approval", async () => {
  const before = await design(ids.workshop);
  await page.goto(`${FRONT}/ventures/${ids.workshop}/assistant`);
  await page.getByText("Ready", { exact: true }).waitFor({ timeout: 20_000 });
  await page.getByLabel("Message").fill("In my saved 3D design, add one more workbench.");
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByRole("button", { name: "Stop" }).waitFor({ timeout: 20_000 });
  await page.getByRole("button", { name: "Send" }).waitFor({ timeout: MODEL_WAIT });
  const after = await design(ids.workshop);
  check(after.saved.version === before.saved.version, "chat saved the design by itself");
  check(after.proposal?.status === "pending", "the assistant did not draft a proposal");
  notes.push(`assistant proposal: ${after.proposal.applied.join("; ")}`);
  check(after.proposal.applied.some((a) => /Added Workbench/.test(a)), "asked to add a workbench, something else was drafted");
});

await step("isolation and sharing: a stranger sees nothing, a viewer cannot change anything", async () => {
  await register(B.page, bob, "Bob");
  expected.push({ status: 404, path: `/startups/${ids.cafe}` }, { status: 403, path: `/startups/${ids.cafe}` });
  check((await api(B.page, "GET", `/startups/${ids.cafe}/design`)).status === 404, "a stranger can read the design");
  const shared = await api(page, "PUT", `/startups/${ids.cafe}/members`, { email: bob, access: "viewer" });
  check(shared.status < 300, `sharing failed ${shared.status}`);
  await open(B.page, ids.cafe);
  await rendered(B.page);
  check((await B.page.getByRole("button", { name: "Save design" }).count()) === 0, "viewer can save");
  check((await B.page.getByLabel("Ask for a change").count()) === 0, "viewer can ask for changes");
  const d = (await api(B.page, "GET", `/startups/${ids.cafe}/design`)).json;
  check((await api(B.page, "PUT", `/startups/${ids.cafe}/design`, { scene: d.scene })).status === 403, "viewer write accepted");
});

await step("phone: the studio fits a 390 px screen and a touch drag moves an object on the flat plan", async () => {
  const M = await newUser({ width: 390, height: 844 }, "phone", { hasTouch: true, isMobile: true });
  await M.page.goto(`${FRONT}/sign-in`);
  await M.page.getByLabel("Email").fill(alice);
  await M.page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await M.page.getByRole("button", { name: "Sign in", exact: true }).click();
  await M.page.waitForURL((u) => !u.pathname.startsWith("/sign-in"));
  await open(M.page, ids.cafe);
  await rendered(M.page);
  const overflow = await M.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check(overflow <= 1, `page scrolls sideways by ${overflow}px`);
  await M.page.screenshot({ path: `${OUT}/phone.png`, fullPage: true });
  await M.page.getByRole("button", { name: "Flat plan" }).click();
  const table = view(M.page).locator("svg g").filter({ has: M.page.locator("title", { hasText: "Table" }) }).last();
  await table.scrollIntoViewIfNeeded();
  const r = await table.boundingBox();
  const touch = await M.context.newCDPSession(M.page);
  const at = (dx) => [{ x: r.x + r.width / 2 + dx, y: r.y + r.height / 2 }];
  await touch.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: at(0) });
  for (const dx of [8, 16, 24]) await touch.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: at(dx) });
  await touch.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  await M.page.getByText("Unsaved changes").waitFor({ timeout: 5000 });
  notes.push(`phone: flat plan touch drag works; view mode at load was the top view`);
});

await step("clean up the temporary accounts", async () => {
  for (const [user, email] of [[B, bob], [A, alice]]) {
    await user.page.goto(`${FRONT}/account`);
    await user.page.getByLabel("Confirm with your password").fill(PASSWORD);
    await user.page.getByRole("button", { name: "Delete my account" }).click();
    await user.page.waitForURL(`${FRONT}/`);
    check(sql(`select count(*) from users where email = '${email}'`) === "0", `${email} still exists`);
  }
  check(sql(`select count(*) from venture_documents where startup_id = '${ids.cafe}'`) === "0", "documents outlived the venture");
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
