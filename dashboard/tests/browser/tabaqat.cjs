// Browser tests for the Ṭabaqāt dashboard as it is published: nested in tabaqat/ under the isnād
// dashboard and served from a path prefix, as on GitHub Pages.
//
//   node dashboard/tests/browser/tabaqat.cjs <site-base-url> [screenshot-dir]
//
// <site-base-url> is the address of the site root (the isnād dashboard), for instance
// http://127.0.0.1:8080/jarh/ ; the Ṭabaqāt dashboard is expected at <site-base-url>tabaqat/.
// Uses the Playwright package; set PW_CHANNEL=chrome to use an installed Google Chrome.
//
// No figure of the research is written into this file.  Every expected number is worked out
// here, in Node, from the dataset that the site publishes, and is then compared with what the
// page shows and with what it exports.  The records and narrators named below are preferred
// examples only: when one of them no longer shows its case (the research has moved on), another
// example of the same case is taken from the data, and a case that the data no longer contains
// is reported as skipped, not as a failure.
let pw;
try { pw = require("playwright"); } catch { pw = require("playwright-core"); }
const { chromium } = pw;
const fs = require("fs");

const base = (process.argv[2] || "http://127.0.0.1:8765/").replace(/\/*$/, "/");
const shots = process.argv[3] || null;
const site = `${base}tabaqat/`;
const VIEWS = ["tabaqat", "narrators", "routes", "review"];
const DESKTOP = { name: "desktop", width: 1366, height: 900 };
const MOBILE = { name: "mobile", width: 390, height: 844, isMobile: true };
const PAGE_SIZE = 20;          // route cards per page
const MAX_COMPARE = 3;         // routes in one comparison

const problems = [];
let skipped = 0;
const check = (cond, msg) => { if (!cond) problems.push(msg); console.log(`${cond ? "  ok  " : "  FAIL"} ${msg}`); return !!cond; };
const skip = (msg) => { skipped += 1; console.log(`  skip  ${msg}`); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const sum = (xs) => xs.reduce((a, b) => a + b, 0);
const plural = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
const words = (xs, last = "and") => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} ${last} ${xs[xs.length - 1]}`);
const hashOf = (view, params = {}) => {
  const query = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    .map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  return `#/${view}${query ? `?${query}` : ""}`;
};

// ------------------------------------------------------------------ the dataset, read independently of the page
const exact = (m) => (m.ls === "exact" || m.ls === "anchor" ? m.lv : null);
// What one position of one route must show as its level.
const levelText = (m) => (m.ls === "anchor" ? "0" : m.ls === "exact" ? String(m.lv) : m.min !== null && m.min !== undefined ? `≥ ${m.min}` : "—");

async function getJSON(url) {
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res.json();
}

async function loadDataset() {
  const manifest = await getJSON(`${base}data/manifest.json`);
  for (const name of ["tabaqat", "tabaqat_review"]) {
    if (!manifest.files || !manifest.files[name]) throw new Error(`manifest.json does not list ${name}.json: generate the data first`);
  }
  const tab = await getJSON(`${base}data/${manifest.files.tabaqat.path}`);
  const review = await getJSON(`${base}data/${manifest.files.tabaqat_review.path}`);
  return {
    manifest, tab, review, routes: tab.routes, types: tab.annotation_types,
    byId: new Map(tab.narrators.map((n) => [n.id, n])),
    // The people that are counted: an accepted identity with at least one resolved mention.
    people: tab.narrators.filter((n) => n.occurs && n.identity.status === "accepted"),
    extras: tab.narrators.filter((n) => !(n.occurs && n.identity.status === "accepted")),
    anchor: tab.anchor ? tab.anchor.id : null,
  };
}

// The filter rule, restated from its definition (dashboard/docs/TABAQAT.md, "Filters"):
//   a narrator is kept when its own attributes match and, if a route- or level-filter is active,
//   it stands in an independent route that matches (at that level, if a level is chosen);
//   a route is kept when its own attributes match and, if a narrator- or level-filter is active,
//   it has a position that matches (at that level).
// `id` stands for a text search by ID, which can only match that one narrator.
function selection(D, f) {
  const lv = f.lv === undefined ? undefined : Number(f.lv);
  const own = (n) => (f.g === undefined || (f.g === "u" ? n.tabaqa === null : n.tabaqa === Number(f.g)))
    && (f.st === undefined || n.state === f.st) && (f.rs === undefined || n.research === f.rs)
    && (f.id === undefined || n.id === f.id);
  const ownRoute = (r) => (f.src === undefined || r.src === f.src)
    && (f.ann === undefined || (f.ann === "none" ? !r.ann.length : f.ann === "any" ? r.ann.length > 0 : r.ann.some((a) => a.t === f.ann)));
  const personScoped = f.g !== undefined || f.st !== undefined || f.rs !== undefined || f.id !== undefined;
  const routeScoped = lv !== undefined || f.src !== undefined || f.ann !== undefined;
  const at = (m) => lv === undefined || exact(m) === lv;
  const narrators = D.people.filter((n) => own(n) && (!routeScoped
    || D.routes.some((r) => r.independent && ownRoute(r) && r.m.some((m) => m.id === n.id && at(m)))));
  const routes = D.routes.filter((r) => ownRoute(r) && ((!personScoped && lv === undefined)
    || r.m.some((m) => at(m) && (!personScoped || (!!m.id && D.byId.has(m.id) && own(D.byId.get(m.id)))))));
  return { narrators: narrators.map((n) => n.id).sort(), routes: routes.map((r) => r.key).sort() };
}

// Edges of a route on which a supplementary list marks a break (edge e lies between positions e and e + 1).
function breakEdges(D, r) {
  const out = new Set();
  for (const a of r.ann) {
    if (a.scope !== "edge" || a.from === null || a.to === null || !D.types[a.t] || D.types[a.t].effect !== "break") continue;
    for (let i = Math.min(a.from, a.to); i < Math.max(a.from, a.to); i += 1) out.add(i);
  }
  return [...out].sort((x, y) => x - y);
}

// One example of each case the dashboard has to show, taken from the data.
function examples(D) {
  const prefer = (list, ids, ok) => list.find((x) => ids.includes(x.id) && ok(x)) || list.find(ok) || null;
  const independent = D.routes.filter((r) => r.independent);
  // The level of a narrator in a route: the position nearest the source.
  const levelIn = (r, id) => { for (let i = r.m.length - 1; i >= 0; i -= 1) if (r.m[i].id === id) return exact(r.m[i]); return null; };

  // One person at two different levels, with one clean route for each level.
  let multi = null;
  for (const n of [D.byId.get("N000005"), ...D.people]) {
    if (!n || !D.people.includes(n) || n.levels.length < 2) continue;
    const found = n.levels.map((lv) => ({ lv, route: prefer(independent, ["MUS-1422b#r1", "MUS-1422d#r1"], (r) => r.status === "exact" && levelIn(r, n.id) === lv) }))
      .filter((x) => x.route);
    if (found.length >= 2) { multi = { n, a: found[0], b: found[1] }; break; }
  }
  // Records with several routes of which a supplementary list marks a break in exactly one.
  const branches = [];
  for (const nid of [...new Set(["MKB-69", "DUQ-1748", ...D.tab.records.map((x) => x.id)])]) {
    const routes = D.routes.filter((r) => r.nid === nid);
    const marked = routes.filter((r) => breakEdges(D, r).length);
    if (routes.length > 1 && marked.length === 1) branches.push({ nid, marked: marked[0], others: routes.filter((r) => r !== marked[0]) });
    if (branches.length === 2) break;
  }
  const perSource = new Map();
  for (const r of D.routes) perSource.set(r.src, (perSource.get(r.src) || 0) + 1);
  const perType = new Map();
  for (const r of D.routes) for (const t of new Set(r.ann.map((a) => a.t))) perType.set(t, (perType.get(t) || 0) + 1);
  const top = (map) => ([...map.entries()].sort((x, y) => y[1] - x[1] || String(x[0]).localeCompare(String(y[0])))[0] || [null])[0];
  const gens = D.tab.scheme ? D.tab.scheme.tabaqat : [];
  const largest = gens.slice().sort((x, y) => y.narrators - x.narrators || x.n - y.n)[0];
  return {
    multi, branches,
    broken: prefer(D.routes, ["TKK-1445#r1"], (r) => r.anchored && breakEdges(D, r).length > 0),
    unanchored: prefer(D.routes, ["BUK-3896#r1"], (r) => r.status === "unanchored" && r.independent && r.m.length > 1),
    borrowed: prefer(D.routes, ["MKM-3129#r1"], (r) => r.borrowed),
    repeated: prefer(D.routes, ["MSC-7376#r1"], (r) => Object.keys(r.repeated || {}).length > 0),
    gap: prefer(D.routes, [], (r) => r.anchored && r.m.some((m, i) => m.k === "gap" && i < r.anchor_pos)),
    citation: prefer(D.routes, [], (r) => r.links.includes("~")),
    // A generation with narrators: the one of the two-level example, otherwise the largest.
    gen: multi && multi.n.tabaqa !== null ? multi.n.tabaqa : (largest && largest.narrators ? largest.n : null),
    src: top(perSource), annType: top(perType),
    state: ["proposed", "no-entry", "ambiguous", "disputed", "no-statement", "awaiting"].find((s) => D.people.some((n) => n.state === s)) || null,
    research: ["researched", "profile-empty", "no-profile"].find((s) => D.people.some((n) => n.research === s)) || null,
  };
}

// ------------------------------------------------------------------ the page
async function open(browser, vp = DESKTOP) {
  const context = await browser.newContext({ viewport: { width: vp.width, height: vp.height }, isMobile: !!vp.isMobile,
    deviceScaleFactor: 1, acceptDownloads: true });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => { if (m.type() === "error") errors.push(`console: ${m.text()}`); });
  // A request cut short by leaving the page is not a failure of the site.
  page.on("requestfailed", (r) => { if (!r.failure() || r.failure().errorText !== "net::ERR_ABORTED") errors.push(`requestfailed: ${r.url()}`); });
  page.on("response", (r) => { if (r.status() >= 400) errors.push(`HTTP ${r.status()}: ${r.url()}`); });
  return { context, page, errors };
}

// The view and the profile drawer of the current address are on screen.
const settle = (page) => page.waitForFunction(() => window.tabaqat && typeof window.tabaqat.settled === "function" && window.tabaqat.settled(),
  null, { timeout: 30000 });

async function visit(page, hash = "") {
  await page.goto(`${site}${hash}`, { waitUntil: "load" });
  await settle(page);
}

const hashNow = (page) => { const url = page.url(); const at = url.indexOf("#"); return at < 0 ? "" : url.slice(at); };
const overflowOf = (page, vp) => page.evaluate((w) => Math.max(document.documentElement.scrollWidth - window.innerWidth, document.documentElement.scrollWidth - w), vp.width);
const since = (errors, from) => (errors.length > from ? ` (${errors.slice(from).join(" | ")})` : "");

// A browser lets one page start only so many downloads in a row (ten in Chromium) before it asks
// the reader; a test that exports more than that from one page would wait for a prompt nobody
// sees.  Long series of exports therefore use a fresh page each (see filtersAndExports).
async function exported(page, selector) {
  const [download] = await Promise.all([page.waitForEvent("download", { timeout: 15000 }), page.click(selector)]);
  return { name: download.suggestedFilename(), text: fs.readFileSync(await download.path(), "utf8") };
}

function parseCSV(text) {
  const rows = [];
  let row = [], cell = "", quoted = false;
  const s = text.replace(/^﻿/, "");
  for (let i = 0; i < s.length; i += 1) {
    const c = s[i];
    if (quoted) {
      if (c !== '"') cell += c;
      else if (s[i + 1] === '"') { cell += '"'; i += 1; } else quoted = false;
    } else if (c === '"') quoted = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; }
    else if (c !== "\r") cell += c;
  }
  if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
  return rows;
}

// What a list view shows: its own count, the rows behind it, and the figures of the filter bar.
const shown = (page, view) => page.evaluate((v) => {
  const count = (id) => { const el = document.getElementById(id); return el ? Number(el.dataset.count) : null; };
  const bar = (document.getElementById("f-count").textContent.match(/\d[\d,]*/g) || []).map((x) => Number(x.replace(/,/g, "")));
  const handle = window.tabaqat.counts();
  if (v === "narrators") return { count: count("narrators-count"), ids: [...document.querySelectorAll("#narrators-table tbody tr")].map((tr) => tr.dataset.id), bar, handle };
  if (v === "tabaqat") {
    return { count: count("tabaqat-count"), bar, handle,
      rows: [...document.querySelectorAll("#gen-list .gen-n strong, #state-list .gen-n strong")].map((el) => Number(el.textContent.replace(/[^\d]/g, ""))) };
  }
  return { count: count("routes-count"), cards: document.querySelectorAll("article.route-card").length, bar, handle };
}, view);

// Every route card on screen, as data.
// The link between positions e and e + 1 is "edge e"; a link sits between the two positions it joins.
const cardsOf = (page) => page.$$eval("article.route-card", (els) => els.map((el) => {
  const edges = (selector) => [...el.querySelectorAll(`ol.ladder > li.link${selector}`)].map((li) => Number(li.dataset.edge)).sort((x, y) => x - y);
  const links = [...el.querySelectorAll("ol.ladder > li.link")];
  return {
    key: el.dataset.route, occurrence: el.dataset.occurrence,
    rungs: [...el.querySelectorAll("ol.ladder > li[data-pos]")].map((li) => ({ pos: Number(li.dataset.pos), level: li.dataset.level, id: li.dataset.narrator || null })),
    links: links.length, breaks: edges(".break"), cites: edges(".cite"), cited: edges('[data-cited="true"]'),
    placed: links.every((li) => Number(li.dataset.edge) === Math.min(Number(li.previousElementSibling.dataset.pos), Number(li.nextElementSibling.dataset.pos))),
    chips: [...el.querySelectorAll("header .chips .chip")].map((c) => c.textContent.trim()),
    text: el.textContent,
  };
}));

// What is wrong with a card, compared with the route of the dataset (nothing, if it is right).
function cardProblems(D, r, card, order = "source") {
  const out = [];
  let rungs = r.m.map((m, pos) => ({ pos, level: levelText(m), id: m.id || null }));
  if (order === "source") rungs = rungs.reverse();
  if (!same(card.rungs, rungs)) out.push("positions or levels differ");
  const breaks = breakEdges(D, r);
  if (!same(card.breaks, breaks)) out.push(`breaks at ${card.breaks.join(",") || "none"} instead of ${breaks.join(",") || "none"}`);
  const cited = r.links.map((l, e) => (l === "~" ? e : null)).filter((e) => e !== null);
  if (!same(card.cited, cited) || !same(card.cites, cited.filter((e) => !breaks.includes(e)))) out.push("citation links differ");
  if (card.links !== Math.max(0, r.m.length - 1) || !card.placed) out.push("a link is missing or misplaced");
  if (!r.anchored && card.rungs.some((x) => x.id === D.anchor)) out.push("the anchor is shown although the route does not record her");
  if (!r.anchored && card.rungs.some((x) => x.level !== "—")) out.push("a level is shown although the route is not anchored");
  if (r.borrowed !== card.chips.some((c) => /not independent evidence/.test(c))) out.push("the label of a reproduced route is wrong");
  if (card.occurrence !== r.id) out.push("occurrence differs");
  return out;
}

// ------------------------------------------------------------------ the nested site
async function nestedPaths(browser, D) {
  const { context, page, errors } = await open(browser);
  const requests = [];
  page.on("request", (r) => requests.push(r.url()));
  const files = D.manifest.files;
  for (const [label, url] of [["tabaqat/", site], ["tabaqat (without the final slash)", site.slice(0, -1)], ["tabaqat/index.html", `${site}index.html`]]) {
    requests.length = 0;
    const before = errors.length;
    await page.goto("about:blank");
    await page.goto(url, { waitUntil: "load" });
    const ready = await page.evaluate(() => (window.tabaqat ? window.tabaqat.ready : false)).catch(() => false);
    const web = requests.filter((u) => /^https?:/.test(u));
    const outside = web.filter((u) => !u.startsWith(base));
    const data = web.filter((u) => u.startsWith(`${base}data/`)).map((u) => u.slice(`${base}data/`.length).split("?")[0]);
    check(ready === true && errors.length === before && !outside.length && page.url().startsWith(site)
      && ["manifest.json", files.tabaqat.path, files.tabaqat_review.path].every((f) => data.includes(f)),
    `${label} loads: the shared files and the data are found from the nested folder and nothing is requested outside the site${since(errors, before)}${outside.length ? ` (outside: ${outside.slice(0, 3).join(", ")})` : ""}`);
  }

  await visit(page, "#/narrators");
  const fresh = await page.evaluate(() => ({ line: document.getElementById("freshness").textContent, version: (document.getElementById("dataset-version") || {}).textContent || "",
    footer: document.getElementById("footer").textContent, title: document.title }));
  check(/Dataset generated/.test(fresh.line) && fresh.version.includes(D.manifest.dataset_version) && fresh.footer.includes(D.manifest.dataset_version)
    && (!D.manifest.commit || !D.manifest.commit.short || fresh.line.includes(D.manifest.commit.short)),
  `the page says which dataset it shows (version ${D.manifest.dataset_version}) and when it was generated`);

  const toIsnad = await page.$eval("#isnad-link", (a) => a.href);
  await page.click("#isnad-link");
  const overview = await page.waitForSelector(".view-overview", { timeout: 20000 }).then(() => true).catch(() => false);
  const landed = page.url();
  const toTabaqat = await page.$eval("#tabaqat-link", (a) => a.href).catch(() => null);
  check(toIsnad === base && overview && landed.startsWith(base) && !landed.startsWith(site) && toTabaqat === site,
    "the link to the isnād dashboard leads to the site root, which links back to tabaqat/");
  await page.click("#tabaqat-link");
  await settle(page);
  check(page.url().startsWith(site) && await page.$("#main .view-tabaqat") !== null, "the isnād dashboard's link opens the Ṭabaqāt dashboard");

  await visit(page, "#/routes");
  const network = await page.$eval('a[href$="#/network"]', (a) => a.href).catch(() => null);
  check(network === `${base}#/network`, "the network link of the Routes view points to the isnād dashboard's network view");
  check(errors.length === 0, `no error while moving between the two dashboards${since(errors, 0)}`);
  await context.close();
}

// ------------------------------------------------------------------ every view, on both screens
async function sections(browser, D, E, vp) {
  const { context, page, errors } = await open(browser, vp);
  const states = [
    ...VIEWS.map((v) => ({ name: v, view: v, hash: `#/${v}` })),
    { name: "tabaqat-open", view: "tabaqat", hash: "#/tabaqat?open=all", wait: ".ncard" },
    { name: "review-files", view: "review", hash: "#/review?queue=files", wait: ".queue-body .panel" },
  ];
  if (E.multi) {
    states.push({ name: "routes-comparison", view: "routes", hash: hashOf("routes", { cmp: `${E.multi.a.route.key},${E.multi.b.route.key}` }), wait: "#comparison table" });
    states.push({ name: "routes-narrator", view: "routes", hash: hashOf("routes", { nar: E.multi.n.id }), wait: "section[data-selected-narrator]" });
    states.push({ name: "narrator-profile", view: "narrators", hash: hashOf("narrators", { n: E.multi.n.id }), wait: "aside.drawer .drawer-section" });
  }
  for (const s of states) {
    const before = errors.length;
    await visit(page, s.hash);
    const rendered = await page.$(`#main .view-${s.view}`) !== null
      && (!s.wait || await page.waitForSelector(s.wait, { timeout: 10000 }).then(() => true).catch(() => false));
    const state = await page.evaluate(() => ({
      error: !!document.querySelector("#main .error-box:not(#blocking-banner), #load-error, aside.drawer .error-box"),
      current: (document.querySelector('#nav a[aria-current="page"]') || { dataset: {} }).dataset.view || null,
      title: document.title }));
    const overflow = await overflowOf(page, vp);
    if (shots) await page.screenshot({ path: `${shots}/tabaqat-${vp.name}-${s.name}.png` });
    check(rendered && !state.error && state.current === s.view && errors.length === before && overflow <= 2,
      `[${vp.name}] ${s.name} renders${since(errors, before)}${overflow > 2 ? ` (overflow ${overflow}px)` : ""}${state.error ? " (error box)" : ""}`);
  }
  await context.close();
}

// ------------------------------------------------------------------ links, reload, history
async function deepLinks(browser, D, E) {
  const { context, page, errors } = await open(browser);

  await visit(page, "#/chronology");
  const fallback = await page.evaluate(() => ({ view: !!document.querySelector("#main .view-tabaqat"), note: (document.querySelector("#main .view-tabaqat > .note.warn") || {}).textContent || "" }));
  await page.goto("about:blank");
  await visit(page, "");
  check(fallback.view && /no view called/.test(fallback.note) && await page.$("#main .view-tabaqat") !== null,
    "the address without a view opens the Ṭabaqāt view, and an unknown view name falls back to it and says so");

  if (E.multi) {
    const { n, a, b } = E.multi;
    const hash = hashOf("routes", { cmp: `${a.route.key},${b.route.key}` });
    await page.goto("about:blank");
    await visit(page, hash);
    const read = () => page.evaluate((id) => {
      const li = document.querySelector(`#comparison li[data-differs="${id}"]`);
      return { sentence: li ? li.textContent : null,
        matrix: [...document.querySelectorAll("#comparison tbody tr[data-level]")].map((tr) => [Number(tr.dataset.level), ...[...tr.querySelectorAll("td")].map((td) => td.dataset.narrator || null)]) };
    }, n.id);
    const column = (r) => { const m = new Map(); for (let i = r.m.length - 1; i >= 0; i -= 1) { const lv = exact(r.m[i]); if (lv !== null && !m.has(lv)) m.set(lv, r.m[i].id || null); } return m; };
    const ca = column(a.route), cb = column(b.route);
    const matrix = [];
    for (let lv = 0; lv <= Math.max(...ca.keys(), ...cb.keys()); lv += 1) matrix.push([lv, ca.has(lv) ? ca.get(lv) : null, cb.has(lv) ? cb.get(lv) : null]);
    const first = await read();
    check(!!first.sentence && first.sentence.includes(`level ${a.lv} in ${a.route.nid}`) && first.sentence.includes(`level ${b.lv} in ${b.route.nid}`),
      `a link to a comparison opens it: ${n.name} stands at level ${a.lv} in ${a.route.nid} and at level ${b.lv} in ${b.route.nid}`);
    check(same(first.matrix, matrix), "the comparison sets each narrator in the row of his or her level in that route");
    await page.reload({ waitUntil: "load" });
    await settle(page);
    check(same(await read(), first) && page.url() === `${site}${hash}`, "the comparison survives a reload of the nested page");

    await page.goto("about:blank");
    await visit(page, hashOf("narrators", { n: n.id }));
    const profile = () => page.evaluate(() => {
      const d = document.querySelector("aside.drawer");
      return d ? { id: d.dataset.drawer, title: document.getElementById("drawer-title").textContent.trim(), text: d.textContent,
        marked: [...d.querySelectorAll("mark")].map((el) => el.textContent), links: [...d.querySelectorAll("a[href]")].map((el) => el.getAttribute("href")) } : null;
    });
    const p = await profile();
    const accepted = n.assertions.find((x) => x.status === "accepted" && (!D.tab.scheme || x.scheme === D.tab.scheme.id));
    check(!!p && p.id === n.id && p.title === n.name
      && (n.tabaqa === null ? /No ṭabaqa is assigned/.test(p.text) : p.text.includes(`Ṭabaqa ${n.tabaqa}`))
      && p.text.includes(`Transmission ${words(n.levels.map((l) => `level ${l}`))}`),
    `a link to a narrator opens the profile: ${n.name}, ${n.tabaqa === null ? "no ṭabaqa assigned" : `ṭabaqa ${n.tabaqa}`}, transmission ${words(n.levels.map((l) => `level ${l}`))}`);
    if (accepted && accepted.quote) {
      check(p.text.includes(accepted.quote) && (!accepted.phrase || p.marked.includes(accepted.phrase))
        && (!accepted.entry || p.text.includes(`no. ${accepted.entry}`)) && (!accepted.url || p.links.includes(accepted.url)),
      `the profile quotes the entry of the source behind the ṭabaqa (entry ${accepted.entry || "—"}), marks the wording and links to the page`);
    } else skip("the example narrator has no accepted classification to show the evidence of");
    await page.reload({ waitUntil: "load" });
    await settle(page);
    const reloaded = await profile();
    await page.keyboard.press("Escape");
    await settle(page);
    const closed = await page.$("aside.drawer") === null && !/[?&]n=/.test(hashNow(page));
    await page.goBack();
    await settle(page);
    check(!!reloaded && reloaded.id === n.id && closed && (await profile() || {}).id === n.id,
      "the open profile survives a reload, Escape closes it and takes it out of the address, and Back opens it again");
    await page.keyboard.press("Escape");
    await settle(page);
  } else skip("no narrator stands at two exact levels in this dataset: comparison and profile links not tested");

  await visit(page, hashOf("narrators", { n: "N999999" }));
  const unknown = await page.textContent("aside.drawer").catch(() => "");
  await page.keyboard.press("Escape");
  await settle(page);
  await visit(page, hashOf("routes", { rec: "NOPE-1", nar: "N999999", cmp: "nothing" }));
  const notes = await page.$$eval("#main .view-routes > .note.warn", (els) => els.map((el) => el.textContent));
  check(/is not an ID of the narrator register/.test(unknown) && notes.some((t) => /is not a record of this dataset/.test(t))
    && notes.some((t) => /is not an ID of the narrator register/.test(t)) && notes.some((t) => /None of the routes named in the link exists/.test(t)),
  "links that name an unknown narrator, record or route explain themselves instead of failing");

  await visit(page, "#/narrators");
  await page.click('#nav a[data-view="routes"]');
  await settle(page);
  const forward = await page.$("#main .view-routes") !== null;
  await page.goBack();
  await settle(page);
  const back = await page.$("#main .view-narrators") !== null;
  await page.goForward();
  await settle(page);
  check(forward && back && await page.$("#main .view-routes") !== null, "Back and Forward move between the views");

  await page.goto("about:blank");
  await visit(page, "#/review?queue=files");
  await page.reload({ waitUntil: "load" });
  await settle(page);
  check(await page.$eval('button.queue-btn[aria-current="true"]', (b) => b.dataset.queue).catch(() => null) === "files" && hashNow(page) === "#/review?queue=files",
    "a link to a review queue survives a reload");

  if (E.gen !== null) {
    await visit(page, hashOf("narrators", { g: E.gen, sort: "records", dir: "desc" }));
    const nav = await page.$$eval("#nav a", (els) => Object.fromEntries(els.map((a) => [a.dataset.view, a.getAttribute("href")])));
    check(nav.routes === `#/routes?g=${E.gen}` && nav.review === `#/review?g=${E.gen}` && nav.narrators === `#/narrators?g=${E.gen}&sort=records&dir=desc`,
      "the navigation carries the filters from view to view and leaves each view's own settings behind");
  }
  check(errors.length === 0, `no error while following links${since(errors, 0)}`);
  await context.close();
}

// ------------------------------------------------------------------ filters, counts and exports
// One filter in the three views that list things: the screen, the filter bar and the exports must
// agree.  It runs in a page of its own, because of the limit on downloads (see exported()).
async function filterCase(browser, D, c, withCsv) {
  const want = selection(D, c.f);
  const version = D.manifest.dataset_version;
  const bad = [];
  const { context, page, errors } = await open(browser);
  try {
    const filtersOf = (json) => Object.entries(c.params).every(([k, v]) => String((json.selection.filters || {})[k]) === v)
      && Object.keys(json.selection.filters || {}).length === Object.keys(c.params).length;

    await visit(page, hashOf("narrators", c.params));
    const nar = await shown(page, "narrators");
    if (nar.count !== want.narrators.length || !same([...nar.ids].sort(), want.narrators)) bad.push(`register shows ${nar.count}, expected ${want.narrators.length}`);
    if (nar.handle.narrators !== want.narrators.length || nar.bar[0] !== want.narrators.length || nar.bar[2] !== want.routes.length) bad.push("filter bar differs");
    const nj = await exported(page, '#main [data-export="json"]');
    const njson = JSON.parse(nj.text);
    if (njson.count !== nar.count || !same(njson.rows.map((r) => r.id), nar.ids) || njson.dataset_version !== version
      || nj.name !== `narrators-${version}.json` || !filtersOf(njson)) bad.push("JSON export of the register differs from the screen");
    if (withCsv && nar.count > 0) {
      const csv = await exported(page, '#main [data-export="csv"]');
      const rows = parseCSV(csv.text);
      const sample = D.byId.get(nar.ids[0]);
      check(csv.text.charCodeAt(0) === 0xFEFF && rows[0][0] === "ID" && same(rows.slice(1).map((r) => r[0]), nar.ids) && rows.every((r) => r.length === rows[0].length)
        && csv.name === `narrators-${version}.csv` && rows[1][rows[0].indexOf("Name")] === sample.name && (!sample.arabic || rows[1][rows[0].indexOf("Arabic")] === sample.arabic),
      `the CSV export holds the same ${plural(nar.count, "narrator")} as the screen, in the same order, with the Arabic intact`);
    }

    await visit(page, hashOf("tabaqat", c.params));
    const tb = await shown(page, "tabaqat");
    if (tb.count !== want.narrators.length || sum(tb.rows) !== want.narrators.length) bad.push(`generation rows hold ${sum(tb.rows)}, expected ${want.narrators.length}`);
    const tj = JSON.parse((await exported(page, '#main [data-export="json"]')).text);
    if (tj.count !== want.narrators.length || !same(tj.rows.map((r) => r.id).sort(), want.narrators)) bad.push("JSON export of the Ṭabaqāt view differs");

    await visit(page, hashOf("routes", c.params));
    const rt = await shown(page, "routes");
    if (rt.count !== want.routes.length || rt.handle.routes !== want.routes.length || rt.cards !== Math.min(PAGE_SIZE, want.routes.length)) bad.push(`route list shows ${rt.count}, expected ${want.routes.length}`);
    const rj = await exported(page, '#main [data-export="json"]');
    const rjson = JSON.parse(rj.text);
    if (rjson.count !== rt.count || !same(rjson.rows.map((r) => r.key).sort(), want.routes) || rj.name !== `routes-${version}.json` || !filtersOf(rjson)) bad.push("JSON export of the routes differs from the screen");

    check(!bad.length && !errors.length,
      `filter “${c.label}”: ${plural(want.narrators.length, "narrator")} and ${plural(want.routes.length, "route")} — the same in the register, the generation rows, the route list, the filter bar and the exports${bad.length ? ` (${bad.join("; ")})` : ""}${since(errors, 0)}`);
  } finally {
    await context.close();
  }
}

async function filtersAndExports(browser, D, E) {
  const { context, page, errors } = await open(browser);
  const total = D.people.length;
  const mentioned = new Set(D.routes.flatMap((r) => r.m.map((m) => m.id).filter(Boolean)));

  await visit(page, "#/narrators");
  const all = await shown(page, "narrators");
  check(all.count === total && all.ids.length === total && new Set(all.ids).size === total && total === D.tab.metrics.narrators && total === mentioned.size
    && all.handle.narrators === total && same(all.bar, [D.tab.metrics.narrators, D.routes.length]),
  `without a filter the register lists every identified narrator once: ${total} rows for the ${mentioned.size} distinct IDs named in the routes`);

  if (D.extras.length) {
    await visit(page, "#/narrators?all=1");
    const withExtras = await page.evaluate(() => ({ rows: document.querySelectorAll("#narrators-table tbody tr").length,
      uncounted: [...document.querySelectorAll("#narrators-table tbody tr.uncounted")].map((tr) => tr.dataset.id).sort(), count: Number(document.getElementById("narrators-count").dataset.count) }));
    check(withExtras.rows === total + D.extras.length && withExtras.count === withExtras.rows && same(withExtras.uncounted, D.extras.map((n) => n.id).sort()),
      `register entries that are not counted (${D.extras.length}) are listed only on request, and marked`);
  }

  const cases = [];
  const add = (label, params, f = params) => cases.push({ label, params, f });
  if (E.gen !== null) add(`ṭabaqa ${E.gen}`, { g: String(E.gen) });
  add("no assigned ṭabaqa", { g: "u" });
  if (E.multi) {
    add(`level ${E.multi.a.lv}`, { lv: String(E.multi.a.lv) });
    if (E.gen !== null) add(`ṭabaqa ${E.gen} at level ${E.multi.a.lv}`, { g: String(E.gen), lv: String(E.multi.a.lv) });
    add(`search for ${E.multi.n.id}`, { q: E.multi.n.id }, { id: E.multi.n.id });
  }
  if (D.anchor) add("level 0", { lv: "0" });
  if (E.src) add(`source ${E.src}`, { src: E.src });
  if (E.annType) add(`annotation ${E.annType}`, { ann: E.annType });
  add("any annotation", { ann: "any" });
  add("no annotation", { ann: "none" });
  if (E.state) add(`classification ${E.state}`, { st: E.state });
  if (E.research) add(`research ${E.research}`, { rs: E.research });
  if (E.src && E.state) add(`source ${E.src}, classification ${E.state}`, { src: E.src, st: E.state });

  let withCsv = true;
  for (const c of cases) { await filterCase(browser, D, c, withCsv); withCsv = false; }

  // The controls themselves.
  if (E.gen !== null && E.multi) {
    const g = String(E.gen), lv = String(E.multi.a.lv);
    await visit(page, "#/narrators");
    await page.selectOption("#f-g", g);
    await settle(page);
    const one = { hash: hashNow(page), ...(await shown(page, "narrators")), chips: await page.$$eval("#f-chips .filter-chip", (els) => els.map((el) => el.textContent)) };
    await page.selectOption("#f-lv", lv);
    await settle(page);
    const two = { hash: hashNow(page), ...(await shown(page, "narrators")) };
    await page.click('[data-remove-filter="lv"]');
    await settle(page);
    const three = { hash: hashNow(page), ...(await shown(page, "narrators")) };
    check(one.hash === `#/narrators?g=${g}` && one.count === selection(D, { g }).narrators.length && one.chips.length === 1 && one.chips[0].includes(`Ṭabaqa ${g}`)
      && two.hash === `#/narrators?g=${g}&lv=${lv}` && two.count === selection(D, { g, lv }).narrators.length
      && three.hash === one.hash && three.count === one.count,
    "choosing a filter, adding a second one and removing it again each change the address and the list at once");

    await page.click('#nav a[data-view="tabaqat"]');
    await settle(page);
    const expected = selection(D, { g }).narrators.length;
    const rows = await page.evaluate(() => [...document.querySelectorAll("section.gen")].map((s) => ({ key: s.dataset.gen,
      open: s.querySelector("button.gen-head").getAttribute("aria-expanded") === "true", cards: s.querySelectorAll(".ncard").length,
      n: Number(s.querySelector(".gen-n strong").textContent.replace(/[^\d]/g, "")) })));
    const mine = rows.find((r) => r.key === g);
    check(hashNow(page) === `#/tabaqat?g=${g}` && !!mine && mine.n === expected && rows.filter((r) => r.key !== g).every((r) => r.n === 0 && !r.open)
      && (expected > 80 || (mine.open && mine.cards === expected)),
    `the filter follows into the Ṭabaqāt view: only the row of ṭabaqa ${g} holds narrators (${expected}) and it opens by itself`);
    await page.click("#f-clear");
    await settle(page);
    const cleared = await shown(page, "tabaqat");
    check(hashNow(page) === "#/tabaqat" && cleared.count === total && await page.$eval("#f-clear", (b) => b.disabled) && /no filter active/.test(await page.textContent("#f-count")),
      "“Clear filters” restores the full dataset and the plain address");
  }

  // Search: by ID, name, alias and Arabic; typing does not pile up history entries.
  if (E.multi) {
    const n = E.multi.n;
    await visit(page, "#/narrators");
    const depth = await page.evaluate(() => history.length);
    await page.click("#f-q");
    await page.keyboard.type(n.id, { delay: 230 });
    await page.waitForFunction((id) => new URLSearchParams(location.hash.split("?")[1] || "").get("q") === id, n.id, { timeout: 10000 });
    await settle(page);
    const typed = { ...(await shown(page, "narrators")), depth: await page.evaluate(() => history.length),
      focus: await page.evaluate(() => document.activeElement.id), value: await page.inputValue("#f-q") };
    check(same(typed.ids, [n.id]) && typed.depth === depth && typed.focus === "f-q" && typed.value === n.id,
      `typing ${n.id} in the search box narrows the register to ${n.name} while the keyboard stays in the box, without adding history entries`);
    const plain = n.name.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[ʿʾ]/g, "").toLowerCase();
    const terms = [["name", n.name], ["name without diacritics", plain], ["alias", n.aliases[0]], ["Arabic", n.arabic], ["Arabic alias", n.arabic_aliases[0]]].filter(([, t]) => t);
    const missed = [];
    for (const [kind, term] of terms) {
      await visit(page, hashOf("narrators", { q: term }));
      const hit = await shown(page, "narrators");
      if (!hit.ids.includes(n.id) || hit.count >= total) missed.push(kind);
    }
    check(!missed.length, `${n.name} is found by ${words(terms.map(([k]) => k))}${missed.length ? ` (not by: ${missed.join(", ")})` : ""}`);
  }

  await visit(page, hashOf("narrators", { q: "zzqqxx no such name" }));
  const none = { ...(await shown(page, "narrators")), text: await page.textContent("#main .empty").catch(() => "") };
  const emptyExport = JSON.parse((await exported(page, '#main [data-export="json"]')).text);
  await page.click("#main .empty button");
  await settle(page);
  check(none.count === 0 && /No narrator matches the current filters/.test(none.text) && emptyExport.count === 0 && emptyExport.rows.length === 0
    && hashNow(page) === "#/narrators" && (await shown(page, "narrators")).count === total,
  "a filter that matches nothing shows an empty state with a way back, and exports nothing");

  await visit(page, "#/narrators?g=99&lv=abc&src=NOPE&st=bogus");
  const ignored = { note: await page.textContent("#f-note"), ...(await shown(page, "narrators")) };
  check(["g=99", "lv=abc", "src=NOPE", "st=bogus"].every((x) => ignored.note.includes(x)) && ignored.count === total,
    "filter values that the dataset does not have are reported as ignored and filter nothing");

  await visit(page, "#/narrators");
  await page.click('th[data-sort="records"]');
  await settle(page);
  const desc = await page.evaluate(() => ({ first: document.querySelector("#narrators-table tbody tr").dataset.id, sort: document.querySelector('th[data-sort="records"]').getAttribute("aria-sort"),
    rows: document.querySelectorAll("#narrators-table tbody tr").length, hash: location.hash }));
  await page.click('th[data-sort="tabaqa"]');
  await settle(page);
  const byGen = await page.$$eval("#narrators-table tbody tr", (els) => els.map((tr) => tr.dataset.id));
  const gensInOrder = byGen.map((id) => D.byId.get(id).tabaqa);
  const assignedFirst = gensInOrder.slice(0, gensInOrder.filter((x) => x !== null).length);
  check(D.byId.get(desc.first).n_records === Math.max(...D.people.map((n) => n.n_records)) && desc.sort === "descending" && desc.rows === total
    && /sort=records/.test(desc.hash) && /dir=desc/.test(desc.hash) && byGen.length === total
    && assignedFirst.every((x, i) => x !== null && (i === 0 || assignedFirst[i - 1] <= x)),
  "sorting reorders the register (most records first; generations in order, unassigned last) and never changes its length");

  await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: new URL(base).origin }).catch(() => {});
  await visit(page, hashOf("routes", { g: E.gen === null ? "u" : E.gen, order: "recorded" }));
  await page.click("#f-copy");
  const clip = await page.evaluate(() => (navigator.clipboard ? navigator.clipboard.readText() : null)).catch(() => null);
  if (clip === null) skip("the clipboard cannot be read in this browser: “Copy link” not tested");
  else check(clip === page.url(), "“Copy link” copies the address of the view with its filters");

  check(errors.length === 0, `no error while filtering and exporting${since(errors, 0)}`);
  await context.close();
}

// ------------------------------------------------------------------ routes and levels
async function routesView(browser, D, E) {
  const { context, page, errors } = await open(browser);
  const byKey = new Map(D.routes.map((r) => [r.key, r]));

  await visit(page, "#/routes");
  const pager = await page.textContent("#main .pager").catch(() => "");
  for (let i = 0; i < 200 && await page.$("#main .pager button") !== null; i += 1) await page.click("#main .pager button");
  const cards = await cardsOf(page);
  const wrong = cards.map((c) => [c, byKey.get(c.key)]).map(([c, r]) => (r ? cardProblems(D, r, c).map((p) => `${r.id}: ${p}`) : [`${c.key}: not a route of the dataset`])).flat();
  check(cards.length === D.routes.length && new Set(cards.map((c) => c.key)).size === D.routes.length && !wrong.length
    && (D.routes.length <= PAGE_SIZE || pager.includes(`Showing ${PAGE_SIZE} of`)),
  `every recorded route is shown with exactly its recorded positions, levels, breaks and citation links (${D.routes.length} routes, ${sum(D.routes.map((r) => r.m.length))} positions)${wrong.length ? ` — ${wrong.slice(0, 4).join("; ")}` : ""}`);

  await visit(page, "#/routes?order=recorded");
  const recorded = await cardsOf(page);
  const wrongOrder = recorded.flatMap((c) => cardProblems(D, byKey.get(c.key), c, "recorded"));
  check(recorded.length > 0 && !wrongOrder.length && hashNow(page) === "#/routes?order=recorded", "the chains can be read compiler first, with the same levels");

  const cardOf = async (r) => {
    await visit(page, hashOf("routes", { rec: r.nid }));
    return (await cardsOf(page)).find((c) => c.key === r.key) || null;
  };

  if (E.broken) {
    const r = E.broken, edges = breakEdges(D, r), c = await cardOf(r);
    const beyond = c ? c.rungs.filter((x) => x.pos <= Math.min(...edges)) : [];
    check(!!c && !cardProblems(D, r, c).length && /A break is marked here/.test(c.text) && /No transmission is asserted between these two names/.test(c.text)
      && beyond.length > 0 && beyond.every((x) => !/^\d+$/.test(x.level)) && c.chips.some((t) => /exact only up to a break or gap/.test(t)),
    `${r.id}: the break marked by the supplementary list is shown between ${r.m[edges[0]].n} and ${r.m[edges[0] + 1].n}; no transmission is asserted there and the levels beyond it are lower bounds (${beyond.map((x) => x.level).join(", ")})`);
  } else skip("no anchored route with a marked break in this dataset");

  if (E.unanchored) {
    const r = E.unanchored, c = await cardOf(r);
    const note = r.note ? r.note.replace(/^./, (ch) => ch.toUpperCase()) : "";
    check(!!c && !cardProblems(D, r, c).length && c.rungs.length === r.m.length && c.rungs.every((x) => x.id !== D.anchor && x.level === "—")
      && c.chips.some((t) => /no levels/.test(t)) && (!note || c.text.includes(note)),
    `${r.id}: the route ends at ${r.m[r.m.length - 1].n}; ʿĀʾisha is not supplied and no level is shown`);
  } else skip("no route without the anchor in this dataset");

  if (E.borrowed) {
    const r = E.borrowed, c = await cardOf(r);
    const line = await page.textContent("#routes-count");
    check(!!c && !cardProblems(D, r, c).length && c.chips.some((t) => /reproduced from/.test(t) && /not independent evidence/.test(t) && r.borrowed_from.every((x) => t.includes(x)))
      && /reproduced from another record \(labelled, not counted\)/.test(line),
    `${r.id}: the route is kept and labelled as reproduced from ${r.borrowed_from.join(", ") || "another record"}, not as independent evidence`);
  } else skip("no reproduced route in this dataset");

  if (E.repeated) {
    const r = E.repeated, c = await cardOf(r);
    const [id, positions] = Object.entries(r.repeated)[0];
    check(!!c && !cardProblems(D, r, c).length && same(c.rungs.filter((x) => x.id === id).map((x) => x.pos).sort((x, y) => x - y), positions)
      && c.text.includes(`named ${positions.length} times in this route; every occurrence is kept`),
    `${r.id}: ${D.byId.get(id).name} is named ${positions.length} times and every occurrence keeps its own position`);
  } else skip("no route names a narrator twice in this dataset");

  if (E.gap) {
    const r = E.gap, c = await cardOf(r);
    const at = r.m.findIndex((m) => m.k === "gap");
    check(!!c && !cardProblems(D, r, c).length && /Omitted transmitters — number unknown/.test(c.text) && c.rungs.filter((x) => x.pos < at).every((x) => !/^\d+$/.test(x.level)),
      `${r.id}: omitted transmitters of unknown number are shown as such, and no exact level is given beyond them`);
  } else skip("no route with omitted transmitters before the anchor in this dataset");

  if (E.citation) {
    const r = E.citation, c = await cardOf(r);
    const alsoBroken = c ? c.cited.filter((e) => c.breaks.includes(e)) : [];
    check(!!c && !cardProblems(D, r, c).length && c.cited.length > 0
      && (!c.cites.length || /a citation, not a recorded transmission/.test(c.text))
      && (!alsoBroken.length || /The record itself gives this link as a citation, not as a transmission/.test(c.text)),
    `${r.id}: “${r.m[c ? c.cited[0] : 0].n}” cites “${r.m[(c ? c.cited[0] : 0) + 1].n}” — shown as a citation, not as a transmission${alsoBroken.length ? ", also where a supplementary list marks a break on the same link" : ""}`);
  } else skip("no route with a citation link in this dataset");

  for (const b of E.branches) {
    await visit(page, hashOf("routes", { rec: b.nid }));
    const list = await cardsOf(page);
    const marked = list.find((c) => c.key === b.marked.key);
    const others = b.others.map((r) => [r, list.find((c) => c.key === r.key)]);
    const panel = await page.textContent("section[data-selected-record]").catch(() => "");
    const typesOf = (r) => [...new Set(r.ann.map((a) => D.types[a.t] ? D.types[a.t].label : a.t))].sort();
    const chipTypes = (c) => c.chips.filter((t) => Object.values(D.types).some((x) => x.label === t)).sort();
    const edges = breakEdges(D, b.marked);
    check(list.length === 1 + b.others.length && !!marked && same(marked.breaks, edges) && same(chipTypes(marked), typesOf(b.marked))
      && others.every(([r, c]) => !!c && !c.breaks.length && same(chipTypes(c), typesOf(r)) && !cardProblems(D, r, c).length)
      && /One documentary record/.test(panel),
    `${b.nid}: the break is marked on ${b.marked.id} only, between ${b.marked.m[edges[0]].n} and ${b.marked.m[edges[0] + 1].n}; the other ${b.others.length === 1 ? "route keeps" : "routes keep"} only what is recorded for ${b.others.length === 1 ? "it" : "them"}`);
  }
  if (!E.branches.length) skip("no record with several routes of which exactly one carries a marked break");

  if (E.multi) {
    const { n, a } = E.multi;
    await visit(page, hashOf("routes", { nar: n.id }));
    const groups = new Map();
    const containing = D.routes.filter((r) => r.m.some((m) => m.id === n.id));
    for (const r of containing) {
      const m = r.m[r.m.map((x) => x.id).lastIndexOf(n.id)];
      const key = exact(m) !== null ? `L${m.lv}` : m.min !== null && m.min !== undefined ? `M${m.min}` : "none";
      groups.set(key, (groups.get(key) || 0) + 1);
    }
    const table = await page.$$eval("section[data-selected-narrator] tr[data-level-row]", (els) => els.map((tr) => [tr.dataset.levelRow, Number(tr.querySelector("td.num").textContent.replace(/[^\d]/g, ""))]));
    check(same(table.slice().sort(), [...groups.entries()].sort()) && Number(await page.$eval("#routes-count", (el) => el.dataset.count)) === containing.length,
      `the routes of ${n.name} are counted level by level (${table.map(([k, c]) => `${k === "none" ? "no level" : k.replace(/^L/, "level ").replace(/^M/, "at least level ")}: ${c}`).join(", ")}), never as one shortest path`);

    await page.click("#compare-levels");
    await settle(page);
    const picked = (new URLSearchParams(hashNow(page).split("?")[1] || "").get("cmp") || "").split(",").filter(Boolean);
    const sentence = await page.textContent(`#comparison li[data-differs="${n.id}"]`).catch(() => "");
    check(picked.length === Math.min(MAX_COMPARE, n.levels.length) && picked.every((k) => byKey.has(k))
      && n.levels.slice(0, MAX_COMPARE).every((l) => sentence.includes(`level ${l} in`)),
    "“Compare one route per level” puts a route of each level side by side and names the difference");
    await page.click("#comparison thead button");
    await settle(page);
    const left = (new URLSearchParams(hashNow(page).split("?")[1] || "").get("cmp") || "").split(",").filter(Boolean);
    await page.click('#comparison button[data-focus-key="cmp-clear"]');
    await settle(page);
    check(left.length === picked.length - 1 && await page.$("#comparison") === null && !/cmp=/.test(hashNow(page)), "a route can be taken out of the comparison, and the comparison cleared");

    const own = D.routes.filter((r) => r.m.some((m) => m.id === n.id && exact(m) === a.lv));
    await visit(page, hashOf("routes", { nar: n.id, lv: a.lv }));
    check(Number(await page.$eval("#routes-count", (el) => el.dataset.count)) === own.length && n.lv[String(a.lv)] === own.filter((r) => r.independent).length
      && /applied to .* own position/.test(await page.textContent("section[data-selected-narrator]")),
    `with ${n.name} selected, the level filter applies to this narrator's own position: ${own.length} routes at level ${a.lv}`);

    const four = D.routes.slice(0, MAX_COMPARE + 1).map((r) => r.key);
    if (four.length > MAX_COMPARE) {
      await visit(page, hashOf("routes", { cmp: four.join(",") }));
      check(await page.$$eval("#comparison thead th", (els) => els.length - 1) === MAX_COMPARE && /Only the first/.test(await page.textContent("#main .view-routes")),
        `a comparison holds at most ${MAX_COMPARE} routes and says so`);
    }
  } else skip("no narrator stands at two exact levels in this dataset: level-by-level panel not tested");

  check(errors.length === 0, `no error in the Routes view${since(errors, 0)}`);
  await context.close();
}

// ------------------------------------------------------------------ review queues
async function reviewView(browser, D) {
  const { context, page, errors } = await open(browser);
  const R = D.review;
  await visit(page, "#/review");
  const banner = await page.textContent("#blocking-banner");
  const buttons = await page.$$eval("button.queue-btn", (els) => els.map((b) => [b.dataset.queue, Number(b.querySelector(".queue-n").textContent.replace(/[^\d]/g, ""))]));
  const consistent = R.queues.every((q) => R.items.filter((it) => it.queue === q.id).length === q.count) && R.items.every((it) => R.queues.some((q) => q.id === it.queue));
  check(same(buttons, R.queues.map((q) => [q.id, q.count])) && consistent, `the review queues show the counts of the dataset (${R.queues.length} queues, ${R.items.length} items)`);
  const open_ = sum(R.queues.filter((q) => q.id !== "blocking").map((q) => q.count));
  check(R.blocking.length ? /blocking error/.test(banner) : /No blocking errors/.test(banner),
    R.blocking.length ? `the ${R.blocking.length} blocking errors are announced` : `unfinished research is visible (${open_} items to review) and does not block publication: no blocking error`);
  const guide = await page.evaluate(() => { const el = document.getElementById("guide-link"); const a = el && el.querySelector("a");
    return el ? { href: a ? a.getAttribute("href") : null, text: el.textContent } : null; });
  const blob = D.manifest.repository ? D.manifest.repository.blob_base : null;
  check(!!guide && (blob ? guide.href === `${blob}dashboard/docs/TABAQAT.md` : guide.text.includes("dashboard/docs/TABAQAT.md")),
    "the review view points to the contributor guide in the repository");

  const off = [];
  for (const q of R.queues) {
    await visit(page, hashOf("review", { queue: q.id }));
    const s = await page.evaluate(() => ({ count: Number(document.getElementById("review-count").dataset.count), items: document.querySelectorAll("article.review-item").length,
      current: (document.querySelector('button.queue-btn[aria-current="true"]') || { dataset: {} }).dataset.queue, empty: !!document.querySelector(".queue-body .empty") }));
    if (s.count !== q.count || s.items !== q.count || s.current !== q.id || (q.count === 0) !== s.empty) off.push(q.id);
  }
  check(!off.length, `every queue lists exactly its items${off.length ? ` (differs: ${off.join(", ")})` : ""}`);

  const unresolved = D.routes.flatMap((r) => r.m.filter((m) => m.k === "narrator" && !m.id).map((m) => m.n));
  const queue = R.queues.find((q) => q.id === "unresolved");
  if (queue) {
    await visit(page, "#/review?queue=unresolved");
    const file = await exported(page, '#main [data-export="json"]');
    const json = JSON.parse(file.text);
    const items = R.items.filter((it) => it.queue === "unresolved");
    await visit(page, "#/tabaqat");
    const block = await page.evaluate(() => ({ rows: [...document.querySelectorAll("#unresolved tbody tr")].map((tr) => tr.querySelector("td").textContent), head: document.querySelector("#unresolved h3").textContent }));
    check(json.count === queue.count && same(json.rows.map((r) => r.title), items.map((it) => it.title)) && file.name === `review-unresolved-${D.manifest.dataset_version}.json`
      && unresolved.length === D.tab.unresolved.length && D.tab.metrics.unresolved_mentions === unresolved.length
      && same(block.rows.slice().sort(), unresolved.slice().sort()) && block.head.includes(String(unresolved.length)),
    `the ${unresolved.length} unresolved mentions are kept as recorded, listed apart from the people, and exported as listed`);
  }

  await visit(page, "#/review?queue=files");
  const inv = await page.evaluate(() => { const tables = [...document.querySelectorAll(".queue-body .panel table")];
    return { head: (document.querySelector(".queue-body .panel h3") || {}).textContent || "", rows: tables.map((t) => t.querySelectorAll("tbody tr").length) }; });
  check(/What was read/.test(inv.head) && inv.rows[0] === R.collections.length && (!R.tables.length || inv.rows[1] === R.tables.length) && inv.rows[inv.rows.length - 1] === R.files.length,
    `the inventory lists what was read: ${R.collections.length} collections, ${R.tables.length} supplementary lists, ${R.files.length} files`);

  const busy = R.items.find((it) => it.ids.length && D.people.some((n) => n.id === it.ids[0]));
  if (busy) {
    const id = busy.ids[0];
    await visit(page, hashOf("review", { queue: busy.queue, q: id }));
    const f = await page.evaluate(() => ({ count: Number(document.getElementById("review-count").dataset.count), text: document.getElementById("review-count").textContent,
      ids: [...document.querySelectorAll("article.review-item")].map((el) => [...el.querySelectorAll("[data-narrator]")].map((b) => b.dataset.narrator)) }));
    const meta = R.queues.find((q) => q.id === busy.queue);
    check(f.count >= 1 && f.count <= meta.count && /match the filters/.test(f.text) && f.ids.some((list) => list.includes(id)),
      `with a filter active, a queue keeps the items that concern the matching narrator (${f.count} of ${meta.count} in “${meta.label}”)`);
  }
  check(errors.length === 0, `no error in the Review view${since(errors, 0)}`);
  await context.close();
}

// ------------------------------------------------------------------ narrator profiles (biography and criticism)
async function profilesView(browser, D) {
  const file = D.manifest.files.tabaqat_profiles;
  if (!file) { skip("the dataset holds no narrator profiles"); return; }
  const { profiles } = await getJSON(`${base}data/${file.path}`);
  const { context, page, errors } = await open(browser);
  const drawer = async (id) => {
    await visit(page, hashOf("narrators", { n: id }));
    await page.waitForFunction(() => document.querySelector("aside.drawer") && !document.querySelector("aside.drawer .loading"), null, { timeout: 15000 });
    return page.evaluate(() => { const d = document.querySelector("aside.drawer");
      return { text: d.textContent, entries: d.querySelectorAll("article.profile-entry").length, critics: [...d.querySelectorAll(".profile-entry-head > strong")].map((el) => el.textContent),
        links: [...d.querySelectorAll("article.profile-entry a[href]")].map((a) => a.getAttribute("href")), chips: [...d.querySelectorAll(".drawer-chips .chip, .drawer-chips .badge")].map((el) => el.textContent.trim()) }; });
  };
  const withEntries = D.tab.narrators.filter((n) => n.profile && profiles[n.id] && profiles[n.id].state === "content" && profiles[n.id].entries.length);
  const linked = /\[[^\]\n]+\]\((https:\/\/[^)\s]+)\)/;
  const researched = withEntries.find((n) => profiles[n.id].entries.some((e) => e.sources.some((x) => linked.test(x)))) || withEntries[0];
  if (researched) {
    const prof = profiles[researched.id];
    const d = await drawer(researched.id);
    const cited = prof.entries.flatMap((e) => e.sources).map((x) => linked.exec(x)).filter(Boolean).map((m) => m[1]);
    check(d.entries === prof.entries.length && same(d.critics, prof.entries.map((e) => e.critic || "No critic named")) && d.text.includes(prof.path)
      && /passes no judgement on the narrator/.test(d.text) && cited.every((url) => d.links.includes(url)) && !/\]\(https?:/.test(d.text),
    `${researched.name}: the ${prof.entries.length} entries of the profile are shown under their critics with their citations${cited.length ? ` (${cited.length} linked)` : ""}, as the repository's research and without a judgement`);
    const badge = d.chips.find((c) => c.startsWith("Ṭabaqa")) || "";
    check(researched.tabaqa === null ? !/^Ṭabaqa\s+\d+$/.test(badge) && badge !== "" : badge.replace(/\s+/g, " ") === `Ṭabaqa ${researched.tabaqa}`,
      `${researched.name}: the ṭabaqa shown beside the recorded criticism is the sourced one of the dataset (${researched.tabaqa === null ? "none assigned" : researched.tabaqa})`);
  } else skip("no narrator profile with entries in this dataset");

  const empty = D.tab.narrators.find((n) => n.profile && profiles[n.id] && (profiles[n.id].state !== "content" || !profiles[n.id].entries.length));
  if (empty) {
    const d = await drawer(empty.id);
    check(d.entries === 0 && /no research has been written in it yet/.test(d.text) && /nothing is implied by the absence/.test(d.text) && empty.research === "profile-empty",
      `${empty.name}: an empty profile is shown as awaiting research, and nothing is implied by it`);
  } else skip("no empty narrator profile in this dataset");

  const none = D.people.find((n) => !n.profile);
  if (none) {
    const d = await drawer(none.id);
    check(d.entries === 0 && /No profile has been opened for this narrator/.test(d.text) && none.research === "no-profile",
      `${none.name}: a narrator without a profile says so`);
  }

  // A second configured scheme: its statements stand under its own name and with its own
  // definitions, and never fill in for the scheme that the dashboard shows.
  const shown = D.tab.scheme ? D.tab.scheme.id : null;
  const others = new Map((D.tab.other_schemes || []).map((x) => [x.id, x]));
  const foreign = shown === null ? null
    : D.tab.narrators.find((n) => [...n.assertions, ...n.lookups].some((x) => x.scheme !== shown && others.has(x.scheme)));
  if (foreign) {
    await drawer(foreign.id);
    const got = await page.evaluate(() => { const d = document.querySelector("aside.drawer");
      return { cards: [...d.querySelectorAll(".evidence[data-scheme]")].map((el) => ({ scheme: el.dataset.scheme, tabaqa: el.dataset.tabaqa || null,
        block: el.closest(".other-scheme") ? el.closest(".other-scheme").dataset.scheme : null, head: el.querySelector(".evidence-head").textContent })),
      blocks: [...d.querySelectorAll(".other-scheme")].map((el) => ({ id: el.dataset.scheme, title: el.querySelector("h5").textContent })),
      badge: ([...d.querySelectorAll(".drawer-chips .badge")].map((el) => el.textContent.trim().replace(/\s+/g, " ")).find((c) => c.startsWith("Ṭabaqa")) || "") }; });
    const all = [...foreign.assertions, ...foreign.lookups];
    const perScheme = (list, id) => list.filter((x) => x.scheme === id).length;
    const ids = [...new Set(all.map((x) => x.scheme))];
    const labelOf = (c) => { const def = c.scheme === shown ? D.tab.scheme.tabaqat : (others.get(c.scheme).tabaqat || []);
      const row = def.find((t) => String(t.n) === c.tabaqa); return row ? row.label : null; };
    check(got.cards.length === all.length && ids.every((id) => perScheme(got.cards, id) === perScheme(all, id))
      && got.cards.every((c) => c.block === (c.scheme === shown ? null : c.scheme))
      && same(got.blocks.map((b) => b.id), ids.filter((id) => id !== shown).sort())
      && got.blocks.every((b) => b.title.includes(others.get(b.id).title))
      && got.cards.filter((c) => c.tabaqa !== null).every((c) => { const lab = labelOf(c); return lab === null ? !c.head.includes(" — ") : c.head.includes(lab); })
      && (foreign.tabaqa === null ? !/^Ṭabaqa \d+$/.test(got.badge) : got.badge === `Ṭabaqa ${foreign.tabaqa}`),
    `${foreign.name}: the statements of another scheme (${ids.filter((id) => id !== shown).map((id) => others.get(id).title).join(", ")}) stand under its own name with its own definitions, and the ṭabaqa shown stays the one of ${D.tab.scheme.title}`);
  } else skip("no statement of a second scheme in this dataset");
  check(errors.length === 0, `no error while reading profiles${since(errors, 0)}`);
  await context.close();
}

// ------------------------------------------------------------------ keyboard, structure, Arabic
async function keyboard(browser, D, E) {
  const { context, page, errors } = await open(browser);
  const start = hashOf("narrators", E.gen === null ? {} : { g: E.gen });

  await visit(page, start);
  await page.keyboard.press("Tab");
  const first = await page.evaluate(() => ({ cls: document.activeElement.className, top: document.activeElement.getBoundingClientRect().top }));
  await page.keyboard.press("Enter");
  await page.waitForTimeout(150);
  const after = await page.evaluate(() => ({ focus: document.activeElement.id, view: !!document.querySelector("#main .view-narrators"), warn: !!document.querySelector("#main .view > .note.warn") }));
  check(first.cls.includes("skip-link") && first.top >= 0 && after.focus === "main" && after.view && !after.warn && hashNow(page) === start,
    "the skip link is the keyboard's first stop, becomes visible, moves the focus to the content and leaves the view and its filters in place");

  await visit(page, "#/narrators");
  await page.focus('th[data-sort="records"]');
  await page.keyboard.press("Enter");
  await settle(page);
  const s1 = await page.evaluate(() => ({ sort: document.querySelector('th[data-sort="records"]').getAttribute("aria-sort"), focus: document.activeElement.dataset.sort || null, hash: location.hash }));
  await page.keyboard.press("Space");
  await settle(page);
  const s2 = await page.evaluate(() => ({ sort: document.querySelector('th[data-sort="records"]').getAttribute("aria-sort"), focus: document.activeElement.dataset.sort || null }));
  check(s1.sort === "descending" && s1.focus === "records" && /sort=records/.test(s1.hash) && s2.sort === "ascending" && s2.focus === "records",
    "a column header sorts with Enter or Space, announces the direction and keeps the keyboard focus");

  const g = E.gen === null ? null : String(E.gen);
  if (g !== null) {
    const expected = selection(D, { g }).narrators.length;
    await visit(page, "#/tabaqat");
    await page.focus(`section.gen[data-gen="${g}"] button.gen-head`);
    await page.keyboard.press("Enter");
    const row = () => page.evaluate((k) => { const b = document.querySelector(`section.gen[data-gen="${k}"] button.gen-head`);
      return { expanded: b.getAttribute("aria-expanded"), hidden: document.getElementById(b.getAttribute("aria-controls")).hidden, cards: document.querySelectorAll(`section.gen[data-gen="${k}"] .ncard`).length, hash: location.hash }; }, g);
    const opened = await row();
    await page.reload({ waitUntil: "load" });
    await settle(page);
    const kept = await row();
    check(opened.expanded === "true" && !opened.hidden && opened.cards === expected && opened.hash === `#/tabaqat?open=${g}` && kept.expanded === "true" && kept.cards === expected,
      `a generation row opens from the keyboard, shows its ${expected} narrators and stays open in the address`);

    await page.focus(`section.gen[data-gen="${g}"] .ncard`);
    const id = await page.evaluate(() => document.activeElement.dataset.narrator);
    await page.keyboard.press("Enter");
    await settle(page);
    await page.waitForSelector(`aside.drawer[data-drawer="${id}"]`, { timeout: 10000 });
    const inside = () => page.evaluate(() => { const d = document.querySelector("aside.drawer"); return !!d && d.contains(document.activeElement); });
    const dialog = await page.evaluate(() => { const d = document.querySelector("aside.drawer");
      return { role: d.getAttribute("role"), modal: d.getAttribute("aria-modal"), labelled: !!document.getElementById(d.getAttribute("aria-labelledby")),
        inert: ["topbar", "filterbar", "main", "footer"].every((x) => document.getElementById(x).inert) && document.querySelector(".skip-link").inert,
        focus: d.contains(document.activeElement) }; });
    let trapped = true;
    for (let i = 0; i < 30 && trapped; i += 1) { await page.keyboard.press("Tab"); trapped = await inside(); }
    for (let i = 0; i < 4 && trapped; i += 1) { await page.keyboard.press("Shift+Tab"); trapped = await inside(); }
    await page.keyboard.press("Escape");
    await settle(page);
    const closed = await page.evaluate(() => ({ drawer: !!document.querySelector("aside.drawer"), cls: document.activeElement.className, id: document.activeElement.dataset.narrator || null, inert: document.getElementById("main").inert }));
    check(dialog.role === "dialog" && dialog.modal === "true" && dialog.labelled && dialog.inert && dialog.focus && trapped
      && !closed.drawer && closed.id === id && closed.cls.includes("ncard") && !closed.inert,
    "a narrator card opens the profile as a dialog: the focus moves into it and stays there, the page behind is inert, and Escape returns the focus to the card");
  }

  // Structure and Arabic, in the states that show the most.
  const places = [["Ṭabaqāt, all rows open", "#/tabaqat?open=all"], ["Narrators", "#/narrators"], ["Review", "#/review?queue=classification"]];
  if (E.multi) {
    places.push(["Routes with a comparison", hashOf("routes", { rec: E.multi.a.route.nid, cmp: `${E.multi.a.route.key},${E.multi.b.route.key}` })]);
    places.push(["narrator profile", hashOf("narrators", { n: E.multi.n.id })]);
  }
  const findings = [];
  let arabicSeen = 0;
  for (const [name, hash] of places) {
    await visit(page, hash);
    if (/[?&]n=/.test(hash)) await page.waitForSelector("aside.drawer .drawer-section", { timeout: 10000 });
    const a = await page.evaluate(() => {
      const named = (el) => !!(el.textContent.trim() || el.getAttribute("aria-label") || el.getAttribute("title"));
      const labelled = (el) => !!(el.closest("label") || el.getAttribute("aria-label") || (el.id && document.querySelector(`label[for="${el.id}"]`)));
      const marked = [...document.querySelectorAll(".ar, .ar-inline, blockquote.quote")];
      const loose = [];
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const el = node.parentElement;
        if (!/[؀-ۿ]{2,}/.test(node.nodeValue) || !el || el.closest('[lang="ar"], script, style, noscript')) continue;
        loose.push(node.nodeValue.trim().slice(0, 50));
      }
      return {
        lang: document.documentElement.lang, h1: document.querySelectorAll("h1").length, main: !!document.querySelector("main#main"),
        nav: !!document.querySelector("nav[aria-label] a[aria-current=page]"),
        buttons: [...document.querySelectorAll("button")].filter((b) => !named(b)).length,
        controls: [...document.querySelectorAll("input, select, textarea")].filter((el) => !labelled(el)).length,
        tables: [...document.querySelectorAll("#main table")].filter((t) => !t.querySelector("caption")).length,
        headers: [...document.querySelectorAll("#main table thead th")].filter((th) => th.getAttribute("scope") !== "col").length,
        images: document.querySelectorAll("img:not([alt])").length,
        ids: (() => { const seen = new Set(), twice = new Set(); for (const el of document.querySelectorAll("[id]")) { if (seen.has(el.id)) twice.add(el.id); seen.add(el.id); } return [...twice]; })(),
        arabic: marked.length, unmarked: marked.filter((el) => el.getAttribute("lang") !== "ar" || el.getAttribute("dir") !== "rtl").length, loose,
      };
    });
    arabicSeen += a.arabic;
    const bad = [];
    if (a.lang !== "en" || a.h1 !== 1 || !a.main || !a.nav) bad.push("page structure");
    if (a.buttons) bad.push(`${a.buttons} buttons without a name`);
    if (a.controls) bad.push(`${a.controls} form controls without a label`);
    if (a.tables || a.headers) bad.push("a table without caption or column scopes");
    if (a.images) bad.push("an image without alt text");
    if (a.ids.length) bad.push(`duplicate ids: ${a.ids.slice(0, 3).join(", ")}`);
    if (a.unmarked) bad.push(`${a.unmarked} Arabic elements without lang/dir`);
    if (a.loose.length) bad.push(`${a.loose.length} Arabic texts outside an element marked as Arabic (e.g. “${a.loose[0]}”)`);
    if (bad.length) findings.push(`${name}: ${bad.join(", ")}`);
    if (/[?&]n=/.test(hash)) { await page.keyboard.press("Escape"); await settle(page); }
  }
  check(!findings.length && arabicSeen > 0,
    `one h1, landmarks, named buttons, labelled controls, captioned tables, and every Arabic text marked lang="ar" dir="rtl" (${arabicSeen} Arabic elements in ${places.length} states)${findings.length ? ` — ${findings.join(" | ")}` : ""}`);

  await visit(page, "#/tabaqat");
  const desktopBar = await page.evaluate(() => ({ toggle: getComputedStyle(document.getElementById("f-toggle")).display, fields: document.getElementById("f-q").offsetParent !== null }));
  const themes = [];
  for (let i = 0; i < 3; i += 1) {
    await page.click("#theme-toggle");
    themes.push(await page.evaluate(() => [document.documentElement.getAttribute("data-theme"), document.getElementById("theme-toggle").textContent, getComputedStyle(document.body).backgroundColor]));
  }
  await page.click("#theme-toggle");
  await page.click("#theme-toggle");
  await page.reload({ waitUntil: "load" });
  await settle(page);
  const persisted = await page.evaluate(() => document.documentElement.getAttribute("data-theme"));
  await page.click("#theme-toggle");
  check(desktopBar.toggle === "none" && desktopBar.fields && themes[0][0] === "light" && themes[1][0] === "dark" && themes[2][0] === null && themes[0][2] !== themes[1][2]
    && themes[0][1] === "Light" && themes[1][1] === "Dark" && themes[2][1] === "Auto" && persisted === "dark",
  "the theme button cycles light, dark and automatic, and the choice is remembered");

  check(errors.length === 0, `no error during keyboard use${since(errors, 0)}`);
  await context.close();
}

// ------------------------------------------------------------------ small screens
async function mobileControls(browser, D, E) {
  const { context, page, errors } = await open(browser, MOBILE);
  await visit(page, "#/narrators");
  const bar = () => page.evaluate(() => ({ toggle: getComputedStyle(document.getElementById("f-toggle")).display !== "none", expanded: document.getElementById("f-toggle").getAttribute("aria-expanded"),
    fields: document.getElementById("f-q").offsetParent !== null, count: document.getElementById("f-count").offsetParent !== null, focus: document.activeElement.id,
    label: document.getElementById("f-toggle").textContent }));
  const closed = await bar();
  await page.click("#f-toggle");
  const opened = await bar();
  let filtered = null;
  if (E.gen !== null) {
    await page.selectOption("#f-g", String(E.gen));
    await settle(page);
    filtered = { ...(await bar()), ...(await shown(page, "narrators")), overflow: await overflowOf(page, MOBILE) };
  }
  check(closed.toggle && closed.expanded === "false" && !closed.fields && closed.count && opened.expanded === "true" && opened.fields && opened.focus === "f-q"
    && (!filtered || (filtered.count === selection(D, { g: String(E.gen) }).narrators.length && /1 active/.test(filtered.label) && filtered.overflow <= 2)),
  "on a phone the filters fold behind one button that says how many are active; the count stays in view and the page does not scroll sideways");

  if (E.multi) {
    await visit(page, hashOf("narrators", { n: E.multi.n.id }));
    await page.waitForSelector("aside.drawer .drawer-section", { timeout: 10000 });
    const d = await page.evaluate(() => { const r = document.querySelector("aside.drawer").getBoundingClientRect(); const c = document.querySelector('aside.drawer [aria-label="Close profile"]').getBoundingClientRect();
      return { left: r.left, right: r.right, close: c.right <= window.innerWidth && c.top >= 0 && c.bottom <= window.innerHeight, inner: window.innerWidth }; });
    check(d.left >= -1 && d.right <= d.inner + 1 && d.close, "on a phone the profile fits the screen and its close button is in reach");
  }
  check(errors.length === 0, `no error on the small screen${since(errors, 0)}`);
  await context.close();
}

// ------------------------------------------------------------------ when the data is missing, old or newer
async function failureStates(browser, D, E) {
  {
    const { context, page } = await open(browser);
    await page.route("**/data/tabaqat.json*", (route) => route.abort());
    await page.goto(site, { waitUntil: "load" });
    const box = await page.waitForSelector("#load-error", { timeout: 20000 }).then(() => true).catch(() => false);
    const s = await page.evaluate(async () => ({ ready: await window.tabaqat.ready, text: (document.getElementById("load-error") || {}).textContent || "",
      fresh: document.getElementById("freshness").textContent, bar: document.getElementById("filterbar").hidden }));
    check(box && s.ready === false && /could not be/.test(s.text) && /generate the data first/.test(s.text) && /Dataset unavailable/.test(s.fresh) && s.bar,
      "a dataset that cannot be fetched is reported on the page with what to do, and nothing half-loaded is shown");
    await context.close();
  }
  {
    const { context, page } = await open(browser);
    await page.route("**/data/tabaqat_review.json*", (route) => route.fulfill({ status: 500, body: "error" }));
    await page.goto(`${site}#/review`, { waitUntil: "load" });
    const text = await page.waitForSelector("#load-error", { timeout: 20000 }).then((el) => el.textContent()).catch(() => "");
    check(/HTTP 500/.test(text), "a server error on a data file is named as such");
    await context.close();
  }
  {
    const { context, page } = await open(browser);
    const old = { ...D.manifest, files: { ...D.manifest.files } };
    delete old.files.tabaqat;
    delete old.files.tabaqat_review;
    await page.route("**/data/manifest.json*", (route) => route.fulfill({ json: old }));
    await page.goto(site, { waitUntil: "load" });
    const text = await page.waitForSelector("#load-error", { timeout: 20000 }).then((el) => el.textContent()).catch(() => "");
    check(/predates the Ṭabaqāt dashboard/.test(text), "a dataset generated before the Ṭabaqāt dashboard existed is recognised and explained");
    await context.close();
  }
  const profiled = (E.multi && E.multi.n.profile ? E.multi.n : null) || D.people.find((n) => n.profile);
  if (profiled && D.manifest.files.tabaqat_profiles) {
    const { context, page } = await open(browser);
    await page.route("**/data/tabaqat_profiles.json*", (route) => route.abort());
    await page.goto(`${site}${hashOf("narrators", { n: profiled.id })}`, { waitUntil: "load" });
    await settle(page);
    const text = await page.waitForSelector("aside.drawer .error-box", { timeout: 20000 }).then(() => page.textContent("aside.drawer")).catch(() => "");
    check(/The profile could not be loaded/.test(text) && text.includes("Identity (one person, one ID)") && await page.$("#narrators-table") !== null,
      "if only the profile texts fail to load, the profile says so and the rest of the page keeps working");
    await context.close();
  } else skip("no narrator profile in this dataset: failing profile file not tested");
  {
    const { context, page, errors } = await open(browser);
    // The page looks for a newer dataset when the reader returns to the tab after five minutes.
    await page.addInitScript(() => { const real = Date.now.bind(Date); window.__ahead = 0; Date.now = () => real() + window.__ahead; });
    let asked = 0, newer = false;
    await page.route("**/data/manifest.json*", (route) => {
      asked += 1;
      return newer ? route.fulfill({ json: { ...D.manifest, dataset_version: "0000000000000000" } }) : route.continue();
    });
    await visit(page, "#/narrators");
    const initial = asked;
    const returnToTab = async (minutes) => {
      await page.evaluate((ms) => { window.__ahead += ms; document.dispatchEvent(new Event("visibilitychange")); }, minutes * 60 * 1000);
      await page.waitForTimeout(600);
    };
    await returnToTab(1);
    const soon = asked - initial;
    await returnToTab(6);
    const unchanged = { asked: asked - initial, banner: await page.$("#update-banner") !== null };
    newer = true;
    await returnToTab(6);
    const banner = await page.waitForSelector("#update-banner", { timeout: 10000 }).then((el) => el.textContent()).catch(() => "");
    newer = false;
    await page.click("#update-banner button").catch(() => {});
    await page.waitForLoadState("load");
    await settle(page);
    check(soon === 0 && unchanged.asked === 1 && !unchanged.banner && /newer dataset has been published/.test(banner)
      && await page.$("#update-banner") === null && hashNow(page) === "#/narrators" && errors.length === 0,
    `a page left open notices a newer dataset when the reader returns to it, offers to load it and reloads in place${since(errors, 0)}`);
    await context.close();
  }
}

// ------------------------------------------------------------------ run
(async () => {
  if (shots) fs.mkdirSync(shots, { recursive: true });
  const D = await loadDataset();
  const E = examples(D);
  console.log(`Ṭabaqāt dashboard at ${site} · dataset ${D.manifest.dataset_version} · ${D.people.length} narrators, ${D.routes.length} routes`);
  const browser = await chromium.launch(process.env.PW_CHANNEL ? { channel: process.env.PW_CHANNEL } : {});
  const parts = [
    ["Nested site", () => nestedPaths(browser, D)],
    ["Views on a desktop screen", () => sections(browser, D, E, DESKTOP)],
    ["Views on a phone", () => sections(browser, D, E, MOBILE)],
    ["Links, reload and history", () => deepLinks(browser, D, E)],
    ["Filters, counts and exports", () => filtersAndExports(browser, D, E)],
    ["Routes and levels", () => routesView(browser, D, E)],
    ["Review queues", () => reviewView(browser, D)],
    ["Narrator profiles", () => profilesView(browser, D)],
    ["Keyboard, structure and Arabic", () => keyboard(browser, D, E)],
    ["Small screens", () => mobileControls(browser, D, E)],
    ["Missing, old and newer data", () => failureStates(browser, D, E)],
  ];
  try {
    for (const [name, run] of parts) {
      console.log(`\n${name}`);
      // One part that stops early must not hide the results of the others.
      try { await run(); } catch (err) { check(false, `${name}: stopped by ${String(err && err.message ? err.message : err).split("\n")[0]}`); }
    }
  } finally {
    await browser.close();
  }
  if (skipped) console.log(`\n${skipped} check(s) skipped: the dataset holds no example of the case.`);
  if (problems.length) { console.error(`\n${problems.length} browser check(s) failed`); process.exit(1); }
  console.log("\nAll Ṭabaqāt browser checks passed.");
})().catch((err) => { console.error(err); process.exit(1); });
