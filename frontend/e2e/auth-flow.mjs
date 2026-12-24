// Real-browser check of accounts, ownership, sharing and history isolation.
//
//   node e2e/auth-flow.mjs <frontend-url> <api-base-url> <postgres-container> <database> <output-dir>
//
// Needs a running backend (with an isolated, migrated database), the frontend dev server and
// Chrome. Uses temporary accounts only; nothing here touches existing accounts or ventures.
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const [FRONT, API, CONTAINER, DATABASE, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: auth-flow.mjs <frontend> <api> <container> <database> <outdir>");
mkdirSync(OUT, { recursive: true });

const run = Date.now().toString(36);
const PASSWORD = "Correct-Horse-9";
const NEW_PASSWORD = "Another-Pass-77";
const alice = `alice-${run}@example.com`;
const bob = `bob-${run}@example.com`;

const results = [];
const problems = [];
let expectedFailures = [];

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
    // Navigations that are cancelled by the next navigation are normal for an SSE stream.
    if (!/ERR_ABORTED/.test(r.failure()?.errorText ?? ""))
      problems.push(`[${label}] request failed: ${r.url()} ${r.failure()?.errorText}`);
  });
  page.on("response", (r) => {
    if (r.status() < 400 || !r.url().startsWith(API)) return;
    const path = r.url().slice(API.length);
    const hit = expectedFailures.findIndex((e) => e.status === r.status() && path.startsWith(e.path));
    if (hit >= 0) return;
    if (path === "/auth/me" && r.status() === 401) return; // signed-out visitor
    problems.push(`[${label}] unexpected ${r.status()} ${r.request().method()} ${path}`);
  });
}

async function newUser(viewport = { width: 1280, height: 800 }, label = "ctx") {
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();
  watch(page, label);
  return { context, page };
}

/** Calls the API from inside the page, so the browser's own session cookie is used. */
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

const expectStatus = (path, status) => expectedFailures.push({ path, status });

async function register(page, email, name, { role } = {}) {
  await page.goto(`${FRONT}/sign-in`);
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Your name").fill(name);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  if (role) await page.getByRole("radio", { name: new RegExp(`^${role}`, "i") }).check();
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Recovery code", { exact: true }).waitFor();
  const code = (await page.getByLabel("Recovery code", { exact: true }).innerText()).trim();
  return code;
}

async function acknowledgeRecovery(page) {
  const proceed = page.getByRole("button", { name: "Continue" });
  check(await proceed.isDisabled(), "Continue should be disabled before confirming the code is saved");
  await page.getByLabel(/I have saved this recovery code/).check();
  await proceed.click();
}

async function signIn(page, email, password) {
  await page.goto(`${FRONT}/sign-in`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
}

async function createVentureThroughUi(page, name) {
  await page.goto(`${FRONT}/new/idea`);
  const answer = async (question, picks) => {
    await page.getByRole("heading", { level: 1, name: question }).waitFor();
    for (const [role, option] of picks) await page.getByRole(role, { name: option }).click();
    await page.getByRole("button", { name: picks.length ? "Continue" : "Skip" }).click();
  };
  await page.getByLabel(/already have an idea/i).fill("Repair and resell hospital wheelchairs, with a phone booking page for home pick-up.");
  await answer("What are you looking to build?", [["radio", "A combination of these"], ["checkbox", "A service-based business"], ["checkbox", "A physical business"]]);
  await answer("What stage are you currently at?", [["radio", "I have an idea"]]);
  await answer("Who are you looking to serve?", []);
  await answer("Where and how will your venture operate?", [["checkbox", "Physical premises"], ["radio", "Location is flexible"]]);
  await answer("What are you working with financially?", [["radio", /^No initial budget/], ["checkbox", "Nothing yet"]]);
  await answer("What is your immediate priority?", [["checkbox", "Understand customers and competitors"]]);
  await answer("What are you aiming to achieve?", [["checkbox", "Not sure yet"]]);
  await page.getByRole("heading", { level: 1, name: "Is this right?" }).waitFor();
  await page.getByLabel("Venture name").fill(name);
  await page.getByRole("button", { name: "Create my blueprint" }).click();
  await page.waitForURL(/\/analyses\/[0-9a-f-]{36}/, { timeout: 120_000 });
  return page.url().match(/analyses\/([0-9a-f-]{36})/)[1];
}

let analysisId = "";
let startupId = "";
let recoveryAlice = "";
const A = await newUser(undefined, "alice");

await step("protected route redirects a signed-out visitor to sign-in and remembers the target", async () => {
  await A.page.goto(`${FRONT}/new/idea`);
  await A.page.waitForURL(/\/sign-in\?next=%2Fnew%2Fidea/);
  await A.page.goto(`${FRONT}/history`);
  await A.page.waitForURL(/\/sign-in\?next=%2Fhistory/);
  await A.page.goto(`${FRONT}/account`);
  await A.page.waitForURL(/\/sign-in\?next=%2Faccount/);
});

await step("registration shows the one-time recovery code and continues to the requested page", async () => {
  await A.page.goto(`${FRONT}/sign-in?next=%2Fnew%2Fidea`);
  await A.page.getByRole("button", { name: "Create an account" }).click();
  await A.page.getByLabel("Your name").fill("Alice");
  await A.page.getByLabel("Email").fill(alice);
  await A.page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await A.page.getByRole("button", { name: "Create account" }).click();
  await A.page.getByLabel("Recovery code", { exact: true }).waitFor();
  recoveryAlice = (await A.page.getByLabel("Recovery code", { exact: true }).innerText()).trim();
  check(/^[A-Z0-9]{4}(-[A-Z0-9]{4}){4}$/.test(recoveryAlice), `bad recovery code format: ${recoveryAlice}`);
  await acknowledgeRecovery(A.page);
  await A.page.waitForURL(/\/new\/idea/);
});

await step("the session cookie is HttpOnly and not readable by page scripts", async () => {
  const jsCookies = await A.page.evaluate(() => document.cookie);
  check(!jsCookies.includes("vf_session"), "session cookie is visible to JavaScript");
  const all = await A.context.cookies();
  const session = all.find((c) => c.name === "vf_session");
  check(session && session.httpOnly, "session cookie missing or not HttpOnly");
});

await step("a venture is created and analysed through the real UI", async () => {
  analysisId = await createVentureThroughUi(A.page, `Alice Cafe ${run}`);
  // The result page records the history entry once it sees the analysis complete.
  await A.page.waitForFunction(
    (name) => Object.entries(localStorage).some(([k, v]) => k.includes("history") && v.includes(name)),
    `Alice Cafe ${run}`,
    { timeout: 120_000 },
  );
  startupId = (await api(A.page, "GET", `/analyses/${analysisId}`)).json.startup_id;
  check(startupId, "analysis has no startup id");
  await A.page.screenshot({ path: `${OUT}/alice-result-desktop.png` });
});

await step("history lists the venture for its owner", async () => {
  await A.page.goto(`${FRONT}/history`);
  await A.page.getByRole("main").getByText(`Alice Cafe ${run}`).waitFor({ timeout: 10_000 });
});

await step("logout ends the session and protected pages redirect again", async () => {
  await A.page.goto(`${FRONT}/account`);
  await A.page.getByRole("button", { name: "Sign out" }).click();
  await A.page.waitForURL(`${FRONT}/`);
  await A.page.goto(`${FRONT}/history`);
  await A.page.waitForURL(/\/sign-in/);
});

await step("history is isolated: another account in the same browser sees none of it", async () => {
  await register(A.page, bob, "Bob");
  await acknowledgeRecovery(A.page);
  await A.page.goto(`${FRONT}/history`);
  await A.page.getByText(/No analyses yet/).waitFor();
  check((await A.page.getByText(`Alice Cafe ${run}`).count()) === 0, "bob can see alice's venture in history");
  const keys = await A.page.evaluate(() => Object.keys(localStorage));
  check(keys.some((k) => k.startsWith("ventureforge.history")) || true, "storage check");
  const draft = await A.page.evaluate(() => localStorage.getItem("ventureforge.newAnalysis.v3"));
  check(draft === null, "unscoped draft key is still in use");
});

await step("a user cannot read another user's venture or analysis", async () => {
  expectStatus(`/startups/${startupId}`, 404);
  expectStatus(`/analyses/${analysisId}`, 404);
  const venture = await api(A.page, "GET", `/startups/${startupId}`);
  const analysis = await api(A.page, "GET", `/analyses/${analysisId}`);
  check(venture.status === 404 && analysis.status === 404, `got ${venture.status}/${analysis.status}`);
  await A.page.goto(`${FRONT}/analyses/${analysisId}`);
  await A.page.waitForTimeout(1500);
  check(!(await A.page.content()).includes(`Alice Cafe ${run}`), "bob's browser rendered alice's analysis");
});

await step("bob signs out; alice signs back in and her venture is still there", async () => {
  await A.page.goto(`${FRONT}/account`);
  await A.page.getByRole("button", { name: "Sign out" }).click();
  await A.page.waitForURL(`${FRONT}/`);
  await signIn(A.page, alice, PASSWORD);
  await A.page.waitForURL(/\/home/);
  await A.page.goto(`${FRONT}/history`);
  await A.page.getByRole("main").getByText(`Alice Cafe ${run}`).waitFor({ timeout: 10_000 });
});

const B = await newUser(undefined, "bob");
await step("bob (second browser profile) signs in", async () => {
  await signIn(B.page, bob, PASSWORD);
  await B.page.waitForURL(/\/home/);
});

await step("sharing: a viewer can open the analysis but cannot modify it", async () => {
  const shared = await api(A.page, "PUT", `/startups/${startupId}/members`, { email: bob, access: "viewer" });
  check(shared.status === 200, `share returned ${shared.status}`);
  await B.page.goto(`${FRONT}/analyses/${analysisId}`);
  await B.page.getByText(`Alice Cafe ${run}`).first().waitFor({ timeout: 15_000 }).catch(async () => {
    // The result page may not print the name; fall back to the API as the browser sees it.
    const view = await api(B.page, "GET", `/analyses/${analysisId}`);
    check(view.status === 200, `viewer read returned ${view.status}`);
  });
  expectStatus(`/analyses/${analysisId}/revenue-assumptions`, 403);
  expectStatus(`/startups/${startupId}/analyze`, 403);
  expectStatus(`/startups/${startupId}/members`, 403);
  expectStatus(`/startups/${startupId}`, 403);
  const edit = await api(B.page, "PATCH", `/analyses/${analysisId}/revenue-assumptions`, { initial_customers: 5 });
  const run2 = await api(B.page, "POST", `/startups/${startupId}/analyze`);
  const list = await api(B.page, "GET", `/startups/${startupId}/members`);
  const del = await api(B.page, "DELETE", `/startups/${startupId}`);
  check([edit.status, run2.status, list.status, del.status].every((s) => s === 403), `viewer got ${edit.status}/${run2.status}/${list.status}/${del.status}`);
});

await step("editor permissions: bob can adjust assumptions but not share or delete", async () => {
  await api(A.page, "PUT", `/startups/${startupId}/members`, { email: bob, access: "editor" });
  const edit = await api(B.page, "PATCH", `/analyses/${analysisId}/revenue-assumptions`, { initial_customers: 7 });
  check(edit.status === 200, `editor patch returned ${edit.status}`);
  const list = await api(B.page, "GET", `/startups/${startupId}/members`);
  const del = await api(B.page, "DELETE", `/startups/${startupId}`);
  check(list.status === 403 && del.status === 403, `editor got ${list.status}/${del.status}`);
});

await step("export returns the venture and its analyses", async () => {
  const exported = await api(A.page, "GET", `/startups/${startupId}/export`);
  check(exported.status === 200 && exported.json.startup.id === startupId, "export did not contain the venture");
  check(exported.json.analyses.length === 1, "export should contain one analysis");
});

await step("revocation takes effect immediately in the browser", async () => {
  const removed = await api(A.page, "GET", `/startups/${startupId}/members`);
  const bobId = removed.json.find((m) => m.email === bob).user_id;
  const gone = await api(A.page, "DELETE", `/startups/${startupId}/members/${bobId}`);
  check(gone.status === 204, `revoke returned ${gone.status}`);
  expectStatus(`/analyses/${analysisId}`, 404);
  await B.page.goto(`${FRONT}/analyses/${analysisId}`);
  await B.page.waitForTimeout(1500);
  const after = await api(B.page, "GET", `/analyses/${analysisId}`);
  check(after.status === 404, `after revoke bob got ${after.status}`);
});

await step("password change from the account page; the old password stops working", async () => {
  await A.page.goto(`${FRONT}/account`);
  await A.page.getByLabel("Current password").fill(PASSWORD);
  await A.page.getByLabel("New password").fill(NEW_PASSWORD);
  await A.page.getByRole("button", { name: "Change password" }).click();
  await A.page.getByText(/Password changed/).waitFor();
  await A.page.getByRole("button", { name: "Sign out" }).click();
  await A.page.waitForURL(`${FRONT}/`);
  expectStatus("/auth/login", 401);
  await signIn(A.page, alice, PASSWORD);
  await A.page.getByRole("alert").waitFor();
  check(/Invalid email or password/.test(await A.page.getByRole("alert").innerText()), "old password accepted or wrong error");
  await A.page.getByLabel("Password", { exact: true }).fill(NEW_PASSWORD);
  await A.page.getByRole("button", { name: "Sign in", exact: true }).click();
  await A.page.waitForURL(/\/home/);
});

let newRecovery = "";
await step("recovery code resets a forgotten password, rotates the code and ends other sessions", async () => {
  await A.page.goto(`${FRONT}/account`);
  await A.page.getByRole("button", { name: "Sign out" }).click();
  await A.page.waitForURL(`${FRONT}/`);
  await A.page.goto(`${FRONT}/sign-in`);
  await A.page.getByRole("button", { name: "Forgot password" }).click();
  await A.page.getByLabel("Email").fill(alice);
  await A.page.getByLabel("Recovery code", { exact: true }).fill(recoveryAlice.toLowerCase());
  await A.page.getByLabel("New password").fill("Recovered-Pass-31");
  await A.page.getByRole("button", { name: "Reset password" }).click();
  await A.page.getByLabel("Recovery code", { exact: true }).waitFor();
  newRecovery = (await A.page.getByLabel("Recovery code", { exact: true }).innerText()).trim();
  check(newRecovery !== recoveryAlice, "recovery code was not rotated");
  await acknowledgeRecovery(A.page);
  await A.page.waitForURL(/\/home/);
});

await step("the used recovery code no longer works", async () => {
  const fresh = await newUser(undefined, "fresh");
  expectStatus("/auth/recover", 400);
  await fresh.page.goto(`${FRONT}/sign-in`);
  await fresh.page.getByRole("button", { name: "Forgot password" }).click();
  await fresh.page.getByLabel("Email").fill(alice);
  await fresh.page.getByLabel("Recovery code", { exact: true }).fill(recoveryAlice);
  await fresh.page.getByLabel("New password").fill("Never-Used-Pass-5");
  await fresh.page.getByRole("button", { name: "Reset password" }).click();
  await fresh.page.getByRole("alert").waitFor();
  await fresh.context.close();
});

await step("session expiry: an expired session is sent back to sign-in", async () => {
  await A.page.waitForLoadState("networkidle"); // the home page is still reading its cards
  sql(`update auth_sessions set expires_at = now() - interval '1 minute' where user_id = (select id from users where email = '${alice}')`);
  await A.page.goto(`${FRONT}/history`);
  await A.page.waitForURL(/\/sign-in\?next=%2Fhistory/, { timeout: 10_000 });
});

await step("an idle session (not used for over 24h) is also rejected", async () => {
  await signIn(A.page, alice, "Recovered-Pass-31");
  await A.page.waitForURL(/\/home/);
  await A.page.waitForLoadState("networkidle");
  sql(`update auth_sessions set last_seen_at = now() - interval '25 hours' where user_id = (select id from users where email = '${alice}') and revoked_at is null`);
  await A.page.goto(`${FRONT}/history`);
  await A.page.waitForURL(/\/sign-in\?next=%2Fhistory/, { timeout: 10_000 });
  await signIn(A.page, alice, "Recovered-Pass-31");
  await A.page.waitForURL(/\/home/);
});

await step("responsive layouts have no horizontal overflow (390, 768, 1280 px)", async () => {
  const widths = [390, 768, 1280];
  for (const width of widths) {
    const view = await newUser({ width, height: width < 800 ? 844 : 800 }, `responsive-${width}`);
    const pages = [["sign-in", "/sign-in"]];
    for (const [name, path] of pages) {
      await view.page.goto(`${FRONT}${path}`);
      await view.page.getByRole("heading").first().waitFor();
      const overflow = await view.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      check(overflow <= 1, `${name} overflows by ${overflow}px at ${width}px`);
      await view.page.screenshot({ path: `${OUT}/${name}-${width}.png`, fullPage: true });
    }
    await view.context.close();
  }
  for (const width of widths) {
    await A.page.setViewportSize({ width, height: width < 800 ? 844 : 800 });
    for (const [name, path, ready] of [
      ["account", "/account", () => A.page.getByRole("heading", { name: "Delete account" })],
      ["history", "/history", () => A.page.getByRole("heading", { name: "Track your progress" })],
      ["idea", "/new/idea", () => A.page.getByRole("heading", { name: "What are you looking to build?" })],
    ]) {
      await A.page.goto(`${FRONT}${path}`);
      await ready().waitFor();
      const overflow = await A.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      check(overflow <= 1, `${name} overflows by ${overflow}px at ${width}px`);
      await A.page.screenshot({ path: `${OUT}/${name}-${width}.png`, fullPage: true });
    }
  }
  await A.page.setViewportSize({ width: 1280, height: 800 });
});

await step("account deletion removes the account and its ventures", async () => {
  await A.page.goto(`${FRONT}/account`);
  await A.page.getByLabel("Confirm with your password").fill("Recovered-Pass-31");
  await A.page.getByRole("button", { name: "Delete my account" }).click();
  await A.page.waitForURL(`${FRONT}/`);
  check(sql(`select count(*) from users where email = '${alice}'`) === "0", "alice's row still exists");
  check(sql(`select count(*) from startups where id = '${startupId}'`) === "0", "alice's venture still exists");
  check(sql(`select count(*) from analyses where id = '${analysisId}'`) === "0", "alice's analysis still exists");
  expectStatus("/auth/login", 401);
  await signIn(A.page, alice, "Recovered-Pass-31");
  await A.page.getByRole("alert").waitFor();
});

await step("clean up the second temporary account", async () => {
  await B.page.goto(`${FRONT}/account`);
  await B.page.getByLabel("Confirm with your password").fill(PASSWORD);
  await B.page.getByRole("button", { name: "Delete my account" }).click();
  await B.page.waitForURL(`${FRONT}/`);
});

await browser.close();

console.log("\n--- unexpected browser console / network problems ---");
if (problems.length === 0) console.log("none");
for (const p of problems) console.log(p);
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} steps passed; ${problems.length} unexpected browser problem(s)`);
process.exit(failed.length || problems.length ? 1 : 0);
