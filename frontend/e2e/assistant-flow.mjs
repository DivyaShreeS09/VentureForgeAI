// Real-browser check of the conversational assistant, venture memory and sharing.
//
//   node e2e/assistant-flow.mjs <frontend-url> <api-base-url> <postgres-container> <database> <output-dir>
//
// Needs a running backend with an isolated, migrated database and a reachable Ollama, the
// frontend dev server (pointed at that backend) and Chrome. Uses temporary accounts only and
// deletes them at the end; nothing here touches existing accounts or ventures.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const [FRONT, API, CONTAINER, DATABASE, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: assistant-flow.mjs <frontend> <api> <container> <database> <outdir>");
mkdirSync(OUT, { recursive: true });

const run = Date.now().toString(36);
const PASSWORD = "Correct-Horse-9";
const alice = `alice-${run}@example.com`;
const bob = `bob-${run}@example.com`;
const MODEL_WAIT = 150_000; // a cold local model can take a while to produce its first token

const results = [];
const problems = [];
const expectedFailures = [];

async function step(name, fn) {
  try {
    await fn();
    results.push({ name, ok: true });
    console.log(`PASS  ${name}`);
  } catch (error) {
    results.push({ name, ok: false, error: String(error).split("\n")[0] });
    console.log(`FAIL  ${name}\n      ${String(error).split("\n")[0]}`);
  }
}
const check = (condition, message) => {
  if (!condition) throw new Error(message);
};
const expectStatus = (path, status) => expectedFailures.push({ path, status });

function sql(statement) {
  return execFileSync(
    "docker",
    ["exec", CONTAINER, "psql", "-U", "ventureforge", "-d", DATABASE, "-t", "-A", "-c", statement],
    { encoding: "utf8" },
  ).trim();
}

const browser = await chromium.launch({ channel: "chrome", headless: true });

function watch(page, label) {
  page.on("pageerror", (e) => problems.push(`[${label}] page error: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error" && !/Failed to load resource/.test(m.text()))
      problems.push(`[${label}] console error: ${m.text().slice(0, 200)}`);
  });
  page.on("requestfailed", (r) => {
    // A reload or Stop deliberately aborts an open event stream.
    if (!/ERR_ABORTED/.test(r.failure()?.errorText ?? ""))
      problems.push(`[${label}] request failed: ${r.url()} ${r.failure()?.errorText}`);
  });
  page.on("response", (r) => {
    if (r.status() < 400 || !r.url().startsWith(API)) return;
    const path = r.url().slice(API.length);
    if (expectedFailures.some((e) => e.status === r.status() && path.startsWith(e.path))) return;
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

/** Calls the API from inside the page so the browser's own session cookie is used. */
async function api(page, method, path, body) {
  return page.evaluate(
    async ({ API, method, path, body }) => {
      const me = await fetch(`${API}/auth/me`, { credentials: "include" });
      const csrf = me.ok ? (await me.json()).csrf_token : "";
      const response = await fetch(`${API}${path}`, {
        method,
        credentials: "include",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: body ? JSON.stringify(body) : undefined,
      });
      let json = null;
      try {
        json = await response.json();
      } catch {
        /* no body */
      }
      return { status: response.status, json };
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

const composer = (page) => page.getByLabel("Message");
const sendButton = (page) => page.getByRole("button", { name: "Send" });
const log = (page) => page.getByRole("log");

/** Sends a message and resolves when the reply has finished streaming. */
async function say(page, text) {
  await composer(page).fill(text);
  await sendButton(page).click();
  await page.getByRole("button", { name: "Stop" }).waitFor({ timeout: 20_000 });
  await sendButton(page).waitFor({ timeout: MODEL_WAIT });
}


/** The composer must be fully on screen and not covered by anything (the floating dock, say). */
async function assertComposerClear(page, where) {
  const report = await page.evaluate(() => {
    const out = {};
    for (const [name, el] of [
      ["message box", document.querySelector("textarea")],
      ["send button", [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Send")],
      ["skip button", [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Skip this question")],
    ]) {
      if (!el) continue;
      const r = el.getBoundingClientRect();
      const probe = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      out[name] = {
        bottom: Math.round(r.bottom),
        rect: [r, ].map((q) => [q.left, q.top, q.width, q.height].map(Math.round).join(","))[0],
        covered: !(probe === el || el.contains(probe)),
        by: probe ? `${probe.tagName.toLowerCase()}.${String(probe.className).slice(0, 60)} "${(probe.textContent || "").trim().slice(0, 30)}"` : "nothing",
      };
    }
    return { width: window.innerWidth, wide: document.documentElement.scrollWidth, height: window.innerHeight, scroll: document.documentElement.scrollHeight, out };
  });
  check(report.wide <= report.width + 1, `${where}: the page scrolls sideways (${report.wide} > ${report.width})`);
  check(report.scroll <= report.height + 1, `${where}: the page itself scrolls (${report.scroll} > ${report.height})`);
  for (const [name, v] of Object.entries(report.out)) {
    check(v.bottom <= report.height, `${where}: the ${name} is cut off (bottom ${v.bottom} > ${report.height})`);
    check(!v.covered, `${where}: the ${name} is covered by ${v.by} (rect ${v.rect}, viewport ${report.width}x${report.height})`);
  }
}

// The memory and sharing panel is closed until the toggle is pressed (desktop).
async function openSide(page) {
  const toggle = page.getByRole("button", { name: "Memory & sharing" });
  await toggle.waitFor({ timeout: 5_000 }).catch(() => {}); // hidden on phone widths
  if ((await toggle.isVisible()) && (await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
}

const memoryRow = (page, key) => page.locator("aside li", { has: page.getByRole("heading", { name: key }) });

let ventureId = "";
let conversationId = "";
const A = await newUser(undefined, "alice");

await step("sign up, open My ventures from the dock and see the empty state", async () => {
  await register(A.page, alice, "Alice");
  await A.page.getByRole("link", { name: "My ventures" }).first().click();
  await A.page.waitForURL(/\/ventures$/);
  await A.page.getByText("You have no ventures yet. Start one below.").waitFor();
  await A.page.screenshot({ path: `${OUT}/ventures-empty.png` });
});

await step("create a venture and land in its assistant with a fresh conversation", async () => {
  const create = A.page.getByRole("button", { name: "Create and start talking" });
  check(await create.isDisabled(), "create should be disabled until the form is valid");
  await A.page.getByLabel("Name").fill(`Campus Cafe ${run}`);
  await A.page.getByLabel("In a sentence or two, what is it?").fill("A cafe near a college in Chennai for students.");
  await create.click();
  await A.page.waitForURL(/\/ventures\/[0-9a-f-]{36}\/assistant/);
  ventureId = A.page.url().match(/ventures\/([0-9a-f-]{36})/)[1];
  await A.page.getByText(/I can read what you have saved for this venture/).waitFor();
  await A.page.getByText("Ready", { exact: true }).waitFor({ timeout: 20_000 });
  // The empty state says honestly what is and is not built.
  await A.page.getByText("I can help with:").waitFor({ timeout: 10_000 });
  const emptyText = await A.page.locator("main").innerText();
  for (const name of ["Strategy", "Finance", "Research", "Design", "Network", "Execution"]) {
    check(emptyText.includes(name), `${name} is not listed as something it can help with`);
  }
  check(!/Not built yet/.test(emptyText), "a built capability is still called not built");
  await A.page.screenshot({ path: `${OUT}/assistant-empty.png` });
});

await step("a natural-language message streams a reply, token by token", async () => {
  await composer(A.page).fill(
    "I want to open a cafe near a college in Chennai. I have 3 lakh and I know nothing about business.",
  );
  await sendButton(A.page).click();
  await A.page.getByRole("button", { name: "Stop" }).waitFor({ timeout: 20_000 });
  // Sample the reply while it is still arriving: it must grow across samples, not appear at once.
  const lengths = [];
  const deadline = Date.now() + MODEL_WAIT;
  while (Date.now() < deadline && (await sendButton(A.page).count()) === 0) {
    lengths.push((await log(A.page).innerText()).length);
    await A.page.waitForTimeout(400);
  }
  await sendButton(A.page).waitFor({ timeout: 5_000 });
  const distinct = new Set(lengths).size;
  check(distinct >= 3, `reply did not visibly stream (only ${distinct} distinct sizes observed)`);
  const text = await log(A.page).innerText();
  check(/cafe|coffee|budget|₹|lakh/i.test(text.split("I know nothing about business.")[1] ?? ""), `reply does not engage with the idea: ${text.slice(-400)}`);
  await A.page.screenshot({ path: `${OUT}/assistant-reply.png` });
});

await step("the budget was remembered as something the user said, with their own words as the source", async () => {
  await openSide(A.page);
  const row = memoryRow(A.page, "budget (₹)");
  await row.waitFor({ timeout: 15_000 });
  check(/300000/.test(await row.innerText()), "budget value is not 300000");
  const group = A.page.getByRole("region", { name: "What you told me" });
  check((await group.getByText(/300000/).count()) > 0, "budget is not under 'What you told me'");
  check(/I have 3 lakh|3 lakh/.test(await row.innerText()), "the user's quote is not shown");
  const detail = (await api(A.page, "GET", `/startups/${ventureId}/memory`)).json;
  const budget = detail.find((f) => f.key === "budget_inr");
  check(budget?.provenance === "user_provided", `budget provenance is ${budget?.provenance}`);
});

await step("a correction replaces the value and keeps the earlier version in history", async () => {
  await say(A.page, "Actually my budget is 4.5 lakh, not 3.");
  await openSide(A.page);
  const row = memoryRow(A.page, "budget (₹)");
  await A.page.waitForFunction(() => document.querySelector("aside")?.textContent?.includes("450000"), null, { timeout: 15_000 });
  check(/v2/.test(await row.innerText()), "version 2 is not shown");
  await row.getByRole("button", { name: "History" }).click();
  await row.getByText(/v1: 300000/).waitFor();
  await row.getByText(/v2: 450000/).waitFor();
  // A correction is called out in the chat itself, not only in the side panel.
  const notes = log(A.page).getByRole("list", { name: "Checks" }).last();
  await notes.waitFor({ timeout: 10_000 });
  check(/Corrected: budget_inr/.test(await notes.innerText()), "the correction note is not visible in the chat");
  await A.page.screenshot({ path: `${OUT}/memory-history.png` });
});

await step("the person can edit memory themselves; the edit is confirmed, not an AI suggestion", async () => {
  await A.page.getByLabel("Topic").fill("rent");
  await A.page.getByLabel("What to remember").fill("₹40,000 a month");
  await openSide(A.page);
  await A.page.getByRole("button", { name: "Remember this" }).click();
  const row = memoryRow(A.page, "rent");
  await row.waitFor();
  const facts = (await api(A.page, "GET", `/startups/${ventureId}/memory`)).json;
  const rent = facts.find((f) => f.key === "rent");
  check(rent && ["user_provided", "confirmed"].includes(rent.provenance), `rent provenance is ${rent?.provenance}`);
});

await step("a numeric question is answered by a calculation tool and shown with its source", async () => {
  await say(
    A.page,
    "Use the calculator to work out how many cups I must sell to break even if each cup sells for 120 rupees, costs 45 rupees to make, and my fixed costs are 60000 rupees a month.",
  );
  check(/800/.test(await log(A.page).innerText()), "the break-even answer (800 cups) is not shown");
  const details = log(A.page).locator("details", { hasText: "How this was answered" }).last();
  const fold = details.getByText("How this was answered");
  await fold.click();
  await details.getByText(/Source:/).first().waitFor({ timeout: 10_000 });
  await fold.click();
});

await step("the answer's plan and steps can be opened, and say which capability and tool were used", async () => {
  const details = log(A.page).locator("details", { hasText: "How this was answered" }).last();
  check(!(await details.evaluate((el) => el.open)), "the steps should be collapsed by default");
  await details.getByText("How this was answered").click();
  const text = await details.innerText();
  check(/Chose what to use: Finance/.test(text), `the plan does not name Finance: ${text.slice(0, 200)}`);
  check(/Ran (Money worked out|Break-even)/.test(text), "the money tool run is not listed");
  check(/Saved/.test(text), "the persist step is not listed");
  await details.scrollIntoViewIfNeeded();
  await A.page.screenshot({ path: `${OUT}/assistant-run-details.png` });
});

await step("Stop cancels a long reply, keeps the partial text and says so", async () => {
  await composer(A.page).fill("Write a very detailed twelve-step launch checklist with a paragraph for each step.");
  await sendButton(A.page).click();
  const stop = A.page.getByRole("button", { name: "Stop" });
  await stop.waitFor({ timeout: 20_000 });
  const before = (await log(A.page).innerText()).length;
  await A.page.waitForFunction((n) => document.querySelector('[role="log"]').innerText.length > n + 40, before, { timeout: MODEL_WAIT });
  await stop.click();
  await sendButton(A.page).waitFor({ timeout: 15_000 });
  await A.page.getByText("Stopped before finishing.").waitFor({ timeout: 10_000 });
  conversationId = (await api(A.page, "GET", `/startups/${ventureId}/conversations`)).json[0].id;
  const status = sql(
    `select status from messages where conversation_id='${conversationId}' and role='assistant' order by seq desc limit 1`,
  );
  check(status === "cancelled", `last assistant message status is '${status}'`);
});

await step("reloading the page resumes the same conversation and memory", async () => {
  await A.page.reload();
  await log(A.page).getByText(/I know nothing about business/).first().waitFor({ timeout: 15_000 });
  await A.page.getByText("Stopped before finishing.").waitFor();
  await openSide(A.page);
  await memoryRow(A.page, "budget (₹)").waitFor();
  check(/450000/.test(await memoryRow(A.page, "budget (₹)").innerText()), "corrected budget was lost");
  await assertComposerClear(A.page, "desktop");
  await A.page.screenshot({ path: `${OUT}/assistant-resumed.png` });
});

await step("a second venture has its own empty memory", async () => {
  await A.page.goto(`${FRONT}/ventures`);
  await A.page.getByLabel("Name").fill(`Tutor App ${run}`);
  await A.page.getByLabel("In a sentence or two, what is it?").fill("An AI tutoring app for school students.");
  await A.page.getByRole("button", { name: "Create and start talking" }).click();
  await A.page.waitForURL(/\/ventures\/[0-9a-f-]{36}\/assistant/);
  await openSide(A.page);
  await A.page.getByText(/Nothing is remembered yet/).waitFor();
  check((await A.page.getByText(/450000/).count()) === 0, "the first venture's budget leaked into the second");
  await A.page.goto(`${FRONT}/ventures`);
  await A.page.getByRole("heading", { name: new RegExp(`^Campus Cafe ${run}`) }).waitFor();
  await A.page.getByRole("heading", { name: new RegExp(`^Tutor App ${run}`) }).waitFor();
});

const B = await newUser(undefined, "bob");

await step("a second account cannot see, open or read the first account's venture", async () => {
  await register(B.page, bob, "Bob");
  await B.page.goto(`${FRONT}/ventures`);
  await B.page.getByText("You have no ventures yet. Start one below.").waitFor();
  expectStatus(`/startups/${ventureId}`, 404);
  expectStatus(`/conversations/${conversationId}`, 404);
  const direct = await api(B.page, "GET", `/startups/${ventureId}/memory`);
  check(direct.status === 404, `memory GET returned ${direct.status}, expected 404`);
  const convo = await api(B.page, "GET", `/conversations/${conversationId}`);
  check(convo.status === 404, `conversation GET returned ${convo.status}, expected 404`);
  await B.page.goto(`${FRONT}/ventures/${ventureId}/assistant`);
  await B.page.getByText("Venture not found").waitFor();
  check((await B.page.getByText(/450000|Chennai/).count()) === 0, "venture details are visible to a stranger");
});

await step("the owner shares as viewer; the viewer reads memory but cannot chat or change anything", async () => {
  await A.page.goto(`${FRONT}/ventures/${ventureId}/assistant`);
  await openSide(A.page);
  await A.page.getByRole("tab", { name: "Share" }).first().click();
  await A.page.getByLabel("Their email").fill(bob);
  await A.page.getByRole("button", { name: "Share" }).click();
  await A.page.getByRole("status").filter({ hasText: "Access saved." }).waitFor();
  await A.page.getByText(bob).waitFor();
  await A.page.screenshot({ path: `${OUT}/share-panel.png` });

  await B.page.goto(`${FRONT}/ventures`);
  await B.page.getByText("Shared with you, view only").waitFor();
  await B.page.getByRole("link", { name: "Assistant", exact: true }).first().click();
  await B.page.getByText(/view-only access to this venture/).waitFor();
  await openSide(B.page);
  await memoryRow(B.page, "budget (₹)").waitFor();
  check((await composer(B.page).count()) === 0, "a viewer has a message box");
  for (const name of ["Edit", "Confirm", "Delete", "Remember this"]) {
    check((await B.page.getByRole("button", { name }).count()) === 0, `a viewer sees the '${name}' control`);
  }
  check((await B.page.getByRole("tab", { name: "Share" }).count()) === 0, "a viewer sees the Share tab");
  await B.page.screenshot({ path: `${OUT}/viewer-view.png` });

  expectStatus(`/startups/${ventureId}/memory`, 403);
  expectStatus(`/startups/${ventureId}/conversations`, 403);
  const write = await api(B.page, "PUT", `/startups/${ventureId}/memory/rent`, { value: "free" });
  check(write.status === 403, `viewer memory write returned ${write.status}, expected 403`);
  const create = await api(B.page, "POST", `/startups/${ventureId}/conversations`, {});
  check(create.status === 403, `viewer conversation create returned ${create.status}, expected 403`);
  expectStatus(`/conversations/${conversationId}`, 404);
  const read = await api(B.page, "GET", `/conversations/${conversationId}`);
  check(read.status === 404, `viewer reading the owner's conversation returned ${read.status}, expected 404`);
});

await step("upgrading to editor lets them chat in their own conversation; the owner's stays private", async () => {
  await A.page.getByLabel("Access for Bob", { exact: true }).selectOption("editor");
  await A.page.waitForTimeout(500);
  await B.page.reload();
  await composer(B.page).waitFor({ timeout: 20_000 });
  await say(B.page, "Hello, I am helping with this cafe. What should we do first?");
  const text = await log(B.page).innerText();
  check(!/I know nothing about business/.test(text), "the owner's conversation is visible to the editor");
  await openSide(B.page);
  await memoryRow(B.page, "budget (₹)").getByRole("button", { name: "Edit" }).waitFor();
});

await step("revoking access removes the venture from the former member at once", async () => {
  await A.page.getByRole("button", { name: /Remove access for Bob/ }).click();
  await A.page.getByText("Access removed.").waitFor();
  await B.page.goto(`${FRONT}/ventures`);
  await B.page.getByText("You have no ventures yet. Start one below.").waitFor();
  await B.page.goto(`${FRONT}/ventures/${ventureId}/assistant`);
  await B.page.getByText("Venture not found").waitFor();
});

await step("a phone-sized screen uses tabs and does not overflow sideways", async () => {
  try {
  await A.page.setViewportSize({ width: 390, height: 844 });
  await A.page.goto(`${FRONT}/ventures/${ventureId}/assistant`);
  await composer(A.page).waitFor();
  check((await A.page.getByRole("tablist").first().isVisible()), "the tab bar is hidden on a phone");
  await A.page.getByRole("tab", { name: "Memory" }).first().click();
  await memoryRow(A.page, "budget (₹)").waitFor();
  const overflow = await A.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check(overflow <= 1, `the page overflows by ${overflow}px at 390px`);
  await A.page.screenshot({ path: `${OUT}/assistant-390-memory.png` });
  await A.page.getByRole("tab", { name: "Chat" }).first().click();
  await composer(A.page).waitFor();
  await assertComposerClear(A.page, "phone");
  await A.page.screenshot({ path: `${OUT}/assistant-390-chat.png` });
  } finally {
    await A.page.setViewportSize({ width: 1280, height: 800 });
  }
});

await step("the keyboard alone can send a message (Enter) and reach every control", async () => {
  await A.page.goto(`${FRONT}/ventures/${ventureId}/assistant`);
  await composer(A.page).focus();
  await A.page.keyboard.type("What is the single most important thing I should do this week?");
  await A.page.keyboard.press("Enter");
  await A.page.getByRole("button", { name: "Stop" }).waitFor({ timeout: 20_000 });
  await sendButton(A.page).waitFor({ timeout: MODEL_WAIT });
  const focusable = await A.page.evaluate(
    () => [...document.querySelectorAll("button, a, select, textarea, input")].filter((e) => e.tabIndex < 0 && !e.disabled).length,
  );
  check(focusable === 0, `${focusable} controls are removed from the tab order`);
});

await step("deleting a memory fact needs confirmation and removes its history", async () => {
  await openSide(A.page);
  const row = memoryRow(A.page, "rent");
  await row.getByRole("button", { name: "Delete" }).click();
  await row.getByRole("button", { name: "Yes, delete" }).click();
  await row.waitFor({ state: "detached" });
  check(sql(`select count(*) from venture_facts where key='rent'`) === "0", "history rows for rent still exist");
});

await step("clean up the temporary accounts", async () => {
  for (const [user, email] of [[A, alice], [B, bob]]) {
    await user.page.goto(`${FRONT}/account`);
    await user.page.getByLabel("Confirm with your password").fill(PASSWORD);
    await user.page.getByRole("button", { name: "Delete my account" }).click();
    await user.page.waitForURL(`${FRONT}/`);
    check(sql(`select count(*) from users where email = '${email}'`) === "0", `${email} still exists`);
  }
  check(sql(`select count(*) from startups where id = '${ventureId}'`) === "0", "the venture survived its owner");
});

await browser.close();

console.log("\n--- unexpected browser console / network problems ---");
if (problems.length === 0) console.log("none");
for (const p of problems) console.log(p);
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} steps passed; ${problems.length} unexpected browser problem(s)`);
process.exit(failed.length || problems.length ? 1 : 0);
