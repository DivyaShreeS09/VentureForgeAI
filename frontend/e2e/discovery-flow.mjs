// Real-browser check of the seven discovery questions: which follow-up questions appear, that
// undecided answers stay undecided, and that the answers steer the blueprint, the suggested
// steps and the assistant. Five different ventures; changing one venture's answers changes its advice.
//
//   node e2e/discovery-flow.mjs <frontend-url> <api-base-url> <postgres-container> <database> <output-dir>
//
// Needs an isolated, migrated database, Ollama, the frontend pointed at that backend, and Chrome.
// One temporary account, deleted at the end.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const [FRONT, API, CONTAINER, DATABASE, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: discovery-flow.mjs <frontend> <api> <container> <database> <outdir>");
mkdirSync(OUT, { recursive: true });
const run = Date.now().toString(36);
const PASSWORD = "Correct-Horse-9";
const email = `founder-${run}@example.com`;
const results = [];
const problems = [];

const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
const page = await context.newPage();
page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) problems.push(`console error: ${m.text().slice(0, 200)}`); });
page.on("response", (r) => {
  if (r.status() >= 400 && r.url().startsWith(API) && !(r.status() === 401 && r.url().endsWith("/auth/me"))) problems.push(`unexpected ${r.status()} ${r.request().method()} ${r.url().slice(API.length)}`);
});

const check = (c, m) => { if (!c) throw new Error(m); };
const sql = (q) => execFileSync("docker", ["exec", CONTAINER, "psql", "-U", "ventureforge", "-d", DATABASE, "-t", "-A", "-c", q], { encoding: "utf8" }).trim();
async function step(name, fn) {
  const from = Date.now();
  try {
    await fn();
    results.push(true);
    console.log(`PASS  ${name} (${Math.round((Date.now() - from) / 1000)} s)`);
  } catch (error) {
    results.push(false);
    console.log(`FAIL  ${name}\n      ${String(error).split("\n")[0]}\n      ${(String(error.stack).match(/discovery-flow\.mjs:\d+/) || [""])[0]}`);
    await page.screenshot({ path: `${OUT}/fail-${results.length}.png`, fullPage: true }).catch(() => {});
  }
}
const get = (path) => page.evaluate(async (url) => (await fetch(url, { credentials: "include" })).json(), `${API}${path}`);
const button = (name) => page.getByRole("button", { name, exact: true });
const option = (name) => page.getByRole("radio", { name, exact: true }).or(page.getByRole("checkbox", { name, exact: true }));
const question = (n) => page.getByText(`Question ${n} of 7`).waitFor();
const place = () => page.getByRole("radiogroup", { name: "Where will it be?" });
const reach = () => page.getByRole("radiogroup", { name: "Which market will you reach?" });

/** Presses each question's answers in turn; null skips the question. */
async function answer(steps, words = "") {
  await page.goto(`${FRONT}/new/idea`);
  for (const [i, picks] of steps.entries()) {
    await question(i + 1);
    if (i === 0 && words) await page.getByRole("textbox", { name: /Already have an idea/ }).fill(words);
    if (picks === null) { await button("Skip").click(); continue; }
    for (const pick of picks) await (typeof pick === "string" ? option(pick).click() : pick());
    await button("Continue").click();
  }
  await page.getByRole("heading", { name: "Is this right?" }).waitFor();
}
const summary = async (label) => (await page.locator("dl > div").filter({ hasText: `${label} ·` }).first().innerText()).replace(/\s+/g, " ");
async function create(name) {
  await page.getByRole("region", { name: "My reading of it" }).getByText("Reading your answers…").waitFor({ state: "detached", timeout: 90_000 });
  await page.screenshot({ path: `${OUT}/${name.split(" ")[0].toLowerCase()}-summary.png`, fullPage: true });
  await page.getByLabel("Venture name").fill(name);
  await button("Create my blueprint").click();
  await page.waitForURL(/\/startups\/[0-9a-f-]{36}\/status/);
  const id = page.url().match(/startups\/([0-9a-f-]{36})/)[1];
  await page.waitForURL(/\/analyses\//, { timeout: 180_000 });
  return { id, guide: await get(`/startups/${id}/guide`) };
}
const titles = (guide) => guide.next_steps.map((s) => s.title).join(" | ");
async function blueprint(id) {
  await page.goto(`${FRONT}/ventures/${id}/plan?tab=blueprint`);
  // The parts open folded; the answers are in the first. The print copy holds the same words, hidden.
  await page.getByRole("button", { name: "What you are building" }).click();
  await page.getByText("Your direction").filter({ visible: true }).first().waitFor();
  await page.getByText("Startup budget").filter({ visible: true }).first().waitFor();
}
async function ask(id, text) {
  await page.goto(`${FRONT}/ventures/${id}/assistant`);
  await page.getByText("Ready", { exact: true }).waitFor({ timeout: 30_000 });
  await page.getByLabel("Message").fill(text);
  await button("Send").click();
  await button("Stop").waitFor({ timeout: 20_000 });
  await button("Send").waitFor({ timeout: 180_000 });
  return sql(`select m.content from messages m join conversations c on c.id=m.conversation_id where c.startup_id='${id}' and m.role='assistant' order by m.seq desc limit 1`);
}

let clinic, saas;
await step("sign up", async () => {
  await page.goto(`${FRONT}/sign-in`);
  await button("Create an account").click();
  await page.getByLabel("Your name").fill("Founder");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await button("Create account").click();
  await page.getByLabel(/I have saved this recovery code/).check();
  await button("Continue").click();
  await page.waitForURL(/\/home/);
});

await step("a clinic with a place in mind and a budget range: both reach the blueprint and the advice", async () => {
  await answer([
    ["A physical business"], ["I have an idea"], ["Individual consumers"],
    ["Physical premises", async () => check((await reach().count()) === 0, "premises alone asked for market reach"), "I have a location in mind",
      () => page.getByLabel("Place (optional)").fill("Anna Nagar, Chennai")],
    ["₹10 lakh – ₹50 lakh", "Industry knowledge or connections"], ["Evaluate costs and feasibility"], ["An independent full-time business"],
  ], "A physiotherapy clinic for people recovering from sports injuries.");
  check(/confirmed this Anna Nagar/.test(await summary("Location")), `location row: ${await summary("Location")}`);
  check(/would like ₹10 lakh – ₹50 lakh/.test(await summary("Startup budget")), `budget row: ${await summary("Startup budget")}`);
  clinic = await create("Clinic check");
  check(clinic.guide.workspaces.includes("location"), `no location workspace: ${clinic.guide.workspaces}`);
  check(clinic.guide.next_steps[0].title === "Work out what it costs", titles(clinic.guide));
  await blueprint(clinic.id);
  await page.getByText("Anna Nagar, Chennai").filter({ visible: true }).first().waitFor();
  await page.goto(`${FRONT}/ventures/${clinic.id}/plan?tab=location`);
  await page.waitForFunction(() => [...document.querySelectorAll("input")].some((i) => /Anna Nagar/.test(i.value)));
});

await step("software sold online with an exact dollar budget: no place is asked for or suggested", async () => {
  await answer([
    ["A digital product or software"], ["Building a prototype or MVP"], ["Businesses and professionals"],
    ["Entirely online", async () => check((await place().count()) === 0, "an online venture was asked for a place"), "International"],
    [() => page.getByLabel("Currency").selectOption("USD"), "Enter a specific amount", async () => {
      await button("Continue").click();
      await page.getByRole("alert").getByText("Enter the amount").waitFor();
      await page.getByRole("spinbutton").fill("12000");
    }, "Team or co-founders"], ["Build a prototype or software"], ["A scalable startup"],
  ], "Software that warns freight companies when a refrigerated container is getting too warm.");
  check((await page.getByText("Location ·").count()) === 0, "the summary shows a location");
  check(/\$12,000/.test(await summary("Startup budget")), await summary("Startup budget"));
  saas = await create("Software check");
  check(!saas.guide.workspaces.includes("location") && saas.guide.workspaces.includes("software"), `workspaces: ${saas.guide.workspaces}`);
  check(!/Look at the area/.test(titles(saas.guide)), titles(saas.guide));
  await blueprint(saas.id);
  await page.getByText(/USD 12,000/).filter({ visible: true }).first().waitFor();
});

await step("making things, comparing two places, unsure of the budget: places compared, costs offered, no figure invented", async () => {
  await answer([
    ["A physical product"], ["Validating my idea"], ["Government or public institutions", "Communities and nonprofit organizations"],
    ["Manufacturing or production", "Comparing multiple locations", () => page.getByLabel("Place 1").fill("Hosur"), () => button("Add another place").click(), () => page.getByLabel("Place 2").fill("Coimbatore")],
    ["Not sure: help me estimate", "Nothing yet"], ["Understand customers and competitors"], ["Social or environmental impact"],
  ], "Low-cost flood barriers made from recycled plastic for riverside villages.");
  check(/Hosur, Coimbatore/.test(await summary("Location")), await summary("Location"));
  check(/Still open/.test(await summary("Startup budget")), await summary("Startup budget"));
  const { id, guide } = await create("Barrier check");
  check(/Compare your locations/.test(titles(guide)) && /Work out what it costs/.test(titles(guide)), titles(guide));
  check(sql(`select count(*) from venture_facts where startup_id='${id}' and key like '%budget%' and is_current`) === "0", "an undecided budget was saved as a fact");
});

await step("nothing decided: 'not sure' stands alone, skipping works, and every workspace stays open", async () => {
  await answer([
    ["Not sure yet"], ["Exploring possible ideas"],
    ["Individual consumers", "Not sure yet", async () => check((await page.getByRole("checkbox", { checked: true }).count()) === 1, "'not sure' was kept beside another answer")],
    null, ["No initial budget: exploring free options"], ["Not sure yet"], null,
  ]);
  await page.getByText("Every workspace stays open").waitFor({ timeout: 90_000 });
  const { guide, id } = await create("Undecided check");
  check(guide.label === null && guide.workspaces.length === 0, `assumed ${guide.label} ${guide.workspaces}`);
  check(guide.next_steps[0].title === "Explore ideas with the assistant", titles(guide));
  await blueprint(id);
  await page.getByText("Not decided yet").filter({ visible: true }).first().waitFor();
});

await step("a half-finished draft resumes, and on a phone the keyboard alone can answer", async () => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${FRONT}/new/idea`);
  await question(1);
  await option("A combination of these").focus();
  await page.keyboard.press("Space");
  await option("A service-based business").first().focus();
  await page.keyboard.press("Enter");
  await button("Continue").click();
  await question(2);
  await page.reload();
  await page.getByText("Continuing your saved draft.").waitFor();
  await question(2);
  const [wide, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  check(wide <= screen + 1, `the page scrolls sideways: ${wide} > ${screen}`);
  await page.screenshot({ path: `${OUT}/phone.png`, fullPage: true });
  await button("Start again").click();
  await question(1);
  await page.setViewportSize({ width: 1280, height: 900 });
});

await step("changing the software venture's answers changes its workspaces, steps and facts", async () => {
  await page.goto(`${FRONT}/ventures/${saas.id}/answers`);
  await button("Edit: How it operates").click();
  await option("Hybrid: online and physical").click();
  check(!(await option("Entirely online").getAttribute("aria-checked").then((v) => v === "true")), "online stayed beside hybrid");
  await option("Help me find a suitable location").click();
  await button("Continue").click();
  await button("Edit: Startup budget").click();
  await page.getByLabel("Currency").selectOption("INR");
  await option("₹10,000 – ₹50,000").click();
  await button("Continue").click();
  await button("Save my answers").click();
  await page.waitForURL(/tab=blueprint/);
  const after = await get(`/startups/${saas.id}/guide`);
  check(after.workspaces.includes("location"), `workspaces: ${after.workspaces}`);
  check(/Look at the area/.test(titles(after)), titles(after));
  const facts = sql(`select key||'='||value from venture_facts where startup_id='${saas.id}' and is_current`);
  check(/50,000/.test(facts) && !/12,000/.test(facts), facts);
});

await step("the assistant knows the answers and does not ask for them again", async () => {
  const reply = await ask(clinic.id, "Remind me: what location and starting budget did I give you?");
  console.log(`      reply: ${reply.replace(/\s+/g, " ").slice(0, 300)}`);
  check(/Anna Nagar/i.test(reply), "no location in the reply");
  check(/10 lakh|10,00,000|1,000,000/i.test(reply) && /50 lakh|50,00,000|5,000,000/i.test(reply), "no budget range in the reply");
});

await step("clean up the temporary account", async () => {
  await page.goto(`${FRONT}/account`);
  await page.getByLabel("Confirm with your password").fill(PASSWORD);
  await button("Delete my account").click();
  await page.waitForURL(`${FRONT}/`);
  check(sql(`select count(*) from users where email='${email}'`) === "0", "the account still exists");
});

await browser.close();
console.log(`\nproblems: ${problems.length ? `\n${problems.join("\n")}` : "none"}`);
const passed = results.filter(Boolean).length;
console.log(`${passed}/${results.length} steps passed; ${problems.length} unexpected browser problem(s)`);
process.exit(passed < results.length || problems.length ? 1 : 0);
