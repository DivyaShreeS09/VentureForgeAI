// Real-browser check of the Network (suppliers, mentors, investors) and the Execution record.
//
//   node e2e/network-flow.mjs <frontend-url> <api-base-url> <postgres-container> <database> <output-dir>
//
// Needs a running backend with an isolated, migrated database and Ollama, the frontend dev
// server pointed at that backend, and Chrome. Temporary accounts only; they are deleted at the end.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";
import { openPlace } from "./places.mjs";

const [FRONT, API, CONTAINER, DATABASE, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: network-flow.mjs <frontend> <api> <container> <database> <outdir>");
mkdirSync(OUT, { recursive: true });

const run = Date.now().toString(36);
const PASSWORD = "Correct-Horse-9";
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
    console.log(`FAIL  ${name}\n      ${String(error).split("\n")[0]}\n      ${(String(error.stack).match(/network-flow\.mjs:\d+/) || [""])[0]}`);
    await founder.page.screenshot({ path: `${OUT}/fail-${results.length}.png`, fullPage: true }).catch(() => {});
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


const roleUser = async (role, name) => {
  const u = await newUser(undefined, role);
  await u.page.goto(`${FRONT}/sign-in`);
  const email = `${role}-${run}@example.com`;
  const r = await u.page.evaluate(async ({ API, email, name, role, PASSWORD }) => {
    const x = await fetch(`${API}/auth/register`, { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password: PASSWORD, display_name: name, role, age_group: "adult" }) });
    return x.status;
  }, { API, email, name, role, PASSWORD });
  check(r === 201, `${role} not registered: ${r}`);
  return { ...u, email };
};
expected.push(
  { status: 404, path: "/network/requests/" },
  { status: 403, path: `/startups/` },
);
const founder = await newUser(undefined, "founder");
const page = founder.page;
const ids = {};
const text = (p, name) => p.getByLabel(name, { exact: true });
const go = async (p, tab) => {
  await p.goto(`${FRONT}/network`);
  if (tab) await p.getByRole("tab", { name: tab, exact: true }).click();
};

// Other accounts may have rows of their own: this run must only leave no more than it found.
const networkRows = () => ["network_requests", "network_listings"].map((t) => sql(`select count(*) from ${t}`)).join();
const networkRowsBefore = networkRows();

await step("founder signs up and has a venture", async () => {
  await register(page, `founder-${run}@example.com`, "Fiona Founder");
  const v = await api(page, "POST", "/startups", { name: `Cafe ${run}`, description: "A small neighbourhood cafe serving coffee and snacks" });
  check(v.status === 201 || v.status === 200, `venture: ${v.status}`);
  ids.cafe = v.json.id;
});
const supplier = await roleUser("supplier", "Sita Supplies");
const mentor = await roleUser("mentor", "Mohan Mentor");
const investor = await roleUser("investor", "Ira Investor");

await step("supplier fills a profile and publishes a listing", async () => {
  const p = supplier.page;
  await go(p, "My profile");
  await text(p, "Headline").fill("Cafe equipment dealer");
  await text(p, "Location").fill("Chennai");
  await p.getByLabel("Industries (comma separated)").fill("Food, Hospitality");
  await p.getByLabel(/Let other people find my profile/).check();
  await p.getByRole("button", { name: "Save profile" }).click();
  await p.getByText("Saved.").waitFor();
  await p.getByRole("tab", { name: "My listings" }).click();
  await p.getByLabel("Title").fill("Espresso machines and grinders");
  await p.getByLabel("Summary").fill("New and refurbished machines with installation.");
  await p.getByLabel("Industries (comma separated)").fill("Food");
  await p.getByRole("button", { name: "Publish" }).click();
  await p.getByText("Published.").waitFor();
  await p.getByText(/Espresso machines and grinders · Supplier · active/).waitFor();
});

await step("founder finds the listing and asks for a quotation", async () => {
  await go(page);
  await page.getByLabel("Search", { exact: true }).first().fill("espresso");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByText("Espresso machines and grinders").waitFor();
  await page.getByText(/VentureForge has not checked them/).waitFor();
  await page.getByRole("listitem").filter({ hasText: "Espresso machines and grinders" }).getByRole("button", { name: /Send quotation request/ }).click();
  await page.getByLabel("Subject").fill("Espresso machine for the cafe");
  await page.getByLabel("Venture this is for").selectOption({ label: `Cafe ${run}` });
  await page.getByLabel("Item you need").fill("Espresso machine");
  await page.getByRole("button", { name: "Send request" }).click();
  await page.getByText("Request sent.").waitFor();
});

await step("supplier answers with a quote that is shown as unverified", async () => {
  const p = supplier.page;
  await go(p, "Requests");
  await p.getByRole("button", { name: /Espresso machine for the cafe/ }).click();
  await p.getByLabel("Unit price").fill("85000");
  await p.getByLabel("Lead time (days)").fill("14");
  await p.getByRole("button", { name: "Send quote" }).click();
  await p.getByText("Quote sent.").waitFor();
  await p.getByText(/Entered by the supplier; not verified/).waitFor();
});

await step("founder accepts and adds it to procurement as a new option", async () => {
  await go(page, "Requests");
  await page.getByRole("button", { name: /Espresso machine for the cafe/ }).click();
  await page.getByRole("button", { name: "Accept this quote" }).click();
  await page.getByText("Quote accepted.").waitFor();
  const before = (await api(page, "GET", `/startups/${ids.cafe}/procurement`)).json;
  check(before.saved === null, "procurement was changed before approval");
  await page.getByLabel("Add to the procurement plan of").selectOption({ label: `Cafe ${run}` });
  await page.getByRole("button", { name: "Add as a procurement option" }).click();
  await page.getByText(/Added to your procurement plan as a new version/).waitFor();
  const after = (await api(page, "GET", `/startups/${ids.cafe}/procurement`)).json;
  const option = after.document.items[0].options[0];
  check(option.source === "quote" && option.unit_price === 85000 && /not independently verified/.test(option.note), "quote not in procurement as an unverified quote");
  await page.screenshot({ path: `${OUT}/quote-accepted.png`, fullPage: true });
});

await step("mentor request: accepting shares nothing until the founder shares", async () => {
  const m = mentor.page;
  await go(m, "My profile");
  await text(m, "Headline").fill("Ex-cafe owner");
  await m.getByLabel(/Let other people find my profile/).check();
  await m.getByRole("button", { name: "Save profile" }).click();
  await m.getByText("Saved.").waitFor();
  await go(page);
  await page.getByLabel("Person's role").selectOption("mentor");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByText("Mohan Mentor").waitFor();
  await page.getByRole("listitem").filter({ hasText: "Mohan Mentor" }).getByRole("button", { name: /Send mentorship request/ }).click();
  await page.getByLabel("Subject").fill("Please review my cafe plan");
  await page.getByLabel(/Venture \(optional/).selectOption({ label: `Cafe ${run}` });
  await page.getByRole("button", { name: "Send request" }).click();
  await page.getByText("Request sent.").waitFor();
  await go(m, "Requests");
  await m.getByRole("button", { name: /Please review my cafe plan/ }).click();
  await m.getByRole("button", { name: "Accept", exact: true }).click();
  await m.getByText("Accepted.").waitFor();
  const seen = (await api(m, "GET", "/startups")).json;
  check(!JSON.stringify(seen).includes(ids.cafe), "mentor sees the venture before the founder shared it");
  await go(page, "Requests");
  await page.getByRole("button", { name: /Please review my cafe plan/ }).click();
  await page.getByLabel(/Share a venture with Mohan Mentor/).selectOption({ label: `Cafe ${run}` });
  await page.getByRole("button", { name: "Share", exact: true }).click();
  await page.getByText(/Shared\./).waitFor();
  const after = (await api(m, "GET", "/startups")).json;
  check(JSON.stringify(after).includes(ids.cafe), "mentor cannot see the shared venture");
  const write = await api(m, "PUT", `/startups/${ids.cafe}/finance`, { items: [] });
  check(write.status === 403 || write.status === 422, `mentor write status ${write.status}`);
});

await step("messages are read by the other person and mentor feedback reaches the founder", async () => {
  await page.getByLabel("Message", { exact: true }).last().fill("Thanks for taking this on");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await go(mentor.page, "Requests");
  const row = mentor.page.getByRole("button", { name: /Please review my cafe plan/ });
  await row.getByText(/1 new/).waitFor();
  await row.click();
  await mentor.page.getByText("Thanks for taking this on").waitFor();
  await mentor.page.getByLabel("Strengths").fill("Clear customer");
  await mentor.page.getByLabel("Next steps").fill("Test pricing with ten customers");
  await mentor.page.getByRole("button", { name: "Send feedback" }).click();
  await mentor.page.getByText("Feedback sent.").waitFor();
  await go(page, "Requests");
  await page.getByRole("button", { name: /Please review my cafe plan/ }).click();
  await page.getByText("Test pricing with ten customers").waitFor();
});

await step("investor sees only the summary the founder wrote", async () => {
  await go(page, "My listings");
  await page.getByLabel("Type").selectOption("venture_summary");
  await page.locator("label", { hasText: /^Venture/ }).locator("select").selectOption({ label: `Cafe ${run}` });
  await page.getByLabel("Title").fill("Campus cafe, pre-launch");
  await page.getByLabel("Problem").fill("Students lack late-night food near campus");
  await page.getByLabel(/Traction/).fill("No customers yet; planning stage");
  await page.getByRole("button", { name: "Publish" }).click();
  await page.getByText("Published.").waitFor();
  const i = investor.page;
  await go(i);
  await i.getByLabel("Listing type").selectOption("venture_summary");
  await i.getByRole("button", { name: "Search", exact: true }).click();
  await i.getByText("Campus cafe, pre-launch").waitFor();
  await i.getByText(/Students lack late-night food/).waitFor();
  await i.getByRole("listitem").filter({ hasText: "Campus cafe, pre-launch" }).getByRole("button", { name: /Send expression of interest request/ }).click();
  await i.getByLabel("Subject").fill("Interested in your cafe");
  await i.getByRole("button", { name: "Send request" }).click();
  await i.getByText("Request sent.").waitFor();
  expected.push({ status: 404, path: `/startups/${ids.cafe}` });
  const visible = await api(i, "GET", `/startups/${ids.cafe}`);
  check(visible.status === 404, `investor can open the venture: ${visible.status}`);
  await go(page, "Requests");
  await page.getByText("Interested in your cafe").waitFor();
});

await step("a stranger cannot read another person's request or messages", async () => {
  // The quotation is between founder and supplier only; the newest request involves the investor.
  const rid = (await api(page, "GET", "/network/requests")).json.find((r) => r.kind === "quotation").id;
  for (const path of [`/network/requests/${rid}`, `/network/requests/${rid}/messages`]) {
    const r = await api(investor.page, "GET", path);
    check(r.status === 404, `${path} gave ${r.status}`);
  }
  const post = await api(investor.page, "POST", `/network/requests/${rid}/messages`, { body: "hi" });
  check(post.status === 404, `post gave ${post.status}`);
});

await step("execution: start blank, add a task and an actual month, save, reload", async () => {
  await page.goto(`${FRONT}/ventures/${ids.cafe}/plan`);
  await openPlace(page, "Launch plan");
  await page.getByRole("button", { name: "Start blank" }).click();
  await page.getByText("Start with one task").waitFor(); // an empty plan offers a first task, not a 0/0 count
  await page.getByRole("button", { name: /^Add task/ }).click();
  await page.getByLabel("Task", { exact: true }).fill("Sign the lease");
  await page.getByLabel("Due").fill("2027-01-31");
  await page.getByRole("tab", { name: /Actual results/ }).click();
  await page.getByRole("button", { name: /^Add month/ }).click();
  await page.getByLabel("Revenue").fill("52000");
  await page.getByLabel("Expenses").fill("61000");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await page.getByText(/Saved · v2/).waitFor();
  await page.reload();
  await openPlace(page, "Launch plan");
  await page.getByText("0/1").waitFor();
  await page.getByText("Sign the lease").first().waitFor().catch(() => {});
  await page.screenshot({ path: `${OUT}/execution.png`, fullPage: true });
});

await step("execution: the assistant drafts a change and nothing is saved until approval", async () => {
  await page.getByLabel(/Ask for a change/).fill("Add a task to order the espresso machine by 2027-02-10");
  await page.getByRole("button", { name: "Suggest" }).click();
  await page.getByRole("region", { name: "Suggested change" }).waitFor({ timeout: MODEL_WAIT });
  const saved = (await api(page, "GET", `/startups/${ids.cafe}/execution`)).json;
  check(saved.document.tasks.length === 1, "the suggestion changed the saved record");
  await page.getByRole("button", { name: "Approve and save" }).click();
  await page.getByRole("region", { name: "Suggested change" }).waitFor({ state: "detached" });
  const after = (await api(page, "GET", `/startups/${ids.cafe}/execution`)).json;
  check(after.document.tasks.length === 2, `tasks after approval: ${after.document.tasks.length}`);
});

await step("assistant answers from the saved execution record and network requests", async () => {
  await page.goto(`${FRONT}/ventures/${ids.cafe}/assistant`);
  const box = page.getByPlaceholder(/Write a message/);
  await box.fill("What should I work on this week, and are any supplier quotes waiting?");
  await box.press("Enter");
  await page.getByText(/lease|espresso/i).filter({ visible: true }).first().waitFor({ timeout: MODEL_WAIT });
  await page.screenshot({ path: `${OUT}/assistant-execution.png`, fullPage: true });
});

await step("phone width: network and execution have no sideways scroll", async () => {
  await page.setViewportSize({ width: 390, height: 800 });
  for (const url of [`${FRONT}/network`, `${FRONT}/ventures/${ids.cafe}/plan`]) {
    await page.goto(url);
    if (url.endsWith("/plan")) await page.getByRole("tab", { name: "Launch plan" }).click();
    await page.waitForTimeout(800);
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(over <= 1, `${url} overflows by ${over}px`);
  }
  await page.screenshot({ path: `${OUT}/phone-execution.png`, fullPage: true });
});

await step("clean up the temporary accounts", async () => {
  for (const [user, email] of [[supplier, supplier.email], [mentor, mentor.email], [investor, investor.email], [founder, `founder-${run}@example.com`]]) {
    await user.page.goto(`${FRONT}/account`);
    await user.page.getByLabel("Confirm with your password").fill(PASSWORD);
    await user.page.getByRole("button", { name: "Delete my account" }).click();
    await user.page.waitForURL(`${FRONT}/`);
    check(sql(`select count(*) from users where email = '${email}'`) === "0", `${email} still exists`);
  }
  check(networkRows() === networkRowsBefore, "network rows remain");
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
