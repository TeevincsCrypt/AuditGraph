/* eslint-disable @typescript-eslint/no-require-imports -- plain Node CommonJS script */
// Records the AuditGraph walkthrough with Playwright, timed to the narration clips in demo/out/segments.json:
// landing page -> a new private workspace -> uploading the eight fictional files -> exploring, asking, a case report.
//   WEB_URL=... API_URL=... node demo/record.cjs      (both default to the public deployment)
// Writes demo/out/raw.webm, demo/out/timings.json (segment starts and the processing wait to cut, in video seconds)
// and demo/out/workspace.json (the workspace created on camera, for `build.py verify`; never commit it).
// Needs `playwright` (local install or on NODE_PATH). Behind an HTTPS proxy the browser is routed through it.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const OUT = path.join(__dirname, "out");
const WEB = (process.env.WEB_URL || "https://auditgraph.vercel.app").replace(/\/$/, "");
const API = (process.env.API_URL || "https://auditgraph-api-production.up.railway.app").replace(/\/$/, "");
const DEMO = path.join(__dirname, "..", "datasets", "demo");
// Upload order = the order the demo loader uses (oldest effective date first), so later filings supersede earlier ones.
const FILES = ["company_registry.csv", "meridian_holdings_annual_report_2024.txt", "ownership_records.json", "officers_registry.csv",
  "transactions.csv", "bastion_capital_partners_disclosure_2025.txt", "meridian_holdings_annual_report_2025.txt",
  "northstar_ventures_annual_filing_2025.txt"];
const W = 1600, H = 900;
const segs = JSON.parse(fs.readFileSync(path.join(OUT, "segments.json"), "utf8"));
const byId = Object.fromEntries(segs.map((s) => [s.id, s]));

// A visible cursor, because headless recordings don't draw one.
const CURSOR = `
  window.addEventListener('DOMContentLoaded', () => {
    const c = document.createElement('div');
    c.id = '__cursor';
    c.style.cssText = 'position:fixed;left:0;top:0;width:22px;height:22px;z-index:2147483647;pointer-events:none;transform:translate(-3px,-2px);transition:transform .08s';
    c.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24"><path d="M4 2 L4 19 L8.5 14.8 L11.4 21.5 L14.2 20.3 L11.3 13.7 L17.5 13.7 Z" fill="#111" stroke="#fff" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    document.body.appendChild(c);
    document.addEventListener('mousemove', (e) => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
    document.addEventListener('mousedown', () => { c.style.transform = 'translate(-3px,-2px) scale(.82)'; }, true);
    document.addEventListener('mouseup', () => { c.style.transform = 'translate(-3px,-2px)'; }, true);
  });`;

(async () => {
  const proxyUrl = process.env.HTTPS_PROXY || process.env.https_proxy;
  let proxy;
  if (proxyUrl && !/localhost|127\.0\.0\.1/.test(WEB)) {
    const u = new URL(proxyUrl);
    proxy = { server: `${u.protocol}//${u.host}`, username: decodeURIComponent(u.username) || undefined, password: decodeURIComponent(u.password) || undefined };
  }
  const browser = await chromium.launch(proxy ? { proxy } : {});
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: OUT, size: { width: W, height: H } }, acceptDownloads: true });
  await ctx.addInitScript(CURSOR);
  const page = await ctx.newPage();
  const t0 = Date.now();
  const now = () => (Date.now() - t0) / 1000;
  const wait = (ms) => page.waitForTimeout(ms);
  let mx = W / 2, my = H / 2;

  async function moveTo(x, y, ms = 700) {
    const steps = Math.max(8, Math.round(ms / 16));
    await page.mouse.move(x, y, { steps });
    mx = x; my = y;
  }
  async function point(loc, ms = 700) {
    await loc.scrollIntoViewIfNeeded({ timeout: 3000 }).catch(() => {});
    const b = await loc.boundingBox({ timeout: 3000 }).catch(() => null);
    if (b) await moveTo(b.x + Math.min(b.width / 2, 60), b.y + b.height / 2, ms);
    return b;
  }
  async function click(loc, ms = 700) {
    await point(loc, ms);
    await wait(150);
    await page.mouse.down(); await wait(80); await page.mouse.up();
  }
  async function scrollBy(dy, ms = 1200) {
    const steps = Math.max(10, Math.round(ms / 30));
    for (let i = 0; i < steps; i++) { await page.mouse.wheel(0, dy / steps); await wait(ms / steps); }
  }
  async function scrollTo(loc, ms = 1400) {
    const b = await loc.boundingBox({ timeout: 3000 }).catch(() => null);
    if (b) await scrollBy(b.y - 90, ms);
  }
  async function typeInto(loc, text, delay = 45) {
    await click(loc);
    await page.keyboard.type(text, { delay });
  }
  async function pick(placeholder, query, name) {
    const input = page.getByPlaceholder(placeholder).first();
    await typeInto(input, query, 60);
    const opt = page.locator("ul li button", { hasText: name }).first();
    await opt.waitFor({ timeout: 8000 });
    await point(opt, 500);
    await wait(200);
    await opt.dispatchEvent("mousedown");
  }

  // Open a sidebar page, expanding its group only when the link is hidden.
  async function nav(group, href, heading) {
    const link = page.locator(`aside nav a[href="${href}"]`).first();
    if (!(await link.isVisible())) {
      await click(page.locator("aside").getByRole("button", { name: new RegExp(group) }), 600);
      await wait(250);
    }
    await click(link, 600);
    await page.waitForSelector(`h1:has-text('${heading}')`, { timeout: 20000 });
    await page.waitForLoadState("networkidle").catch(() => {});
  }

  // Upload one file through the drop zone's file chooser, then send it to the pipeline.
  async function upload(name, ms = 600) {
    const zone = page.locator("label").filter({ has: page.locator('input[type="file"]') }).first();
    const [chooser] = await Promise.all([page.waitForEvent("filechooser", { timeout: 10000 }), click(zone, ms)]);
    await chooser.setFiles(path.join(DEMO, name));
    await wait(400);
    await click(page.getByRole("button", { name: "Ingest into HydraDB" }), ms);
    await page.locator("li", { hasText: name }).first().waitFor({ timeout: 15000 });
  }
  let creds = null;
  const apiGet = async (p) => (await fetch(API + p, { headers: { "X-Workspace": creds.id, "X-Workspace-Token": creds.token } })).json();

  const starts = {};
  const cuts = [];
  // Run one narrated segment: start the clip, do the actions, then hold until the clip (plus a short gap) has finished.
  async function seg(id, actions, gap = 0.7) {
    const s = byId[id];
    starts[id] = now();
    console.log(`[rec] ${id} @ ${starts[id].toFixed(1)}s (${s.duration}s)`);
    await actions();
    const left = starts[id] + s.duration + gap - now();
    if (left > 0) await wait(left * 1000);
  }

  // Landing page
  await page.goto(WEB + "/", { waitUntil: "networkidle" });
  await page.evaluate(() => { localStorage.removeItem("auditgraph.workspace"); localStorage.removeItem("auditgraph.active"); localStorage.removeItem("auditgraph.apiKey"); });
  await page.reload({ waitUntil: "networkidle" });
  await page.waitForSelector("text=Retrieval quality", { timeout: 20000 }).catch(() => {});
  await wait(600);
  await seg("hero", async () => {
    await moveTo(420, 300, 1200);
    await wait(2500);
    await point(page.getByText("Uncover the risks.").first(), 900);
    await wait(2000);
    await point(page.getByText("fictional demo data").first(), 1200);
  });
  await seg("how", async () => {
    await scrollTo(page.locator("#how"), 1600);
    await wait(500);
    for (const t of ["Ingest filings", "SelfGraph extracts the graph", "HydraDB stores and traverses it", "Answers show their path"]) {
      await point(page.getByText(t, { exact: true }).first(), 700);
      await wait(1500);
    }
  });
  await seg("proof", async () => {
    await scrollTo(page.locator("#proof"), 1600);
    await wait(800);
    await point(page.getByText("Gold evidence pages found").first(), 900);
    await wait(2500);
    await point(page.locator(".recharts-bar-rectangle").nth(5), 900);
  });
  await seg("cta", async () => {
    await scrollTo(page.getByText("Try the demo, then bring your own documents"), 1200);
    await wait(300);
    await click(page.locator("main a[href='/overview']").last(), 700);
  }, 0.3);

  // The shared demo, then a private workspace of my own
  await page.waitForSelector("text=Risk leads to review", { timeout: 20000 });
  await page.waitForLoadState("networkidle");
  await seg("demo", async () => {
    await wait(500);
    await point(page.getByText("Demo workspace.", { exact: false }).first(), 900);
    await wait(2600);
    await point(page.locator("aside").getByText("Fictional data · read-only"), 900);
    await wait(1800);
    await Promise.all([page.waitForEvent("load", { timeout: 30000 }), click(page.locator("aside").getByRole("button", { name: "My workspace" }), 700)]);
  }, 0.2);
  await page.waitForSelector("text=Your private workspace is empty", { timeout: 20000 });
  creds = JSON.parse(await page.evaluate(() => localStorage.getItem("auditgraph.workspace")));
  fs.writeFileSync(path.join(OUT, "workspace.json"), JSON.stringify(creds));
  await seg("mine", async () => {
    await moveTo(130, 135, 500);
    await point(page.locator("aside").getByText("· private"), 700);
    await wait(2500);
    await point(page.getByText("do not upload confidential or personal data"), 900);
    await wait(2200);
    for (const t of ["Upload evidence", "Ask the AI Investigator", "Open an investigation"]) {
      await point(page.getByText(t, { exact: true }).first(), 700);
      await wait(900);
    }
  });

  // Step one: upload evidence
  await seg("upload_intro", async () => {
    await click(page.getByRole("link", { name: /Go to Data Sources/ }), 700);
    await page.waitForSelector("h1:has-text('Data Sources')", { timeout: 20000 });
    await page.waitForLoadState("networkidle");
    await wait(800);
    await point(page.getByText(/PDF, TXT, MD, CSV or JSON/).first(), 900);
    await wait(2500);
    await point(page.getByText("Drop a file or click to choose"), 900);
  });
  await seg("upload_csv", async () => {
    await upload(FILES[0], 800);
    await wait(1500);
    await point(page.locator("li", { hasText: FILES[0] }).first(), 800);
  });
  await seg("upload_report", async () => {
    await upload(FILES[1], 700);
    await wait(1200);
    await point(page.locator("li", { hasText: FILES[1] }).first(), 800);
  });
  await seg("upload_rest", async () => {
    for (const f of FILES.slice(2)) await upload(f, 450);
  }, 0.4);
  await seg("processing", async () => {
    const running = page.locator("li").filter({ has: page.locator(".animate-spin") }).first();
    await point(running.locator("span", { hasText: "Processing" }).first(), 900).catch(() => {});
    await wait(2500);
    await point(page.getByText("Structured mapping").first(), 900).catch(() => {});
  });

  // Wait off-camera for the pipeline to finish; this span is cut from the final video and the cut is labelled on screen.
  const cutStart = now();
  let jobs = [];
  for (let i = 0; i < 300; i++) {
    jobs = await apiGet("/api/jobs");
    if (jobs.length === FILES.length && jobs.every((j) => j.status === "completed" || j.status === "failed")) break;
    await wait(2000);
  }
  const failed = jobs.filter((j) => j.status !== "completed");
  if (failed.length) throw new Error(`ingestion did not complete: ${failed.map((j) => `${j.filename}: ${j.status} ${j.error || ""}`).join("; ")}`);
  const waited = Math.round(now() - cutStart);
  await page.reload({ waitUntil: "networkidle" });
  await scrollTo(page.getByText("Processing history"), 10);
  await moveTo(W / 2, H / 2, 10);
  cuts.push([cutStart, now()]);
  console.log(`[rec] processing took ${waited}s (cut)`);
  await page.evaluate((txt) => {
    const d = document.createElement("div");
    d.textContent = txt;
    d.style.cssText = "position:fixed;top:18px;left:50%;transform:translateX(-50%);z-index:2147483646;background:#0b0c0e;color:#fff;padding:10px 18px;border-radius:999px;font:600 14px system-ui;box-shadow:0 6px 20px rgba(0,0,0,.25)";
    document.body.appendChild(d);
    setTimeout(() => d.remove(), 5000);
  }, `⏩  Skipped ahead: processing took ${Math.floor(waited / 60)} min ${waited % 60} s`);

  await seg("done", async () => {
    await wait(1200);
    await point(page.getByText("LLM extraction").first(), 900);
    await wait(1800);
    await scrollBy(500, 1800);
  });

  // The workspace's own graph
  await seg("overview", async () => {
    await nav("Workspace", "/overview", "Overview");
    await page.waitForSelector("text=Risk leads to review", { timeout: 20000 });
    await wait(600);
    await point(page.getByText("Risk leads to review"), 900);
    await wait(2200);
    await point(page.getByText("High", { exact: true }).first(), 700);
    await wait(1200);
    await scrollTo(page.getByText("Risk categories"), 1400);
    await point(page.getByText("Shared Director").first(), 700).catch(() => {});
    await wait(900);
    await point(page.getByText("Circular Transactions").first(), 700).catch(() => {});
  });

  // Graph Explorer
  await seg("graph", async () => {
    await nav("Intelligence", "/graph", "Graph Explorer");
    await page.waitForSelector(".react-flow__node", { timeout: 20000 });
    await wait(800);
    await pick("Whole graph — search to focus", "Meridian Hol", "Meridian Holdings PLC");
    await wait(1800);
    const node = page.locator(".react-flow__node", { hasText: "Greyline Nominees" }).first();
    if (await node.count()) await click(node, 800);
  });
  await seg("path", async () => {
    await pick("From entity…", "Viktor", "Viktor Hale");
    await wait(300);
    await pick("To entity…", "Meridian Hol", "Meridian Holdings PLC");
    await wait(300);
    await click(page.getByRole("button", { name: /Find connection/ }), 600);
    await page.waitForSelector("text=hop path found", { timeout: 20000 }).catch(() => {});
    await wait(1000);
    await point(page.getByText(/hop path found/).first(), 700);
    await wait(2500);
    await point(page.getByText("Meridian Holdings PLC").last(), 900);
  });

  // Timeline: compare two dates
  await seg("timeline", async () => {
    await nav("Intelligence", "/timeline", "Timeline");
    const a = page.locator("input[type=date]").nth(0), b = page.locator("input[type=date]").nth(1);
    await scrollTo(a, 900);
    await click(a, 500); await a.fill("2024-12-30");
    await click(b, 500); await b.fill("2025-12-31");
    await click(page.getByRole("button", { name: "Compare" }), 500);
    await page.getByText(/^Changed \(/).first().waitFor({ timeout: 15000 }).catch(() => {});
    await wait(600);
    await point(page.getByText(/^Changed \(/).first(), 800);
    await wait(900);
    await point(page.locator("li", { hasText: "Greyline Nominees Ltd" }).filter({ hasText: "→" }).first(), 900);
  });

  // Step two: the AI Investigator
  await seg("ask", async () => {
    await nav("Workspace", "/investigator", "AI Investigator");
    const box = page.locator("textarea").first();
    await typeInto(box, "How is Viktor Hale connected to Meridian Holdings?", 38);
    await wait(300);
    await click(page.getByRole("button", { name: /Investigate/ }), 600);
    await page.waitForSelector("a[href^='#cite-']", { timeout: 90000 });
    await wait(800);
  }, 0.4);
  await seg("answer", async () => {
    await point(page.locator("a[href^='#cite-']").first(), 800);
    await wait(1800);
    await click(page.locator("a[href^='#cite-']").first(), 500);
    await wait(1500);
    await scrollBy(300, 1200);
  });

  // Step three: a case file and its PDF report
  await seg("case", async () => {
    await nav("Workspace", "/investigations", "Investigations");
    await typeInto(page.getByPlaceholder(/Name, e.g./), "Meridian related-party review", 35);
    await click(page.getByRole("button", { name: "Create", exact: true }), 500);
    await page.waitForURL(/id=inv_/, { timeout: 15000 });
    await page.waitForLoadState("networkidle");
    await pick("Add an entity…", "Meridian Hol", "Meridian Holdings PLC");
    await wait(600);
    await pick("Add an entity…", "Viktor", "Viktor Hale");
    await wait(600);
    const dl = page.waitForEvent("download", { timeout: 30000 }).catch(() => null);
    await click(page.getByRole("button", { name: /PDF report/ }).first(), 700);
    await dl;
  });

  // Benchmarks
  await seg("bench", async () => {
    await nav("Evidence", "/benchmarks", "Benchmarks");
    await wait(2500);
    await scrollBy(450, 2000);
    await point(page.getByRole("heading", { name: "Answer accuracy" }).first(), 900);
    await wait(3000);
    await scrollBy(700, 2500);
  });

  // Close on the landing page
  await seg("end", async () => {
    await page.goto(WEB + "/", { waitUntil: "networkidle" });
    await moveTo(W - 120, H - 120, 800);
  }, 2.0);

  const end = now();
  const video = page.video();
  await ctx.close();
  await browser.close();
  fs.renameSync(await video.path(), path.join(OUT, "raw.webm"));
  fs.writeFileSync(path.join(OUT, "timings.json"), JSON.stringify({ starts, cuts, end }, null, 2));
  console.log(`[rec] done: ${end.toFixed(1)}s`);
})().catch((e) => { console.error(e); process.exit(1); });
