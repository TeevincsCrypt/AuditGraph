/* eslint-disable @typescript-eslint/no-require-imports -- plain Node CommonJS script, run outside Next */
// Browser end-to-end smoke test against a running stack (API + web + HydraDB with the demo loaded).
// The API must run with AUDITGRAPH_API_KEY set (as deployed), so the demo workspace is read-only for visitors.
//   WEB_URL=http://localhost:3000 API_URL=http://localhost:8000 node e2e/smoke.cjs
//   Behind a proxy, also set NODE_USE_ENV_PROXY=1 so Node's fetch uses HTTPS_PROXY.
//   E2E_LLM=1 also asks the AI Investigator one question (uses Groq tokens).
// Needs the `playwright` package (a local install, or a global one on NODE_PATH) and a Chromium it can find.
const { chromium } = require("playwright");

(async () => {
const WEB = process.env.WEB_URL || "http://localhost:3000";
const API = process.env.API_URL || "http://localhost:8000";
const results = [];
const check = (name, ok, detail = "") => { results.push({ name, ok, detail }); console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? "  — " + detail : ""}`); };

// Behind an HTTPS proxy (CI, sandboxes) route the browser through it too, unless the stack under test is local.
const isLocal = (u) => /^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(u);
const proxyUrl = isLocal(WEB) && isLocal(API) ? null : process.env.HTTPS_PROXY || process.env.https_proxy;
let proxy;
if (proxyUrl) {
  const u = new URL(proxyUrl);
  proxy = { server: `${u.protocol}//${u.host}`, username: decodeURIComponent(u.username) || undefined, password: decodeURIComponent(u.password) || undefined };
}
const browser = await chromium.launch(proxy ? { proxy } : {});
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const consoleErrors = [];
const serverErrors = [];
page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));
page.on("pageerror", (e) => consoleErrors.push(`uncaught: ${e.message}`));
page.on("response", (r) => r.url().startsWith(API) && r.status() >= 500 && serverErrors.push(`${r.status()} ${r.url()}`));

async function visit(path, heading) {
  consoleErrors.length = 0; serverErrors.length = 0;
  await page.goto(WEB + path, { waitUntil: "networkidle" });
  const h = await page.getByRole("heading", { name: heading, exact: true }).first().isVisible().catch(() => false);
  check(`${path} renders "${heading}"`, h);
  check(`${path} has no page errors, console errors or API 5xx`, consoleErrors.length === 0 && serverErrors.length === 0,
    [...consoleErrors, ...serverErrors].slice(0, 3).join(" | "));
}

// API health first: everything below depends on it.
const health = await (await fetch(API + "/api/health")).json();
check("API health: HydraDB connected", health?.hydradb?.connected === true, `entities=${health?.hydradb?.entities_in_namespace}`);
check("Demo namespace has entities", (health?.hydradb?.entities_in_namespace || 0) > 0);

await visit("/", /Connect the facts/);
await page.waitForFunction(() => /Retrieval quality, all \d+ questions|Results are unavailable/.test(document.body.innerText), null, { timeout: 15000 }).catch(() => {});
const landing = await page.textContent("body");
check("Landing page loads live benchmark numbers", /Retrieval quality, all \d+ questions/.test(landing || ""));
check("Landing CTA links into the app", (await page.locator('a[href="/overview"]').count()) > 0);
await visit("/overview", "Overview");
await page.waitForSelector("text=Risk leads to review", { timeout: 15000 }).catch(() => {});
check("Overview hero card shows live risk count", await page.locator("text=Risk leads to review").isVisible().catch(() => false));
await visit("/data-sources", "Data Sources");
await visit("/corporate", "Corporate Intelligence");
await visit("/graph", "Graph Explorer");
await page.waitForSelector(".react-flow__node", { timeout: 15000 }).catch(() => {});
const nodes = await page.locator(".react-flow__node").count();
check("Graph Explorer draws HydraDB nodes", nodes > 0, `${nodes} nodes`);
await visit("/timeline", "Timeline");
await visit("/investigations", "Investigations");
await visit("/reports", "Reports");
await visit("/benchmarks", "Benchmarks");
const benchText = await page.textContent("main");
check("Benchmarks page shows retrieval results", /Retrieval-only evaluation/.test(benchText || ""));
await visit("/settings", "Settings");

const pdf = await fetch(API + "/api/report.pdf").catch(() => null);
const pdfOk = pdf && pdf.ok && (await pdf.arrayBuffer()).byteLength > 1000;
check("Overview PDF report downloads", !!pdfOk);

if (process.env.E2E_LLM === "1") {
  await visit("/investigator", "AI Investigator");
  await page.getByPlaceholder(/Which companies share directors/).fill("Which companies share directors with Meridian Holdings?");
  await page.getByRole("button", { name: "Investigate" }).click();
  const got = await page.getByText("Passages and records given to the LLM", { exact: false }).first()
    .waitFor({ timeout: 180000 }).then(() => true).catch(() => false);
  check("Investigator returns an answer with evidence", got);
  // Citations render as links to the cited fact / path / passage (#cite-F3 etc.); each must point at a real item.
  const cites = await page.locator('a[href^="#cite-"]').evaluateAll((as) => as.map((a) => a.getAttribute("href").slice(1)));
  const dangling = [];
  for (const id of new Set(cites)) if (!(await page.locator(`[id="${id}"]`).count())) dangling.push(id);
  check("Answer contains citations", cites.length > 0, `${cites.length} citation links`);
  check("Every citation resolves to evidence on the page", dangling.length === 0, dangling.join(", "));
}

// Private workspace: the demo is read-only for visitors; a workspace made from the UI can write, stays isolated,
// and is deleted at the end. Uses a tiny CSV register (mapped without the LLM), so it costs no Groq tokens.
{
  await page.goto(WEB + "/investigations", { waitUntil: "networkidle" });
  await page.evaluate(() => { localStorage.removeItem("auditgraph.workspace"); localStorage.removeItem("auditgraph.active"); localStorage.removeItem("auditgraph.apiKey"); });
  await page.reload({ waitUntil: "networkidle" });
  check("Demo shows the read-only notice instead of a write form", await page.getByText("The demo workspace is shared and read-only").isVisible().catch(() => false));
  const demoWrite = await fetch(API + "/api/investigations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: "e2e probe" }) });
  check("API refuses visitor writes to the demo", demoWrite.status === 403, `HTTP ${demoWrite.status}`);
  // Creating a workspace switches to it and reloads the page: wait for that navigation before reading storage.
  await Promise.all([page.waitForEvent("load", { timeout: 30000 }), page.getByRole("button", { name: "Create my workspace" }).first().click()]);
  await page.waitForLoadState("networkidle");
  const creds = JSON.parse(await page.evaluate(() => localStorage.getItem("auditgraph.workspace")) || "null");
  check("UI creates a private workspace", !!creds?.id);
  const H = creds ? { "X-Workspace": creds.id, "X-Workspace-Token": creds.token } : {};
  const caseName = `e2e case ${Date.now()}`;
  await page.getByPlaceholder(/Name, e.g./).fill(caseName);
  await page.getByRole("button", { name: "Create", exact: true }).click();
  const created = await page.waitForURL(/id=inv_/, { timeout: 15000 }).then(() => true).catch(() => false);
  check("Investigation can be created in the private workspace", created);
  await visit("/data-sources", "Data Sources");
  await page.setInputFiles("input[type=file]", { name: "e2e_officers.csv", mimeType: "text/csv",
    buffer: Buffer.from("person,company,role,appointed\nE2E Test Person,E2E Test Holdings Ltd,Director,2024-01-01\n") });
  await page.getByRole("button", { name: "Ingest into HydraDB" }).click();
  let job = null;
  for (let i = 0; i < 30 && !(job && ["completed", "failed"].includes(job.status)); i++) {
    await page.waitForTimeout(2000);
    job = (await (await fetch(API + "/api/jobs", { headers: H })).json())[0];
  }
  check("Upload is processed into the workspace graph", job?.status === "completed", job?.error || job?.status);
  const mine = await (await fetch(API + "/api/stats", { headers: H })).json();
  check("Workspace graph holds only its own data", mine.entities === 2 && mine.demo_data === false, `${mine.entities} entities`);
  const demoInv = await (await fetch(API + "/api/investigations")).json();
  check("Private investigation is not visible in the demo", !demoInv.some((i) => i.name === caseName));
  const del = await fetch(API + "/api/workspace", { method: "DELETE", headers: H });
  const gone = await fetch(API + "/api/stats", { headers: H });
  check("Workspace deletes cleanly", del.ok && gone.status === 401);
  await page.evaluate(() => { localStorage.removeItem("auditgraph.workspace"); localStorage.setItem("auditgraph.active", "demo"); });
}

await browser.close();
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
