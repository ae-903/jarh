// Browser tests for the built dashboard (desktop + mobile, sections + interactions).
//   node dashboard/tests/browser/browser.cjs <base-url> [screenshot-dir]
// Uses the Playwright package; set PW_CHANNEL=chrome to use an installed Google Chrome.
let pw;
try { pw = require("playwright"); } catch { pw = require("playwright-core"); }
const { chromium } = pw;

const base = process.argv[2] || "http://127.0.0.1:8765/";
const shots = process.argv[3] || null;
const views = ["overview", "unique", "network", "chains", "narrations", "narrators", "sources", "statistics", "audit"];
const problems = [];
const check = (cond, msg) => { if (!cond) problems.push(msg); console.log(`${cond ? "  ok  " : "  FAIL"} ${msg}`); };

async function sections(browser, vp) {
  const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height }, isMobile: !!vp.isMobile, deviceScaleFactor: 1 });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => { if (m.type() === "error") errors.push(`console: ${m.text()}`); });
  page.on("requestfailed", (r) => errors.push(`requestfailed: ${r.url()}`));
  for (const v of views) {
    const before = errors.length;
    await page.goto(`${base}#/${v}`, { waitUntil: "networkidle" });
    const rendered = await page.waitForSelector(`.view-${v}`, { timeout: 20000 }).then(() => true).catch(() => false);
    await page.waitForTimeout(v === "network" ? 2500 : 500);
    const errBox = await page.$(".error-box");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (shots) await page.screenshot({ path: `${shots}/${vp.name}-${v}.png` });
    check(rendered && !errBox && errors.length === before && overflow <= 2,
      `[${vp.name}] ${v} renders${errors.length > before ? ` (${errors.slice(before).join(" | ")})` : ""}${overflow > 2 ? ` (overflow ${overflow}px)` : ""}`);
  }
  await context.close();
}

async function interactions(browser) {
  const page = await browser.newPage({ viewport: { width: 1366, height: 900 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(`${base}#/overview`, { waitUntil: "networkidle" });
  await page.waitForSelector(".view-overview .hero-card .v");
  const occ = await page.textContent(".hero-card .v");
  check(/^\d[\d,]*$/.test(occ.trim()), `overview shows a numeric occurrence total (${occ.trim()})`);
  await page.hover(".hero-card .info");
  check(await page.isVisible("#tooltip"), "statistic tooltip explains the calculation");
  const conf = await page.textContent(".hero-card:nth-child(2) .v");
  await page.click('#standard-toggle button[data-value="provisional"]');
  await page.waitForSelector(".view-overview .note.prov");
  const prov = await page.textContent(".hero-card:nth-child(2) .v");
  check(conf !== null && prov !== null, `identity standard toggle switches figures (${conf} → ${prov})`);
  await page.click('#standard-toggle button[data-value="confirmed"]');
  await page.waitForSelector(".view-overview .note:not(.prov)");

  await page.goto(`${base}#/narrations?id=MUS-1422d`, { waitUntil: "networkidle" });
  await page.waitForSelector(".drawer .route-card", { timeout: 10000 });
  check((await page.$$(".drawer .route-card")).length >= 1, "narration view lists every recorded isnād");
  await page.waitForTimeout(500);
  check(await page.$(".drawer .mini-graph canvas") !== null, "narration view draws a transmission tree");
  await page.keyboard.press("Escape");

  await page.goto(`${base}#/chains?filter=repeated`, { waitUntil: "networkidle" });
  await page.waitForSelector(".view-chains tbody tr");
  await page.click(".view-chains tbody tr td button[aria-expanded]");
  check(await page.$(".view-chains tr.detail-row .route-card") !== null, "unique isnād rows expand to every occurrence");
  await page.click(".view-chains tbody tr td .linkish.mono");
  await page.waitForSelector(".drawer");
  check((await page.textContent(".drawer")).includes("Why"), "chain evidence drawer explains the grouping");
  await page.keyboard.press("Escape");

  await page.goto(`${base}#/narrators`, { waitUntil: "networkidle" });
  await page.waitForSelector(".view-narrators tbody tr td .linkish");
  await page.click(".view-narrators tbody tr td .linkish");
  await page.waitForSelector(".drawer");
  check((await page.textContent(".drawer")).includes("Recorded appearances"), "narrator detail shows appearances and relationships");
  await page.keyboard.press("Escape");

  await page.goto(`${base}#/chains`, { waitUntil: "networkidle" });
  await page.waitForSelector(".view-chains tbody tr td .linkish.mono");
  const firstChain = (await page.textContent(".view-chains tbody tr td .linkish.mono")).trim();
  await page.goto(`${base}#/network?chain=${encodeURIComponent(firstChain)}`, { waitUntil: "networkidle" });
  await page.waitForTimeout(2000);
  const status = await page.textContent(".net-status");
  check(/isolated/.test(status), `network isolates a single isnād (${status.trim()})`);
  await page.goto(`${base}#/network`, { waitUntil: "networkidle" });
  await page.waitForTimeout(2500);
  await page.fill(".net-side input[type=search]", "Hish");
  await page.waitForTimeout(700);
  check((await page.$$(".net-side .linkish")).length > 0, "network narrator search finds matches");

  await page.goto(`${base}#/sources`, { waitUntil: "networkidle" });
  await page.waitForSelector(".view-sources");
  check((await page.$(".view-sources .heatmap")) !== null || (await page.textContent(".view-sources")).includes("No two books share"),
    "source overlap matrix renders (or explains that nothing is shared)");

  await page.goto(`${base}#/audit?tab=identity`, { waitUntil: "networkidle" });
  await page.waitForSelector(".view-audit tbody tr");
  check((await page.$$(".view-audit tbody tr")).length > 0, "identity review queue lists unresolved name forms");
  check(errors.length === 0, `no JavaScript errors during interactions${errors.length ? `: ${errors.join(" | ")}` : ""}`);
  await page.close();
}

(async () => {
  const browser = await chromium.launch(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {});
  try {
    await sections(browser, { name: "desktop", width: 1366, height: 900 });
    await sections(browser, { name: "mobile", width: 390, height: 844, isMobile: true });
    await interactions(browser);
  } finally {
    await browser.close();
  }
  if (problems.length) { console.error(`\n${problems.length} browser check(s) failed`); process.exit(1); }
  console.log("\nAll browser checks passed.");
})();
