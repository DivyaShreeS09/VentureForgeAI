// Real-browser check of the Tamil, Hindi and Telugu interface at phone width.
//
//   node e2e/language-flow.mjs <frontend-url> <api-base-url> <output-dir>
//
// Needs a running backend with an isolated, migrated database, the frontend dev server and
// Chrome. Reports sideways scrolling and short English lines left on each screen; the
// screenshots are for reading. It does not judge the quality of the translations.
import { mkdirSync } from "node:fs";
import { chromium } from "playwright-core";

const [FRONT, API, OUT] = process.argv.slice(2);
if (!OUT) throw new Error("usage: language-flow.mjs <frontend> <api> <outdir>");
mkdirSync(OUT, { recursive: true });

const PASSWORD = "Correct-Horse-9";
const email = `lang-${Date.now().toString(36)}@example.com`;
const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
const page = await context.newPage();
const problems = [];
page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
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

const inspect = async (name) => {
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(700);
  const found = await page.evaluate(() => ({
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    english: [...new Set(document.body.innerText.split("\n").map((s) => s.trim()))].filter(
      (s) => /^[A-Z][a-z]+( [a-z&]+){1,6}[.?:…]?$/.test(s),
    ),
  }));
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true });
  console.log(`${name}: sideways ${found.overflow}px; English lines: ${JSON.stringify(found.english)}`);
  if (found.overflow > 1) problems.push(`${name} scrolls sideways by ${found.overflow}px`);
};

let failed = false;
try {
  await page.goto(`${FRONT}/sign-in`);
  const made = await api("POST", "/auth/register", { email, password: PASSWORD, display_name: "Lang Tester", role: "founder", age_group: "adult" });
  if (made.status !== 201) throw new Error(`register ${made.status}`);
  const venture = await api("POST", "/startups", { name: "Lang cafe", description: "A cafe near a college in Chennai for students." });
  const base = `${FRONT}/ventures/${venture.json.id}`;
  for (const language of ["ta", "hi", "te"]) {
    await page.evaluate((l) => localStorage.setItem("ventureforge-language", l), language);
    await page.goto(`${FRONT}/ventures`);
    await inspect(`${language}-ventures`);
    await page.goto(`${base}/assistant`);
    await inspect(`${language}-assistant`);
    await page.goto(`${base}/plan`);
    await page.getByRole("tab").first().waitFor();
    const tabs = await page.getByRole("tab").count();
    for (let i = 0; i < tabs; i += 1) {
      await page.getByRole("tab").nth(i).click();
      await inspect(`${language}-workspace-${i}`);
      if (!page.url().includes("/plan")) await page.goto(`${base}/plan`); // the Network tab leaves the venture page
    }
    await page.goto(`${FRONT}/network`);
    await inspect(`${language}-network`);
  }
} catch (error) {
  failed = true;
  console.log(`FAIL  ${String(error).split("\n")[0]}`);
} finally {
  const gone = await api("POST", "/auth/delete-account", { password: PASSWORD }).catch(() => ({ status: 0 }));
  console.log(`temporary account removed: ${gone.status === 204}`);
  await browser.close();
}
console.log(problems.length ? `PROBLEMS:\n${problems.join("\n")}` : "no layout problems or page errors");
process.exit(failed || problems.length ? 1 : 0);
