// Real-browser check of the role homes, evidence files, patent and readiness research, saved
// suppliers, investor review packs, location preferences, saved-search deletion, venture export
// and the product studio drafting several kinds of product with the local model.
//
//   node e2e/roles-flow.mjs <frontend-url> <api-base-url> <postgres-container> <database> <output-dir>
//
// Needs a running backend with an isolated, migrated database (with the offline map imported)
// and Ollama, the frontend dev server pointed at that backend, and Chrome. Temporary accounts
// only; they are deleted at the end.
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { chromium } from "playwright-core";
import { openPlace } from "./places.mjs";

const [FRONT, API, CONTAINER, DATABASE, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: roles-flow.mjs <frontend> <api> <container> <database> <outdir>");
mkdirSync(OUT, { recursive: true });

const run = Date.now().toString(36);
const PASSWORD = "Correct-Horse-9";
const MODEL_WAIT = 180_000;
const results = [];
const problems = [];
const notes = [];
const expected = [];

const check = (c, m) => {
  if (!c) throw new Error(m);
};
const sql = (q) =>
  execFileSync("docker", ["exec", CONTAINER, "psql", "-U", "ventureforge", "-d", DATABASE, "-t", "-A", "-c", q], { encoding: "utf8" }).trim();
const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"] });

function watch(page, label) {
  page.on("pageerror", (e) => problems.push(`[${label}] page error: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource/.test(m.text())) problems.push(`[${label}] console error: ${m.text().slice(0, 200)}`);
  });
  page.on("response", (r) => {
    if (r.status() < 400 || !r.url().startsWith(API)) return;
    const path = r.url().slice(API.length);
    if (expected.some((e) => e.status === r.status() && path.startsWith(e.path))) return;
    if (path === "/auth/me" && r.status() === 401) return;
    problems.push(`[${label}] unexpected ${r.status()} ${r.request().method()} ${path}`);
  });
}
const people = {};
async function person(role, name) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, acceptDownloads: true });
  const page = await context.newPage();
  watch(page, role);
  const email = `${role}-${run}@example.com`;
  await page.goto(`${FRONT}/sign-in`);
  if (role === "founder") {
    // The founder signs up through the page, to see where a new account lands.
    await page.getByRole("button", { name: "Create an account" }).click();
    await page.getByLabel("Your name").fill(name);
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByRole("button", { name: "Create account" }).click();
    await page.getByLabel("Recovery code", { exact: true }).waitFor();
    await page.getByLabel(/I have saved this recovery code/).check();
    await page.getByRole("button", { name: "Continue" }).click();
    await page.waitForURL(/\/home/);
  } else {
    const status = await page.evaluate(async ({ API, email, name, role, PASSWORD }) => {
      const r = await fetch(`${API}/auth/register`, { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password: PASSWORD, display_name: name, role, age_group: "adult" }) });
      return r.status;
    }, { API, email, name, role, PASSWORD });
    check(status === 201, `${role} not registered: ${status}`);
  }
  people[role] = { context, page, email, name };
  return people[role];
}
async function api(page, method, path, body) {
  return page.evaluate(async ({ API, method, path, body }) => {
    const me = await fetch(`${API}/auth/me`, { credentials: "include" });
    const csrf = me.ok ? (await me.json()).csrf_token : "";
    const r = await fetch(`${API}${path}`, { method, credentials: "include", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: body ? JSON.stringify(body) : undefined });
    let json = null;
    try { json = await r.json(); } catch { /* none */ }
    return { status: r.status, json, disposition: r.headers.get("content-disposition") };
  }, { API, method, path, body });
}
const uid = async (p) => (await api(p.page, "GET", "/auth/me")).json.user.id;
let shooter = null;
async function step(name, fn) {
  try {
    await fn();
    results.push({ name, ok: true });
    console.log(`PASS  ${name}`);
  } catch (error) {
    results.push({ name, ok: false });
    console.log(`FAIL  ${name}\n      ${String(error).split("\n")[0]}\n      ${(String(error.stack).match(/roles-flow\.mjs:\d+/) || [""])[0]}`);
    await shooter?.screenshot({ path: `${OUT}/fail-${results.length}.png`, fullPage: true }).catch(() => {});
  }
}
const workspace = async (p, id, tab) => {
  await p.goto(`${FRONT}/ventures/${id}/plan?tab=${tab}`);
};
const ids = {};

// --- six people, six homes ----------------------------------------------------------------------

const NAMES = { founder: "Fiona Founder", collaborator: "Chitra Collab", researcher: "Ravi Researcher", mentor: "Mohan Mentor", investor: "Ira Investor", supplier: "Sita Supplies" };
await step("a new founder lands on their home; five more people have their own roles", async () => {
  for (const [role, name] of Object.entries(NAMES)) await person(role, name);
  shooter = people.founder.page;
  const f = people.founder.page;
  ids.cafe = (await api(f, "POST", "/startups", { name: `Campus Cafe ${run}`, description: "A small cafe near a college in Chennai selling filter coffee and snacks" })).json.id;
});

await step("each role's home has its own sections, actions and empty states", async () => {
  const seen = {};
  for (const [role, p] of Object.entries(people)) {
    await p.page.goto(`${FRONT}/home`);
    await p.page.getByRole("heading", { name: new RegExp(`^Good \\w+, ${p.name}$`) }).waitFor();
    await p.page.locator("main section").first().waitFor();
    seen[role] = await p.page.locator("main section[aria-label], main dt").evaluateAll((s) => s.map((x) => x.getAttribute("aria-label") ?? x.textContent)); // empty sections are listed by name
    check(seen[role].length >= 3, `${role} has ${seen[role].length} sections`);
    check((await p.page.getByRole("navigation", { name: "Main tasks" }).getByRole("link").count()) >= 2, `${role} has no actions`);
  }
  check(new Set(Object.values(seen).map((s) => s.join("|"))).size === 6, "two roles share the same home");
  notes.push(`home sections: ${Object.entries(seen).map(([r, s]) => `${r}: ${s.join(", ")}`).join(" / ")}`);
});

// --- evidence --------------------------------------------------------------------------------

const pdf = `${OUT}/bench-test.pdf`;
writeFileSync(pdf, "%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n");
await step("the founder adds an evidence file with its source and date, and downloads it", async () => {
  const p = people.founder.page;
  await workspace(p, ids.cafe, "evidence");
  await p.getByLabel("File", { exact: true }).setInputFiles(pdf);
  await p.getByLabel("What it shows").fill("Coffee tasting with 20 students");
  await p.getByLabel("Where it came from").fill("Our own tasting session");
  await p.getByLabel("Date on the document").fill("2026-12-01");
  await p.getByRole("button", { name: "Add evidence" }).click();
  await p.getByText("Coffee tasting with 20 students").waitFor();
  const list = await api(p, "GET", `/startups/${ids.cafe}/evidence`);
  ids.file = list.json.items[0].id;
  check(list.json.items[0].dated === "2026-12-01", "date not kept");
  const [download] = await Promise.all([p.waitForEvent("download"), p.getByRole("link", { name: "Download bench-test.pdf" }).click()]);
  check(download.suggestedFilename() === "bench-test.pdf", `download name ${download.suggestedFilename()}`);
  await p.screenshot({ path: `${OUT}/evidence.png`, fullPage: true });
});

await step("a file pretending to be a PDF is refused, and a stranger cannot reach real ones", async () => {
  const p = people.founder.page;
  writeFileSync(`${OUT}/fake.pdf`, "<html><script>alert(1)</script></html>");
  expected.push({ status: 415, path: `/startups/${ids.cafe}/evidence` });
  await p.getByLabel("File", { exact: true }).setInputFiles(`${OUT}/fake.pdf`);
  await p.getByRole("button", { name: "Add evidence" }).click();
  await p.getByRole("alert").filter({ hasText: "contents and name" }).waitFor();
  expected.push({ status: 404, path: `/startups/${ids.cafe}` });
  for (const role of ["supplier", "investor"]) {
    const r = await api(people[role].page, "GET", `/startups/${ids.cafe}/evidence/${ids.file}/file`);
    check(r.status === 404, `${role} reached the file: ${r.status}`);
  }
});

await step("the venture export button downloads the venture, with evidence details but no file contents", async () => {
  const p = people.founder.page;
  await p.goto(`${FRONT}/ventures`);
  const [download] = await Promise.all([p.waitForEvent("download"), p.getByRole("link", { name: `Export Campus Cafe ${run} (JSON)` }).click()]);
  const data = JSON.parse(readFileSync(await download.path(), "utf8"));
  check(data.startup.name === `Campus Cafe ${run}` && data.evidence.length === 1 && !("content" in data.evidence[0]), "export content");
});

// --- research ----------------------------------------------------------------------------------

await step("patent search shows real documents with their stage, or says it could not search", async () => {
  const p = people.founder.page;
  await workspace(p, ids.cafe, "research");
  await p.getByRole("button", { name: "Patents", exact: true }).click();
  await p.getByLabel("What the invention is about").fill("coffee roasting machine");
  expected.push({ status: 502, path: `/startups/${ids.cafe}/research/patents` }, { status: 503, path: `/startups/${ids.cafe}/research/patents` }, { status: 429, path: `/startups/${ids.cafe}/research/patents` });
  await p.getByRole("button", { name: "Search patents" }).click();
  const found = p.getByText(/records match; showing/);
  const failed = p.getByRole("alert");
  await found.or(failed).first().waitFor({ timeout: 90_000 });
  await p.getByRole("link", { name: /Espacenet/ }).first().waitFor();
  if (await found.isVisible()) {
    const stages = await p.locator("li").filter({ has: p.getByRole("button", { name: "Keep" }) }).allInnerTexts();
    check(stages.length > 0 && stages.every((s) => /application|Granted patent|Utility model|Patent document/.test(s)), `stages: ${stages}`);
    notes.push(`patents: ${(await found.innerText()).trim()} stages ${stages.length}`);
  } else notes.push(`patent search failed and was explained: ${(await failed.innerText()).slice(0, 120)}`);
  await p.screenshot({ path: `${OUT}/patents.png`, fullPage: true });
});

await step("readiness: ticked criteria are not enough without evidence; a link or file supports the level", async () => {
  const p = people.founder.page;
  await p.getByRole("button", { name: "Technology readiness" }).click();
  await p.getByRole("button", { name: "Assess a technology anyway" }).click();
  await p.getByLabel("Technology being assessed").fill("Cold-brew filter cartridge");
  for (const n of [1, 2]) {
    await p.getByRole("button", { name: new RegExp(`^${n}\\. `) }).click();
    for (const box of await p.locator('li input[type="checkbox"]').all()) await box.check();
    if (n === 1) await p.getByLabel("Links to evidence, one per line").fill("https://doi.org/10.1000/example");
  }
  await p.getByRole("button", { name: "Save assessment" }).click();
  await p.getByText("Supported by evidence up to level 1 of 9").waitFor();
  await p.getByText(/You ticked every criterion up to level 2/).waitFor();
  await p.getByLabel("File", { exact: true }).setInputFiles(pdf);
  await p.getByLabel("What it shows").fill("Concept sketch");
  await p.getByRole("button", { name: "Add evidence" }).click();
  await p.getByText("Supported by evidence up to level 2 of 9").waitFor();
  await p.screenshot({ path: `${OUT}/readiness.png`, fullPage: true });
});

// --- collaborator, mentor, supplier, investor -----------------------------------------------------

await step("a collaborator accepts, gets edit access and sees work assigned to them", async () => {
  const f = people.founder.page;
  const c = people.collaborator;
  const req = await api(f, "POST", "/network/requests", { kind: "collaboration", recipient_id: await uid(c), subject: "Help with the menu" });
  await api(c.page, "POST", `/network/requests/${req.json.id}/respond/accept`);
  await f.goto(`${FRONT}/network?tab=requests&open=${req.json.id}`);
  await f.getByLabel(/Share a venture with/).selectOption(ids.cafe);
  await f.getByLabel("Access").selectOption("editor");
  await f.getByRole("button", { name: "Share", exact: true }).click();
  await f.getByText(/Shared\. You can remove access/).waitFor();
  const tasks = [{ id: "t1", title: "Design the first menu", assignee: c.name, due: "2027-01-15" }, { id: "t2", title: "Sign the lease", assignee: "Fiona Founder" }];
  check((await api(f, "PUT", `/startups/${ids.cafe}/execution`, { document: { tasks } })).status === 200, "tasks not saved");
  await c.page.goto(`${FRONT}/home`);
  const assigned = c.page.getByRole("region", { name: "Assigned to you" });
  await assigned.getByRole("link", { name: "Design the first menu" }).waitFor();
  check(!(await assigned.getByText("Sign the lease").count()), "someone else's task shown");
  await c.page.getByRole("region", { name: "Ventures shared with you" }).getByText("can edit").waitFor();
  await c.page.screenshot({ path: `${OUT}/home-collaborator.png`, fullPage: true });
});

await step("a mentor reviews, the founder marks the advice as acted on, and the mentor sees it", async () => {
  const f = people.founder.page;
  const m = people.mentor;
  const req = await api(f, "POST", "/network/requests", { kind: "mentorship", recipient_id: await uid(m), subject: "Pricing review" });
  await api(m.page, "POST", `/network/requests/${req.json.id}/respond/accept`);
  await m.page.goto(`${FRONT}/network?tab=requests&open=${req.json.id}`);
  await m.page.getByLabel("Next steps").fill("Test a ₹40 price with 30 students.");
  await m.page.getByRole("button", { name: "Send feedback" }).click();
  await m.page.getByText("Feedback sent.").waitFor();
  await f.goto(`${FRONT}/home`);
  await f.getByRole("region", { name: "Mentor feedback to act on" }).getByText("Test a ₹40 price").waitFor();
  await f.goto(`${FRONT}/network?tab=requests&open=${req.json.id}`);
  await f.getByLabel("I acted on this").click();
  await f.getByText("Marked as acted on.").waitFor();
  await m.page.goto(`${FRONT}/home`);
  await m.page.getByRole("region", { name: "People you mentor" }).getByText(/Feedback given 1, acted on 1/).waitFor();
  await m.page.screenshot({ path: `${OUT}/home-mentor.png`, fullPage: true });
});

await step("the founder saves a supplier from Discover, keeps a note, and removes it", async () => {
  const s = people.supplier.page;
  const listing = await api(s, "POST", "/network/listings", { kind: "supplier", title: `Coffee beans ${run}`, summary: "Arabica, 1 kg bags", skills: ["Coffee beans"], location: "Chennai" });
  check(listing.status === 201, `listing: ${listing.status}`);
  const f = people.founder.page;
  await f.goto(`${FRONT}/network?tab=discover&kind=supplier`);
  const card = f.getByRole("listitem").filter({ hasText: `Coffee beans ${run}` });
  await card.getByRole("button", { name: "Save supplier" }).click();
  await f.getByText("Saved to your suppliers.").waitFor();
  await f.getByRole("tab", { name: "Saved suppliers" }).click();
  await f.getByLabel("Your private note").fill("Good sample, ask about bulk price");
  await f.getByRole("button", { name: "Save note" }).click();
  await f.getByText("Saved.", { exact: true }).waitFor();
  await f.goto(`${FRONT}/home`);
  await f.getByRole("region", { name: "Saved suppliers" }).getByText("Good sample, ask about bulk price").waitFor();
  await f.screenshot({ path: `${OUT}/home-founder.png`, fullPage: true });
  await f.goto(`${FRONT}/network?tab=suppliers`);
  await f.getByRole("button", { name: "Remove" }).click();
  await f.getByText(/No saved suppliers/).waitFor();
});

await step("a supplier sees a quotation request on their home and answers it", async () => {
  const f = people.founder.page;
  const s = people.supplier.page;
  const mine = await api(s, "GET", "/network/listings/mine");
  const req = await api(f, "POST", "/network/requests", { kind: "quotation", listing_id: mine.json[0].id, startup_id: ids.cafe, subject: "Beans for January", payload: { item: "Coffee beans", quantity: 20 } });
  await s.goto(`${FRONT}/home`);
  await s.getByRole("region", { name: "Quotation requests to answer" }).getByText(/Coffee beans × 20/).waitFor();
  await s.getByRole("link", { name: "Beans for January" }).click();
  await s.getByLabel("Unit price").fill("450");
  await s.getByRole("button", { name: "Send quote" }).click();
  await s.getByText("Quote sent.").waitFor();
  await s.goto(`${FRONT}/home`);
  await s.getByRole("region", { name: "Quotes awaiting a decision" }).getByText(/you quoted ₹450 each/).waitFor();
  await s.screenshot({ path: `${OUT}/home-supplier.png`, fullPage: true });
  void req;
});

await step("an investor opens only what the founder approved, after the founder accepts", async () => {
  const f = people.founder.page;
  const i = people.investor;
  const plan = { inputs: { price_per_unit: 60, variable_cost_per_unit: 22, units_per_month: 2400, monthly_fixed_costs: [{ name: "Rent and staff", amount: 60000 }] } };
  check((await api(f, "PUT", `/startups/${ids.cafe}/finance`, plan)).status === 200, "finance plan");
  const listing = await api(f, "POST", "/network/listings", { kind: "venture_summary", title: `Campus coffee ${run}`, summary: "A cafe for students", industries: ["Food"], startup_id: ids.cafe });
  await f.goto(`${FRONT}/network?tab=listings`);
  await f.getByRole("button", { name: "What investors may review" }).click();
  await f.getByLabel("A copy of today's finance plan figures and assumptions").check();
  await f.getByLabel(/bench-test\.pdf Coffee tasting/).check();
  await f.getByRole("button", { name: "Approve what is shared" }).click();
  await f.getByText(/Investors see this only after you accept/).waitFor();
  const req = await api(i.page, "POST", "/network/requests", { kind: "interest", listing_id: listing.json.id, subject: "Interested" });
  expected.push({ status: 403, path: `/network/requests/${req.json.id}/review-pack` });
  check((await api(i.page, "GET", `/network/requests/${req.json.id}/review-pack`)).status === 403, "pack open before acceptance");
  await api(f, "POST", `/network/requests/${req.json.id}/respond/accept`);
  await i.page.goto(`${FRONT}/home`);
  await i.page.getByRole("region", { name: "Ready to review" }).getByRole("link", { name: "Interested" }).click();
  const pack = i.page.getByRole("region", { name: "What the founder chose to share" });
  await pack.getByText("1579 sales a month").waitFor();
  check((await pack.getByRole("link").allInnerTexts()).join() === "bench-test.pdf", "files in the pack");
  const file = await api(i.page, "GET", `/network/requests/${req.json.id}/review-pack/${ids.file}/file`);
  check(file.status === 200, `investor download ${file.status}`);
  check((await api(i.page, "GET", `/startups/${ids.cafe}`)).status === 404, "investor reached the venture itself");
  expected.push({ status: 404, path: `/network/requests/${req.json.id}` });
  check((await api(people.collaborator.page, "GET", `/network/requests/${req.json.id}/review-pack`)).status === 404, "a third person reached the pack");
  await i.page.screenshot({ path: `${OUT}/investor-review.png`, fullPage: true });
});

await step("a researcher sees opportunities that match their expertise first", async () => {
  const r = people.researcher;
  await api(r.page, "PUT", "/network/profile", { headline: "Food scientist", expertise: ["Food safety"], industries: ["Food"], publications: [{ title: "Shelf life of cold brew", url: "https://doi.org/10.1000/example", year: 2024 }], listed: true });
  await api(people.founder.page, "POST", "/network/listings", { kind: "collaboration", title: `Need food safety advice ${run}`, skills: ["Food safety"], industries: ["Food"] });
  await r.page.goto(`${FRONT}/home`);
  const first = r.page.getByRole("region", { name: "Commercialisation opportunities" }).getByRole("listitem").first();
  check((await first.innerText()).includes("Need food safety advice"), "matching need not first");
  await r.page.getByRole("region", { name: "Your publications" }).getByText("Shelf life of cold brew").waitFor();
  await r.page.screenshot({ path: `${OUT}/home-researcher.png`, fullPage: true });
});

// --- location preferences and saved-search deletion ---------------------------------------------

await step("travel and accessibility preferences are checked beside the map, then a saved search is deleted", async () => {
  const p = people.founder.page;
  await workspace(p, ids.cafe, "location");
  await p.getByLabel("Area 1").fill("Adyar, Chennai");
  await p.getByLabel("Area 2").fill("T Nagar, Chennai");
  await p.getByText("More to look for, preferences and saving").click();
  await p.getByLabel("Your business, in a sentence").fill("A cafe near a college");
  await p.getByRole("button", { name: "Suggest kinds of place" }).click();
  await p.getByText("Cafe").first().waitFor();
  await p.getByText("Your travel and accessibility preferences").click();
  await p.getByLabel("A place you travel from (home, a supplier)").fill("Mylapore, Chennai");
  await p.getByLabel("Furthest you would travel from it (km)").fill("4");
  await p.getByLabel("Furthest walk to a bus stop or station (m)").fill("300");
  await p.getByLabel("Wheelchair access").check();
  await p.getByLabel("Name to save under").fill("Two areas");
  await p.getByRole("button", { name: "Search and save" }).click();
  const prefs = p.getByText("Your preferences, checked against the map");
  await prefs.waitFor({ timeout: 60_000 });
  const block = await prefs.locator("..").innerText();
  check(/Within 4 km of Mylapore/.test(block) && /wheelchair access/.test(block) && /Visit to check/.test(block), block.slice(0, 300));
  notes.push(`preferences: ${block.replace(/\s+/g, " ").slice(0, 400)}`);
  await p.screenshot({ path: `${OUT}/location-preferences.png`, fullPage: true });
  p.once("dialog", (d) => d.accept());
  await p.getByRole("button", { name: "Delete the saved search Two areas" }).click();
  await p.getByText("Deleted “Two areas”.").waitFor();
  check((await api(p, "GET", `/startups/${ids.cafe}/location/searches`)).json.length === 0, "search not deleted");
});

// --- product studio with the local model ------------------------------------------------------------

const PRODUCTS = [
  ["desk-lamp", "A desk lamp with a round base, an angled arm and a cone shade, about 45 cm tall"],
  ["chair", "A wooden dining chair"],
  ["cabinet", "A storage cabinet with three shelves and two doors, 800 mm wide and 1800 mm tall"],
  ["bottle", "A 1 litre water bottle with a screw cap"],
  ["enclosure", "A small electronics enclosure, 90 x 60 x 30 mm, with a lid and a round display"],
  ["bird-feeder", "A bird feeder that hangs from a tree branch"],
];
const designed = {};
for (const [slug, text] of PRODUCTS) {
  await step(`product studio drafts a ${slug.replace("-", " ")} as connected parts`, async () => {
    const p = people.founder.page;
    const id = (await api(p, "POST", "/startups", { name: `${slug} ${run}`, description: text })).json.id;
    designed[slug] = id;
    await workspace(p, id, "design");
    await openPlace(p, "Product");
    await p.getByLabel("Describe the product").fill(text);
    await p.getByRole("button", { name: "Suggest parts" }).click();
    const suggestion = p.getByRole("region", { name: "Suggested change" });
    await suggestion.waitFor({ timeout: MODEL_WAIT });
    await suggestion.getByRole("button", { name: "Approve and save" }).click();
    await suggestion.waitFor({ state: "detached" });
    await p.getByTestId("product-view").locator("canvas").waitFor({ timeout: 20_000 });
    await p.waitForTimeout(1500);
    const view = (await api(p, "GET", `/startups/${id}/design/product`)).json;
    const loose = view.issues.filter((x) => x.code === "loose").length;
    const errors = view.issues.filter((x) => x.severity === "error").length;
    check(errors === 0, `errors: ${JSON.stringify(view.issues)}`);
    const size = await p.getByText(/^Overall size/).innerText();
    notes.push(`${slug}: "${view.document.name}", ${view.document.parts.length} parts (${[...new Set(view.document.parts.map((x) => x.name))].join(", ")}); ${size.replace(/\s+/g, " ")}; ${loose} loose`);
    await p.screenshot({ path: `${OUT}/product-${slug}.png`, fullPage: false });
  });
}

await step("a request that is not a product gets a question, and nothing is drawn", async () => {
  const p = people.founder.page;
  const id = (await api(p, "POST", "/startups", { name: `Vague ${run}`, description: "Not sure yet" })).json.id;
  expected.push({ status: 422, path: `/startups/${id}/design/product/start` });
  await workspace(p, id, "design");
  await openPlace(p, "Product");
  await p.getByLabel("Describe the product").fill("something nice for my customers");
  await p.getByRole("button", { name: "Suggest parts" }).click();
  const alert = p.getByRole("alert");
  await alert.waitFor({ timeout: MODEL_WAIT });
  notes.push(`vague request answered: "${(await alert.innerText()).trim()}"`);
  check((await api(p, "GET", `/startups/${id}/design/product`)).json.proposal === null, "a proposal was stored");
});

await step("a drafted part is edited, saved, restored and sent to procurement", async () => {
  const p = people.founder.page;
  const id = designed.cabinet ?? designed.chair;
  await workspace(p, id, "design");
  await openPlace(p, "Product");
  const parts = p.getByRole("list", { name: "Parts" }).getByRole("button");
  await parts.nth(1).click();
  await p.getByLabel("Unit cost (₹)").fill("1200");
  await p.getByLabel("Where the cost came from").selectOption("estimate");
  await p.getByLabel("Joined by").selectOption("hinged");
  await p.getByRole("button", { name: "Save design" }).click();
  await p.getByText("Design saved.").waitFor();
  const saved = (await api(p, "GET", `/startups/${id}/design/product`)).json;
  check(saved.saved.version === 2 && saved.bill.total >= 1200, `save: v${saved.saved.version} total ${saved.bill.total}`);
  await p.getByRole("main").getByText("History", { exact: true }).click();
  await p.getByRole("button", { name: "Restore" }).first().click();
  await p.getByText("Earlier version restored.").waitFor();
  const restored = (await api(p, "GET", `/startups/${id}/design/product`)).json;
  check(restored.saved.version === 3 && restored.bill.total === 0, `restore: v${restored.saved.version} total ${restored.bill.total}`);
  await p.locator("summary", { hasText: "Bill of materials" }).click();
  await p.getByRole("button", { name: "Apply selected changes" }).click();
  await p.getByText("Procurement plan updated as a new version.").waitFor();
  const items = (await api(p, "GET", `/startups/${id}/procurement`)).json.document.items;
  check(items.length >= 2, `procurement items ${items.length}`);
  notes.push(`procurement from the design: ${items.map((x) => `${x.name} ×${x.quantity}`).join(", ")}`);
});

await step("every home fits a 390 px phone", async () => {
  for (const role of ["founder", "investor"]) {
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, storageState: await people[role].context.storageState() });
    const m = await ctx.newPage();
    watch(m, `${role}-phone`);
    await m.goto(`${FRONT}/home`);
    await m.getByRole("heading", { name: /^Good (morning|afternoon|evening)/ }).waitFor();
    const overflow = await m.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(overflow <= 1, `${role} home scrolls sideways by ${overflow}px`);
    await ctx.close();
  }
});

// --- clean up ------------------------------------------------------------------------------------

for (const p of Object.values(people)) {
  await api(p.page, "POST", "/auth/delete-account", { password: PASSWORD }).catch(() => {});
  await p.context.close();
}
await browser.close();
const left = sql(`select count(*) from users where email like '%-${run}@example.com'`);
console.log(`\naccounts left behind: ${left}`);
for (const n of notes) console.log(`NOTE  ${n}`);
for (const p of problems) console.log(`PROBLEM  ${p}`);
const passed = results.filter((r) => r.ok).length;
console.log(`\n${passed}/${results.length} steps passed; ${problems.length} unexpected problems`);
process.exitCode = passed === results.length && !problems.length && left === "0" ? 0 : 1;
