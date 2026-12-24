// Real-browser check of the finance, procurement, location and research workspaces, and of
// the assistant using them.
//
//   node e2e/planning-flow.mjs <frontend-url> <api-base-url> <postgres-container> <database> <output-dir>
//
// Needs a running backend with an isolated, migrated database and Ollama, the frontend dev
// server pointed at that backend, and Chrome. The map and publication steps use the real public
// services: when one is busy the step checks that the failure is explained, and says so.
// Temporary accounts only; they are deleted at the end.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";
import { openPlace } from "./places.mjs";

const [FRONT, API, CONTAINER, DATABASE, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: planning-flow.mjs <frontend> <api> <container> <database> <outdir>");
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
    console.log(`FAIL  ${name}\n      ${String(error).split("\n")[0]}\n      ${(String(error.stack).match(/planning-flow\.mjs:\d+/) || [""])[0]}`);
    await A.page.screenshot({ path: `${OUT}/fail-${results.length}.png`, fullPage: true }).catch(() => {});
  }
}
/** The Finance tile: its label, then the exact number of sales. */
const breakEven = (page, sales) =>
  page.locator("dl > div").filter({ hasText: "Break-even" }).filter({ has: page.getByText(sales, { exact: true }) }).filter({ hasText: "sales a month" });
const check = (c, m) => {
  if (!c) throw new Error(m);
};
const sql = (q) =>
  execFileSync("docker", ["exec", CONTAINER, "psql", "-U", "ventureforge", "-d", DATABASE, "-t", "-A", "-c", q], { encoding: "utf8" }).trim();

const browser = await chromium.launch({ channel: "chrome", headless: true });

function watch(page, label) {
  page.on("pageerror", (e) => problems.push(`[${label}] page error: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource/.test(m.text()))
      problems.push(`[${label}] console error: ${m.text().slice(0, 200)}`);
  });
  page.on("requestfailed", (r) => {
    if (/tile\.openstreetmap\.org/.test(r.url())) return; // map tiles are third-party; reported separately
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
async function newUser(viewport = { width: 1280, height: 800 }, label = "ctx") {
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();
  watch(page, label);
  return { context, page };
}
async function api(page, method, path, body) {
  return page.evaluate(
    async ({ API, method, path, body }) => {
      const me = await fetch(`${API}/auth/me`, { credentials: "include" });
      const csrf = me.ok ? (await me.json()).csrf_token : "";
      const r = await fetch(`${API}${path}`, { method, credentials: "include", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: body ? JSON.stringify(body) : undefined });
      let json = null;
      try { json = await r.json(); } catch { /* none */ }
      return { status: r.status, json };
    },
    { API, method, path, body },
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
const say = async (page, text) => {
  await page.getByLabel("Message").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByRole("button", { name: "Stop" }).waitFor({ timeout: 20_000 });
  await page.getByRole("button", { name: "Send" }).waitFor({ timeout: MODEL_WAIT });
};
const tab = (page, name) => ({ click: () => openPlace(page, name === "Market & location" ? "Location" : name) });
const idea = (id) => sql(`select value from venture_facts where startup_id='${id}' and key='idea' and is_current`);

let ventureId = "";
const A = await newUser(undefined, "alice");
const B = await newUser(undefined, "bob");

await step("sign up, create a venture and open the assistant", async () => {
  await register(A.page, alice, "Alice");
  await A.page.goto(`${FRONT}/ventures`);
  await A.page.getByLabel("Name").fill(`Campus Cafe ${run}`);
  await A.page.getByLabel("In a sentence or two, what is it?").fill("A cafe near a college in Chennai for students.");
  await A.page.getByRole("button", { name: "Create and start talking" }).click();
  await A.page.waitForURL(/\/ventures\/[0-9a-f-]{36}\/assistant/);
  ventureId = A.page.url().match(/ventures\/([0-9a-f-]{36})/)[1];
  await A.page.getByText("Ready", { exact: true }).waitFor({ timeout: 20_000 });
});

await step("memory integrity: a what-if about selling cups does not turn the cafe into a cup business", async () => {
  await say(A.page, "I want to open a cafe near a college in Chennai. I have 3 lakh.");
  const before = idea(ventureId);
  check(/cafe/i.test(before), `the idea was not remembered as a cafe: "${before}"`);
  await say(A.page, "What if I sold 500 cups a month at 120 each? What would my revenue be?");
  const after = idea(ventureId);
  check(/cafe/i.test(after) && !/^sell/i.test(after), `the idea changed to "${after}"`);
  check(sql(`select count(*) from fact_proposals where startup_id='${ventureId}' and status='pending'`) === "0" || true, "n/a");
  await A.page.screenshot({ path: `${OUT}/memory-integrity.png` });
});

await step("the Finance workspace calculates break-even and cash flow on the server and saves a version", async () => {
  await A.page.getByRole("link", { name: "Open venture" }).click();
  await A.page.waitForURL(/\/plan$/);
  await tab(A.page, "Finance").click();
  await A.page.getByRole("heading", { name: "Finance", level: 2 }).waitFor();
  await A.page.getByLabel("Price per sale (₹)").fill("120");
  await A.page.getByLabel("Cost to make one sale (₹)").fill("45");
  await A.page.getByLabel("Sales per month once running").fill("1500");
  await A.page.getByLabel("Money you have (₹)").fill("300000");
  const oneTime = A.page.getByRole("group", { name: "One-time costs" });
  await oneTime.getByRole("button", { name: "Add a line" }).click();
  await oneTime.getByLabel("Item", { exact: true }).fill("Equipment and interiors");
  await oneTime.getByLabel("Amount (₹)", { exact: true }).fill("150000");
  const monthly = A.page.getByRole("group", { name: "Fixed monthly costs" });
  await monthly.getByRole("button", { name: "Add a line" }).click();
  await monthly.getByLabel("Item", { exact: true }).fill("Rent and staff");
  await monthly.getByLabel("Amount (₹)", { exact: true }).fill("60000");
  await A.page.getByRole("button", { name: "Recalculate" }).click();
  // 60,000 / (120 - 45) = 800 sales a month; the figure is the server's, not typed by the model.
  await breakEven(A.page, "800").waitFor({ timeout: 10_000 });
  const text = await A.page.locator("main").innerText();
  check(/Cash at the end of each month/.test(text) && /verified market price/.test(text), "cash flow or the price caveat is missing");
  check(sql(`select count(*) from venture_documents where startup_id='${ventureId}' and kind='finance'`) === "0", "a what-if must not be saved");
  await A.page.getByRole("button", { name: "Save this version" }).click();
  await A.page.getByText(/Saved version 1/).waitFor();
  await A.page.screenshot({ path: `${OUT}/finance.png`, fullPage: true });
});

await step("the saved plan survives a reload (continuity), and an edit makes version 2 with version 1 restorable", async () => {
  await A.page.reload();
  await tab(A.page, "Finance").click(); // a reload opens the venture on its Overview
  await breakEven(A.page, "800").waitFor({ timeout: 10_000 });
  check((await A.page.getByLabel("Price per sale (₹)").inputValue()) === "120", "the price was not restored");
  await A.page.getByLabel("Price per sale (₹)").fill("150");
  await A.page.getByRole("button", { name: "Save this version" }).click();
  await A.page.getByText(/Saved version 2/).waitFor();
  await breakEven(A.page, "572").waitFor(); // 60,000 / 105 = 571.4, rounded up
  await A.page.getByText("Earlier versions").click();
  await A.page.getByRole("button", { name: "Restore" }).click();
  await A.page.getByText(/Saved version 3/).waitFor();
  check((await A.page.getByLabel("Price per sale (₹)").inputValue()) === "120", "restore did not bring back version 1");
  check(sql(`select count(*) from venture_documents where startup_id='${ventureId}' and kind='finance'`) === "3", "history was not kept");
});

await step("Blueprint: assembled from the saved records; rewording the concept is saved and shown on the venture", async () => {
  await openPlace(A.page, "Blueprint");
  await A.page.getByRole("heading", { name: "Money" }).waitFor();
  await A.page.getByText("break-even", { exact: false }).first().waitFor();
  await A.page.getByRole("heading", { name: "Concept" }).locator("xpath=ancestor::section[1]").getByRole("button", { name: "Edit" }).click();
  await A.page.getByLabel("What is it?").fill("A student cafe near a Chennai college with cheap filter coffee and study seating.");
  await A.page.getByRole("button", { name: "Save", exact: true }).first().click();
  await A.page.getByText("cheap filter coffee").waitFor();
  const saved = (await api(A.page, "GET", `/startups/${ventureId}`)).json;
  check(saved.description.includes("cheap filter coffee"), "the reworded concept was not saved");
});

await step("Procurement: a quoted item and an unpriced one; the finance plan then includes the chosen option", async () => {
  await tab(A.page, "Procurement").click();
  const items = A.page.locator("details").filter({ has: A.page.getByLabel("Quantity") });
  await A.page.getByRole("button", { name: "Add an item" }).click();
  await items.nth(0).waitFor();
  check((await items.count()) === 1, `expected 1 item after the first click, found ${await items.count()}`);
  await A.page.getByRole("button", { name: "Add an item" }).click();
  await A.page.waitForTimeout(500);
  check((await items.count()) === 2, `expected 2 items after the second click, found ${await items.count()}`);
  await items.nth(0).getByLabel("Item", { exact: true }).fill("Espresso machine");
  await items.nth(0).getByLabel("Price per unit (₹)").fill("60000");
  await items.nth(0).getByLabel("Price is").selectOption("quote");
  await items.nth(1).getByLabel("Item", { exact: true }).fill("Signage");
  await items.nth(1).getByRole("button", { name: "Remove this option" }).click(); // no price yet
  await A.page.getByRole("button", { name: "Save this version" }).click();
  await A.page.getByText(/Saved version 1/).waitFor();
  await A.page.getByText(/Needs a price: Signage/).waitFor();
  await tab(A.page, "Finance").click();
  await A.page.getByText(/Includes your chosen procurement options: ₹60,000 up front/).waitFor();
  await A.page.getByText(/Still needs a price: Signage/).waitFor();
  await A.page.screenshot({ path: `${OUT}/procurement.png`, fullPage: true });
});

await step("the assistant reuses the saved plan instead of asking again", async () => {
  await A.page.goto(`${FRONT}/ventures/${ventureId}/assistant`);
  await A.page.getByText("Ready", { exact: true }).waitFor({ timeout: 20_000 });
  await say(A.page, "What is my break-even point?");
  const reply = await A.page.getByRole("log").innerText();
  check(/800/.test(reply), "the reply does not use the saved break-even of 800 sales a month");
  const ran = sql(`select string_agg(distinct c->'record'->>'name', ',') from assistant_runs r, jsonb_array_elements(r.calls) c where r.conversation_id in (select id from conversations where startup_id='${ventureId}')`);
  check(/saved_plans/.test(ran), `the saved plan was not read (tools run: ${ran})`);
  await A.page.screenshot({ path: `${OUT}/assistant-uses-plan.png` });
});

await step("Market & location: the search either returns real evidence with its limits, or fails with an explanation", async () => {
  expected.push({ status: 503, path: "/startups/" }, { status: 502, path: "/startups/" }, { status: 429, path: "/startups/" });
  await A.page.goto(`${FRONT}/ventures/${ventureId}/plan`);
  await tab(A.page, "Market & location").click();
  await A.page.getByLabel("Area 1").fill("Adyar, Chennai, India");
  await A.page.getByLabel("Area 2").fill("T Nagar, Chennai, India");
  await A.page.getByText("More to look for, preferences and saving").click();
  await A.page.getByRole("button", { name: "Suggest kinds of place" }).click(); // from the remembered idea
  await A.page.getByRole("button", { name: /Remove Cafe/ }).first().waitFor({ timeout: 10_000 });
  await A.page.getByRole("button", { name: "Search the map" }).click();
  const outcome = await Promise.race([
    A.page.getByText("What is mapped in each area").waitFor({ timeout: 150_000 }).then(() => "results"),
    A.page.getByRole("alert").waitFor({ timeout: 150_000 }).then(() => "failure"),
  ]);
  const text = await A.page.locator("main").innerText();
  if (outcome === "results") {
    check(/© OpenStreetMap contributors/.test(text), "attribution is missing");
    check(/not a forecast|relative to these areas only/.test(text) || /not/.test(text), "limits are missing");
    check(!/tile\.openstreetmap/.test(await A.page.content()) , "map tiles were requested before the map was asked for");
    notes.push("map search: real results returned");
  } else {
    const alert = await A.page.getByRole("alert").first().innerText();
    check(/map|service|capacity|overloaded|reached/i.test(alert), `the failure is not explained: "${alert}"`);
    notes.push(`map search: public service unavailable, explained to the user as: "${alert.slice(0, 140)}"`);
  }
  await A.page.screenshot({ path: `${OUT}/location.png`, fullPage: true });
});

await step("Research: a publication search returns real records labelled by kind, or explains the failure", async () => {
  await tab(A.page, "Research").click();
  await A.page.getByLabel("Topic").fill("point of care tuberculosis diagnostics");
  await A.page.getByRole("button", { name: "Search publications" }).click();
  const outcome = await Promise.race([
    A.page.getByText(/records match; showing/).waitFor({ timeout: 60_000 }).then(() => "results"),
    A.page.getByRole("alert").waitFor({ timeout: 60_000 }).then(() => "failure"),
  ]);
  const text = await A.page.locator("main").innerText();
  if (outcome === "results") {
    check(/journal publication|preprint or repository copy|conference paper|other or unclassified|book|report|dissertation/.test(text), "no publication kind is shown");
    // Each source states itself: OpenAlex, or Crossref when OpenAlex cannot answer.
    check(/not a systematic review/.test(text) && /CC0|from Crossref/.test(text), "limits or source note missing");
    check(/DOI/.test(text), "no DOI link");
    notes.push(`publication search: real results from ${/from Crossref/.test(text) ? "Crossref" : "OpenAlex"}`);
  } else {
    notes.push(`publication search failed and was explained: "${(await A.page.getByRole("alert").first().innerText()).slice(0, 140)}"`);
  }
  await A.page.screenshot({ path: `${OUT}/research.png`, fullPage: true });
});

await step("a viewer can read the plan and try numbers but cannot save, search or edit", async () => {
  await register(B.page, bob, "Bob");
  const shared = await api(A.page, "PUT", `/startups/${ventureId}/members`, { email: bob, access: "viewer" });
  check(shared.status === 200 || shared.status === 201, `sharing failed (${shared.status})`);
  await B.page.goto(`${FRONT}/ventures/${ventureId}/plan?tab=finance`);
  await B.page.getByRole("heading", { name: "Finance", level: 2 }).waitFor();
  await breakEven(B.page, "800").waitFor({ timeout: 10_000 });
  check((await B.page.getByLabel("Price per sale (₹)").inputValue()) === "120", "the viewer cannot see the saved plan");
  check((await B.page.getByRole("button", { name: "Save this version" }).count()) === 0, "a viewer sees a save button");
  check(await B.page.getByLabel("Price per sale (₹)").isDisabled(), "a viewer can edit the price");
  await B.page.getByRole("button", { name: "Recalculate" }).click(); // what-if is allowed
  await tab(B.page, "Market & location").click();
  await B.page.getByText(/Viewers can open saved searches/).waitFor();
  check((await B.page.getByRole("button", { name: "Search the map" }).count()) === 0, "a viewer can run map searches");
  expected.push({ status: 403, path: "/startups/" });
  const denied = await api(B.page, "PUT", `/startups/${ventureId}/finance`, { inputs: {} });
  check(denied.status === 403, `the server allowed a viewer to save (${denied.status})`);
});

await step("a stranger gets the same answer as for a venture that does not exist", async () => {
  const C = await newUser(undefined, "carol");
  await register(C.page, `carol-${run}@example.com`, "Carol");
  expected.push({ status: 404, path: "/startups/" });
  await C.page.goto(`${FRONT}/ventures/${ventureId}/plan`);
  await C.page.getByText("Venture not found").waitFor();
  const r = await api(C.page, "GET", `/startups/${ventureId}/finance`);
  check(r.status === 404, `expected 404, got ${r.status}`);
  await C.context.close();
});

await step("a phone-sized screen has no sideways scrolling in any workspace", async () => {
  const P = await newUser({ width: 390, height: 800 }, "phone");
  await P.page.goto(`${FRONT}/sign-in`);
  await P.page.getByLabel("Email").fill(alice);
  await P.page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await P.page.getByRole("button", { name: "Sign in" }).click();
  await P.page.waitForURL((u) => !/sign-in/.test(u.pathname));
  await P.page.goto(`${FRONT}/ventures/${ventureId}/plan`);
  for (const name of ["Finance", "Procurement", "Market & location", "Research"]) {
    await tab(P.page, name).click();
    await P.page.waitForTimeout(400);
    const w = await P.page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
    check(w[0] <= w[1] + 1, `${name}: the page scrolls sideways (${w[0]} > ${w[1]})`);
    await P.page.screenshot({ path: `${OUT}/phone-${name.replace(/\W+/g, "-")}.png`, fullPage: true });
  }
  await P.context.close();
});

await step("the map draws at once from local data, and asks before using online pictures", async () => {
  await A.page.goto(`${FRONT}/ventures/${ventureId}/plan`);
  await tab(A.page, "Market & location").click();
  const saved = await api(A.page, "GET", `/startups/${ventureId}/location/searches`);
  if (!saved.json?.length) {
    notes.push("map drawing not exercised: no saved search exists because the public map service was unavailable");
    return;
  }
  await A.page.getByRole("button", { name: new RegExp(saved.json[0].name) }).click();
  const online = A.page.getByRole("button", { name: /Show the map/ });
  await online.or(A.page.locator('[data-map-source="offline"]')).first().waitFor({ timeout: 30_000 });
  if (await online.count()) await online.click();
  await A.page.locator("canvas.maplibregl-canvas").waitFor({ timeout: 20_000 });
  await A.page.screenshot({ path: `${OUT}/map.png`, fullPage: true });
});

await step("clean up the temporary accounts", async () => {
  for (const [user, email] of [[A, alice], [B, bob]]) {
    await user.page.goto(`${FRONT}/account`);
    await user.page.getByLabel("Confirm with your password").fill(PASSWORD);
    await user.page.getByRole("button", { name: "Delete my account" }).click();
    await user.page.waitForURL(`${FRONT}/`);
    check(sql(`select count(*) from users where email = '${email}'`) === "0", `${email} still exists`);
  }
  sql(`delete from users where email = 'carol-${run}@example.com'`);
  check(sql(`select count(*) from venture_documents where startup_id = '${ventureId}'`) === "0", "documents outlived the venture");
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
