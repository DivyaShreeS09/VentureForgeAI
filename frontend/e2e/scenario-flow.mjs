// Continuous browser journeys across features: each follows one person's work from start to
// finish and checks it is still there after signing in again.
//
//   node e2e/scenario-flow.mjs <frontend-url> <api-base-url> <postgres-container> <database> <output-dir>
//
// Needs a running backend with an isolated, migrated database, imported geographic data and
// Ollama, the frontend dev server pointed at it, and Chrome. Every request to another host is
// blocked; run the backend without external access to check the whole set offline.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";
import { openPlace } from "./places.mjs";

const [FRONT, API, CONTAINER, DATABASE, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: scenario-flow.mjs <frontend> <api> <container> <database> <outdir>");
mkdirSync(OUT, { recursive: true });

const run = Date.now().toString(36);
const PASSWORD = "Correct-Horse-9";
const MODEL_WAIT = 240_000;
const ONLY = process.env.ONLY ? process.env.ONLY.split(",") : null;

const results = [];
const problems = [];
const blocked = [];
let expected = [];
const ended = new Set(); // pages whose own account has been deleted: refused requests from them are expected
let current = null;

const check = (c, m) => {
  if (!c) throw new Error(m);
};
const sql = (q) =>
  execFileSync("docker", ["exec", CONTAINER, "psql", "-U", "ventureforge", "-d", DATABASE, "-t", "-A", "-c", q], { encoding: "utf8" }).trim();

async function journey(key, name, fn) {
  if (ONLY && !ONLY.includes(key)) return;
  console.log(`\n== ${key} ${name}`);
  sql("delete from rate_limit_events");
  let steps = 0;
  const step = async (label, work) => {
    await work();
    steps += 1;
    console.log(`  ok    ${label}`);
  };
  try {
    await fn(step);
    results.push({ key, ok: true });
    console.log(`PASS  ${name} (${steps} steps)`);
  } catch (error) {
    results.push({ key, ok: false });
    const where = (String(error.stack).match(/scenario-flow\.mjs:\d+/) || [""])[0];
    console.log(`FAIL  ${name} after ${steps} steps\n      ${String(error).split("\n")[0]}\n      ${where}`);
    await current?.screenshot({ path: `${OUT}/fail-${key}.png`, fullPage: true }).catch(() => {});
  }
  expected = [];
}

const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-angle=d3d11", "--enable-gpu"] });

async function open(label, viewport = { width: 1280, height: 850 }) {
  const context = await browser.newContext({ viewport });
  await context.route(/^https?:\/\/(?!localhost|127\.0\.0\.1)/, (route) => {
    blocked.push(new URL(route.request().url()).hostname);
    return route.abort();
  });
  const page = await context.newPage();
  page.on("pageerror", (e) => problems.push(`[${label}] page error: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource/.test(m.text())) problems.push(`[${label}] console: ${m.text().slice(0, 200)}`);
  });
  page.on("response", (r) => {
    if (r.status() < 400 || !r.url().startsWith(API)) return;
    const path = r.url().slice(API.length);
    if (expected.includes(r.status()) || (path === "/auth/me" && r.status() === 401)) return;
    if (r.status() === 401 && ended.has(page)) return;
    problems.push(`[${label}] unexpected ${r.status()} ${r.request().method()} ${path}`);
  });
  return page;
}

const api = (page, method, path, body, base = 0) =>
  page.evaluate(
    async ({ API, method, path, body, base }) => {
      const me = await fetch(`${API}/auth/me`, { credentials: "include" });
      const csrf = me.ok ? (await me.json()).csrf_token : "";
      const r = await fetch(`${API}${path}`, { method, credentials: "include", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf, "X-Base-Version": String(base) }, body: body ? JSON.stringify(body) : undefined });
      return { status: r.status, json: await r.json().catch(() => null) };
    },
    { API, method, path, body, base },
  );

const accounts = [];
async function person(role, name, label = role) {
  const page = await open(label);
  await page.goto(`${FRONT}/sign-in`);
  const email = `${label}-${run}@example.com`;
  const made = await api(page, "POST", "/auth/register", { email, password: PASSWORD, display_name: name, role, age_group: "adult" });
  check(made.status === 201, `${label} not registered: ${made.status}`);
  await page.goto(`${FRONT}/ventures`);
  const user = { page, email, name };
  accounts.push(user);
  return user;
}
// A new browser context with no cookies or storage: what coming back another day looks like.
async function signInAgain(user) {
  const page = await open("returning");
  await page.goto(`${FRONT}/sign-in`);
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL((u) => !u.pathname.startsWith("/sign-in"));
  return page;
}
async function venture(page, name, description) {
  const r = await api(page, "POST", "/startups", { name, description });
  check(r.status === 201, `venture: ${r.status}`);
  return r.json.id;
}

// Procurement, the market map and Evidence are sections inside Finance and Research.
const LEGACY = { Finance: "finance", Procurement: "procurement", Execution: "execution", Design: "design", Research: "research", "Design studio": "design", "Market & location": "location" };
const tab = (page, name) =>
  name === "Procurement" || name === "Finance" ? { click: () => openPlace(page, name) } : page.getByRole("tab", { name, exact: typeof name === "string" });
const workspace = async (page, id, name) => {
  current = page;
  await page.goto(`${FRONT}/ventures/${id}/plan?tab=${LEGACY[name]}`);
};
const assistant = async (page, id) => {
  current = page;
  await page.goto(`${FRONT}/ventures/${id}/assistant`);
  await page.getByText("Ready", { exact: true }).waitFor({ timeout: 60_000 });
};
const say = async (page, text) => {
  await page.getByLabel("Message").fill(text);
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByRole("button", { name: "Stop" }).waitFor({ timeout: 30_000 });
  await page.getByRole("button", { name: "Send" }).waitFor({ timeout: MODEL_WAIT });
};
const suggestion = (page) => page.getByRole("region", { name: "Suggested change" });
const approve = async (page) => {
  await suggestion(page).getByRole("button", { name: "Approve and save" }).click();
  await suggestion(page).waitFor({ state: "detached" });
};

async function saveFinance(page, id, { price, cost, volume, money, fixed }) {
  await workspace(page, id, "Finance");
  await page.getByLabel("Price per sale (₹)").fill(price);
  await page.getByLabel("Cost to make one sale (₹)").fill(cost);
  await page.getByLabel("Sales per month once running").fill(volume);
  await page.getByLabel("Money you have (₹)").fill(money);
  const monthly = page.getByRole("group", { name: "Fixed monthly costs" });
  await monthly.getByRole("button", { name: "Add a line" }).click();
  await monthly.getByLabel("Item", { exact: true }).fill("Rent and staff");
  await monthly.getByLabel("Amount (₹)", { exact: true }).fill(fixed);
  await page.getByRole("button", { name: "Save this version" }).click();
  await page.getByText(/Saved version 1/).waitFor();
}
async function saveExecution(page) {
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await page.getByText(/Saved · v\d/).waitFor();
}
async function addTask(page, title, due) {
  await tab(page, /^Tasks/).click();
  await page.getByRole("button", { name: /^Add task/ }).click();
  await page.getByLabel("Task", { exact: true }).last().fill(title);
  await page.getByLabel("Due").last().fill(due);
}
const tasks = async (page, id) => (await api(page, "GET", `/startups/${id}/execution`)).json.document.tasks.map((t) => t.title);

// Publish a profile, find it, ask, accept, and have the founder share the venture.
async function connect(founder, other, { role, headline, subject, ventureName, id }) {
  const p = other.page;
  current = p;
  await p.goto(`${FRONT}/network`);
  await tab(p, "My profile").click();
  await p.getByLabel("Headline", { exact: true }).fill(headline);
  await p.getByLabel(/Let other people find my profile/).check();
  await p.getByRole("button", { name: "Save profile" }).click();
  await p.getByText("Saved.").waitFor();
  const f = founder.page;
  current = f;
  await f.goto(`${FRONT}/network`);
  await f.getByLabel("Person's role").selectOption(role);
  await f.getByRole("button", { name: "Search", exact: true }).click();
  await f.getByText(other.name).waitFor();
  // Their own card: other people and listings stay on screen from earlier journeys.
  const card = f.getByRole("listitem").filter({ has: f.getByText(other.name, { exact: true }) });
  await card.getByRole("button", { name: /Send .* request/ }).click();
  await f.getByLabel("Subject").fill(subject);
  await f.getByRole("button", { name: "Send request" }).click();
  await f.getByText("Request sent.").waitFor();
  current = p;
  await p.goto(`${FRONT}/network`);
  await tab(p, "Requests").click();
  await p.getByRole("button", { name: new RegExp(subject) }).click();
  await p.getByRole("button", { name: "Accept", exact: true }).click();
  await p.getByText("Accepted.").waitFor();
  expected = [404];
  check((await api(p, "GET", `/startups/${id}`)).status === 404, `${role} sees the venture before it is shared`);
  expected = [];
  current = f;
  await f.goto(`${FRONT}/network`);
  await tab(f, "Requests").click();
  await f.getByRole("button", { name: new RegExp(subject) }).click();
  await f.getByLabel(new RegExp(`Share a venture with ${other.name}`)).selectOption({ label: ventureName });
  await f.getByRole("button", { name: "Share", exact: true }).click();
  await f.getByText(/Shared\./).waitFor();
  check((await api(p, "GET", `/startups/${id}`)).status === 200, `${role} cannot see the shared venture`);
}

const founder = await person("founder", "Fiona Founder", "founder");
const cafe = { name: `Cafe ${run}` };

await journey("A1", "founder: idea, memory, finance, procurement, design, execution, return later", async (step) => {
  const page = founder.page;
  cafe.id = await venture(page, cafe.name, "A cafe near a college in Chennai for students.");
  await step("tell the assistant the idea and budget; both are remembered", async () => {
    await assistant(page, cafe.id);
    await say(page, "I want to open a cafe near a college in Chennai. I have 3 lakh.");
    const facts = sql(`select string_agg(key || '=' || value::text, '; ') from venture_facts where startup_id='${cafe.id}' and is_current`);
    check(/cafe/i.test(facts) && /300000|3 lakh/i.test(facts), `memory: ${facts}`);
  });
  await step("save a finance plan", () => saveFinance(page, cafe.id, { price: "120", cost: "45", volume: "1500", money: "300000", fixed: "60000" }));
  await step("save a procurement plan with a quoted item", async () => {
    await tab(page, "Procurement").click();
    await page.getByRole("button", { name: "Add an item" }).click();
    await page.getByLabel("Item", { exact: true }).first().fill("Espresso machine");
    await page.getByLabel("Price per unit (₹)").fill("60000");
    await page.getByLabel("Price is").selectOption("quote");
    await page.getByRole("button", { name: "Save this version" }).click();
    await page.getByText(/Saved version 1/).waitFor();
    await tab(page, "Finance").click();
    await page.getByText(/Includes your chosen procurement options: ₹60,000 up front/).waitFor();
  });
  await step("draft a product design and approve it", async () => {
    await workspace(page, cafe.id, "Design studio");
    await openPlace(page, "Product");
    await page.getByLabel("Describe the product").fill("A wooden service counter, 2000 mm wide and 900 mm tall, with two shelves");
    await page.getByRole("button", { name: "Suggest parts" }).click();
    await suggestion(page).waitFor({ timeout: MODEL_WAIT });
    check((await api(page, "GET", `/startups/${cafe.id}/design/product`)).json.document === null, "saved before approval");
    await approve(page);
    await page.getByTestId("product-view").locator("canvas").waitFor({ timeout: 30_000 });
  });
  await step("start the execution record and add a task", async () => {
    await workspace(page, cafe.id, "Execution");
    await page.getByRole("button", { name: "Start blank" }).click();
    await addTask(page, "Sign the lease", "2027-01-31");
    await saveExecution(page);
  });
  await step("sign in afresh: conversation, finance, procurement, design and task are all there", async () => {
    const later = await signInAgain(founder);
    await assistant(later, cafe.id);
    await later.getByRole("log").getByText(/I want to open a cafe near a college/).waitFor();
    await workspace(later, cafe.id, "Finance");
    await later.locator("dl > div").filter({ hasText: "Break-even" }).filter({ has: later.getByText("800", { exact: true }) }).waitFor();
    await tab(later, "Procurement").click();
    check((await later.getByLabel("Item", { exact: true }).first().inputValue()) === "Espresso machine", "procurement item lost");
    await workspace(later, cafe.id, "Design studio");
    await openPlace(later, "Product");
    await later.getByRole("list", { name: "Parts" }).getByRole("button").first().waitFor({ timeout: 30_000 });
    await workspace(later, cafe.id, "Execution");
    await tab(later, /^Tasks \(1\)/).waitFor();
    await later.screenshot({ path: `${OUT}/a1-return.png`, fullPage: true });
    await later.context().close();
  });
});

await journey("A2", "digital startup: software design, prototype, collaborator, launch plan", async (step) => {
  const page = founder.page;
  const name = `Tutor app ${run}`;
  const id = await venture(page, name, "A mobile app that matches school students with local tutors");
  await step("draft app screens and approve them", async () => {
    await workspace(page, id, "Design studio");
    await openPlace(page, "Software");
    await page.getByLabel("Describe the app").fill("An app where students search tutors, book a lesson and see their bookings");
    await page.getByRole("button", { name: "Suggest screens" }).click();
    await suggestion(page).waitFor({ timeout: MODEL_WAIT });
    await approve(page);
  });
  await step("click through the prototype", async () => {
    await page.getByRole("button", { name: "Try the prototype" }).click();
    const status = page.getByRole("status").filter({ hasText: "Prototype:" });
    const start = await status.innerText();
    const buttons = page.getByTestId("screen-frame").locator("button:not([tabindex='-1'])");
    await buttons.first().waitFor();
    for (let i = 0; i < (await buttons.count()) && (await status.innerText()) === start; i++) await buttons.nth(i).click();
    check((await status.innerText()) !== start, "no control opened another screen");
    await page.screenshot({ path: `${OUT}/a2-prototype.png`, fullPage: true });
    await page.getByRole("button", { name: "Back to editing" }).click();
  });
  const mate = await person("collaborator", "Kiran Collaborator", "collaborator");
  await step("find a collaborator, connect, then share", () =>
    connect(founder, mate, { role: "collaborator", headline: "Mobile developer", subject: "Build the tutor app with me", ventureName: name, id }));
  await step("the collaborator is view-only until the founder allows editing", async () => {
    await workspace(mate.page, id, "Design studio");
    await openPlace(mate.page, "Software");
    await mate.page.getByRole("button", { name: "Try the prototype" }).waitFor();
    check((await mate.page.getByRole("button", { name: "Save design" }).count()) === 0, "a viewer sees Save design");
    const shared = await api(page, "PUT", `/startups/${id}/members`, { email: mate.email, access: "editor" });
    check(shared.status === 200, `access change: ${shared.status}`);
  });
  await step("the founder drafts a launch plan from goals and approves it", async () => {
    await workspace(page, id, "Execution");
    await page.getByLabel(/Describe your goals/).fill("My goals: recruit five tutors, run a pilot with 20 students in one school, and collect their feedback before launch");
    await page.getByRole("button", { name: "Suggest" }).click();
    await suggestion(page).waitFor({ timeout: MODEL_WAIT });
    await approve(page);
    const plan = (await api(page, "GET", `/startups/${id}/execution`)).json.document;
    for (const m of plan.milestones) {
      console.log(`        ${m.title}: ${plan.tasks.filter((t) => t.milestone === m.id).map((t) => t.title).join(" -> ")}`);
    }
    check(plan.milestones.length >= 2, "the goals did not become milestones");
    check(plan.tasks.length > plan.milestones.length, "no goal was broken into steps");
    check(plan.tasks.some((t) => t.depends_on.length), "no task depends on another");
    check(plan.tasks.every((t) => !t.due), "the draft invented a date");
  });
  await step("the collaborator adds a task and the founder sees it after reload", async () => {
    await workspace(mate.page, id, "Execution");
    await addTask(mate.page, "Review the prototype with two students", "2027-01-15");
    await saveExecution(mate.page);
    await workspace(page, id, "Execution");
    check((await tasks(page, id)).includes("Review the prototype with two students"), "the founder does not see the task");
    await page.screenshot({ path: `${OUT}/a2-launch.png`, fullPage: true });
  });
});

await journey("A3", "supplier: request, quotation, approval, finance update", async (step) => {
  const page = founder.page;
  check(cafe.id, "needs journey A1");
  const supplier = await person("supplier", "Sita Supplies", "supplier");
  const s = supplier.page;
  await step("the supplier publishes a listing", async () => {
    current = s;
    await s.goto(`${FRONT}/network`);
    await tab(s, "My profile").click();
    await s.getByLabel("Headline", { exact: true }).fill("Cafe equipment dealer");
    await s.getByLabel(/Let other people find my profile/).check();
    await s.getByRole("button", { name: "Save profile" }).click();
    await s.getByText("Saved.").waitFor();
    await tab(s, "My listings").click();
    await s.getByLabel("Title").fill("Coffee grinders with installation");
    await s.getByLabel("Summary").fill("Commercial grinders, one year service.");
    await s.getByRole("button", { name: "Publish" }).click();
    await s.getByText("Published.").waitFor();
  });
  await step("the founder asks for a quotation and the supplier answers", async () => {
    current = page;
    await page.goto(`${FRONT}/network`);
    await page.getByLabel("Search", { exact: true }).first().fill("grinders");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.getByRole("listitem").filter({ hasText: "Coffee grinders with installation" }).getByRole("button", { name: /Send quotation request/ }).click();
    await page.getByLabel("Subject").fill("Grinder for the cafe");
    await page.getByLabel("Venture this is for").selectOption({ label: cafe.name });
    await page.getByLabel("Item you need").fill("Coffee grinder");
    await page.getByRole("button", { name: "Send request" }).click();
    await page.getByText("Request sent.").waitFor();
    current = s;
    await s.goto(`${FRONT}/network`);
    await tab(s, "Requests").click();
    await s.getByRole("button", { name: /Grinder for the cafe/ }).click();
    await s.getByLabel("Unit price").fill("18000");
    await s.getByLabel("Lead time (days)").fill("10");
    await s.getByRole("button", { name: "Send quote" }).click();
    await s.getByText("Quote sent.").waitFor();
  });
  await step("accepting changes nothing until the founder adds it to the plan", async () => {
    current = page;
    await page.goto(`${FRONT}/network`);
    await tab(page, "Requests").click();
    await page.getByRole("button", { name: /Grinder for the cafe/ }).click();
    await page.getByRole("button", { name: "Accept this quote" }).click();
    await page.getByText("Quote accepted.").waitFor();
    check((await api(page, "GET", `/startups/${cafe.id}/procurement`)).json.saved.version === 1, "plan changed before approval");
    await page.getByLabel("Add to the procurement plan of").selectOption({ label: cafe.name });
    await page.getByRole("button", { name: "Add as a procurement option" }).click();
    await page.getByText(/Added to your procurement plan as a new version/).waitFor();
  });
  await step("the finance plan now includes the quoted price", async () => {
    await workspace(page, cafe.id, "Finance");
    await page.getByText(/Includes your chosen procurement options: ₹78,000 up front/).waitFor();
    await page.screenshot({ path: `${OUT}/a3-finance.png`, fullPage: true });
  });
  await step("the supplier still cannot open the venture or its plans", async () => {
    expected = [404];
    for (const path of ["", "/finance", "/procurement"]) {
      check((await api(s, "GET", `/startups/${cafe.id}${path}`)).status === 404, `supplier reads ${path || "venture"}`);
    }
  });
});

await journey("A4", "existing business: actual results, variance, growth tasks", async (step) => {
  const page = founder.page;
  const id = await venture(page, `Tailoring ${run}`, "A tailoring shop that has been trading for two years");
  await step("save the plan", () => saveFinance(page, id, { price: "500", cost: "200", volume: "200", money: "100000", fixed: "40000" }));
  await step("enter two months of actual results", async () => {
    await workspace(page, id, "Execution");
    await page.getByRole("button", { name: "Start blank" }).click();
    await tab(page, /Actual results/).click();
    for (const [i, [revenue, expenses]] of [["70000", "82000"], ["91000", "85000"]].entries()) {
      await page.getByRole("button", { name: /^Add month/ }).click();
      await page.getByLabel("Month", { exact: false }).nth(i).fill(String(i + 1));
      await page.getByLabel("Revenue").nth(i).fill(revenue);
      await page.getByLabel("Expenses").nth(i).fill(expenses);
    }
    await saveExecution(page);
  });
  await step("variance compares them with the saved plan, on screen and after reload", async () => {
    const view = (await api(page, "GET", `/startups/${id}/execution`)).json;
    const [first] = view.result?.variance ?? view.summary.variance;
    check(first.planned_revenue !== null && first.revenue_difference === 70000 - first.planned_revenue, `variance: ${JSON.stringify(first)}`);
    await workspace(page, id, "Execution");
    await page.getByText("Actual results against your finance plan").waitFor();
    await page.screenshot({ path: `${OUT}/a4-variance.png`, fullPage: true });
  });
  await step("the assistant drafts a growth task; it is saved only on approval", async () => {
    await page.getByLabel(/Ask for a change/).fill("Add a task to ask ten past customers for repeat orders by 2027-02-10");
    await page.getByRole("button", { name: "Suggest" }).click();
    await suggestion(page).waitFor({ timeout: MODEL_WAIT });
    check((await tasks(page, id)).length === 0, "saved before approval");
    await approve(page);
    check((await tasks(page, id)).length === 1, "the growth task was not saved");
  });
});

await journey("A5", "two people: viewer, editor, viewer, removed", async (step) => {
  const page = founder.page;
  const id = await venture(page, `Shared ${run}`, "A small bakery");
  await saveFinance(page, id, { price: "60", cost: "25", volume: "900", money: "50000", fixed: "20000" });
  const other = await person("founder", "Omar Other", "other");
  const o = other.page;
  const save = async () => api(o, "PUT", `/startups/${id}/finance`, { inputs: {} }, (await api(page, "GET", `/startups/${id}/finance`)).json.versions[0].version);
  let member;
  const give = async (access) => {
    const r = await api(page, "PUT", `/startups/${id}/members`, { email: other.email, access });
    check(r.status === 200, `share ${access}: ${r.status}`);
    member = r.json.user_id;
  };
  await step("before sharing: not found, on screen and from the API", async () => {
    expected = [403, 404];
    current = o;
    await o.goto(`${FRONT}/ventures/${id}/plan`);
    await o.getByText("Venture not found").waitFor();
    check((await save()).status === 404, "stranger can write");
  });
  await step("viewer: reads, cannot save", async () => {
    await give("viewer");
    await workspace(o, id, "Finance");
    check(await o.getByLabel("Price per sale (₹)").isDisabled(), "viewer can edit");
    check((await save()).status === 403, "viewer can write");
  });
  await step("editor: can save", async () => {
    await give("editor");
    await workspace(o, id, "Finance");
    await o.getByLabel("Price per sale (₹)").fill("65");
    await o.getByRole("button", { name: "Save this version" }).click();
    await o.getByText(/Saved version 2/).waitFor();
  });
  await step("an editor cannot share or delete the venture", async () => {
    check((await api(o, "PUT", `/startups/${id}/members`, { email: founder.email, access: "editor" })).status === 403, "editor can share");
    check((await api(o, "DELETE", `/startups/${id}`)).status === 403, "editor can delete");
  });
  await step("made viewer again: the open editor page can no longer save", async () => {
    await give("viewer");
    await o.getByLabel("Price per sale (₹)").fill("70");
    await o.getByRole("button", { name: "Save this version" }).click();
    await o.getByRole("alert").first().waitFor();
    check((await api(page, "GET", `/startups/${id}/finance`)).json.saved.version === 2, "a viewer's save was stored");
  });
  await step("removed: nothing left to see", async () => {
    const r = await api(page, "DELETE", `/startups/${id}/members/${member}`);
    check(r.status === 204, `remove: ${r.status}`);
    await o.goto(`${FRONT}/ventures/${id}/plan`);
    await o.getByText("Venture not found").waitFor();
  });
});

await journey("A6", "offline: geographic search and the local assistant", async (step) => {
  const page = founder.page;
  check(cafe.id, "needs journey A1");
  await step("compare two areas from the local map data", async () => {
    await workspace(page, cafe.id, "Market & location");
    await page.getByLabel("Area 1").fill("Adyar, Chennai, India");
    await page.getByLabel("Area 2").fill("Mylapore, Chennai, India");
    await page.getByText("More to look for, preferences and saving").click();
    await page.getByLabel("Your business, in a sentence").fill("A cafe near a college for students");
    await page.getByRole("button", { name: "Suggest kinds of place" }).click();
    await page.getByRole("button", { name: /Remove Cafe/ }).first().waitFor({ timeout: 60_000 });
    await page.getByRole("button", { name: "Search the map" }).click();
    await page.getByText("What is mapped in each area").waitFor({ timeout: 150_000 });
    for (const area of ["Adyar", "Mylapore"]) {
      await page.getByRole("row", { name: new RegExp(area) }).first().waitFor({ timeout: 10_000 });
    }
    await page.locator('[data-map-source="offline"]').waitFor({ timeout: 30_000 });
    await page.waitForTimeout(4000); // let the local basemap tiles draw
    await page.locator("canvas.maplibregl-canvas").screenshot({ path: `${OUT}/a6-canvas.png` });
    await page.screenshot({ path: `${OUT}/a6-map.png`, fullPage: true });
  });
  await step("the local assistant answers from the saved plan", async () => {
    await assistant(page, cafe.id);
    await say(page, "What is my break-even point?");
    check(/sales/i.test(await page.getByRole("log").innerText()), "no answer about sales");
    const ran = sql(`select string_agg(distinct c->'record'->>'name', ',') from assistant_runs r, jsonb_array_elements(r.calls) c where r.conversation_id in (select id from conversations where startup_id='${cafe.id}')`);
    check(/saved_plans/.test(ran), `tools run: ${ran}`);
  });
});

await journey("B7", "product startup: parts, bill of materials, procurement, finance", async (step) => {
  const page = founder.page;
  const id = await venture(page, `Stool ${run}`, "A small wooden stool maker");
  await step("draft the parts, price one and save", async () => {
    await workspace(page, id, "Design studio");
    await openPlace(page, "Product");
    await page.getByLabel("Describe the product").fill("A small wooden stool, 300 mm wide and 450 mm tall, with four legs");
    await page.getByRole("button", { name: "Suggest parts" }).click();
    await suggestion(page).waitFor({ timeout: MODEL_WAIT });
    await approve(page);
    await page.getByRole("list", { name: "Parts" }).getByRole("button").first().click();
    await page.getByLabel("Unit cost (₹)").fill("350");
    await page.getByLabel("Where the cost came from").selectOption("quote");
    await page.getByRole("button", { name: "Save design" }).click();
    await page.getByText("Design saved.").waitFor();
  });
  await step("review the changes, then apply them to procurement", async () => {
    await page.locator("summary", { hasText: "Bill of materials" }).click();
    await page.getByText("Update the procurement plan from this design").waitFor();
    check((await api(page, "GET", `/startups/${id}/procurement`)).json.saved === null, "procurement changed before approval");
    await page.getByRole("button", { name: "Apply selected changes" }).click();
    await page.getByText("Procurement plan updated as a new version.").waitFor();
    await page.screenshot({ path: `${OUT}/b7-product.png`, fullPage: true });
    const items = (await api(page, "GET", `/startups/${id}/procurement`)).json.document.items;
    const priced = items.filter((i) => i.options.length);
    check(items.length >= 2 && priced.length === 1 && priced[0].options[0].source === "quote", `items: ${JSON.stringify(items)}`);
    console.log(`        procurement: ${items.map((i) => `${i.name} x${i.quantity}`).join(", ")}`);
  });
  await step("finance counts the quoted part and names the unpriced ones", async () => {
    await workspace(page, id, "Finance");
    await page.getByText(/Still needs a price/).waitFor();
  });
});

await journey("B8", "researcher: publication entry, request, shared venture", async (step) => {
  const page = founder.page;
  const name = `Sensor ${run}`;
  const id = await venture(page, name, "A low-cost soil moisture sensor for small farms");
  const researcher = await person("researcher", "Ravi Researcher", "researcher");
  await step("the researcher lists a publication; only web links are accepted", async () => {
    expected = [422];
    const bad = await api(researcher.page, "PUT", "/network/profile", { publications: [{ title: "x", url: "javascript:alert(1)" }] });
    check(bad.status === 422, `script link accepted: ${bad.status}`);
    expected = [];
    const good = await api(researcher.page, "PUT", "/network/profile", { publications: [{ title: "Capacitive soil sensing in field use", url: "https://example.org/paper", year: 2025 }] });
    check(good.status === 200, `publication: ${good.status}`);
  });
  await step("connect and share", () =>
    connect(founder, researcher, { role: "researcher", headline: "Soil sensing researcher", subject: "Advice on sensor calibration", ventureName: name, id }));
  await step("the researcher reads the shared venture but cannot change it", async () => {
    await workspace(researcher.page, id, "Research");
    expected = [403];
    check((await api(researcher.page, "PUT", `/startups/${id}/finance`, { inputs: {} })).status === 403, "researcher can write");
  });
});

// Deleting an account ends its session, so only that account's own open page may then be refused.
for (const user of accounts.reverse()) {
  ended.add(user.page);
  await api(user.page, "POST", "/auth/delete-account", { password: PASSWORD }).catch(() => {});
}
console.log(`\ntemporary accounts left: ${sql(`select count(*) from users where email like '%-${run}@example.com'`)}`);
await browser.close();
console.log(`blocked outside requests from the pages: ${blocked.length ? [...new Set(blocked)].join(", ") : "none"}`);
console.log("--- unexpected browser console / network problems ---");
console.log(problems.length ? problems.join("\n") : "none");
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} journeys passed; ${problems.length} unexpected browser problem(s)`);
process.exit(failed.length || problems.length || blocked.length ? 1 : 0);
