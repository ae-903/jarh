// Bootstrap, routing and the page shell of the Ṭabaqāt dashboard.
import { h, append, clear, installTooltips, loading, fmt } from "../../js/util.js";
import { VIEWS, parse, build, carry, viewParams } from "./state.js";
import { db, loadCore, fetchManifest, readFilters, slice, SUPPORTED_SCHEMA } from "./data.js";
import { mountFilterBar, syncFilterBar } from "./filters.js";
import { syncDrawer } from "./drawer.js";

const MODULES = {
  tabaqat: () => import("./views/tabaqat.js"),
  narrators: () => import("./views/narrators.js"),
  routes: () => import("./views/routes.js"),
  review: () => import("./views/review.js"),
};
const TITLES = { tabaqat: "Ṭabaqāt", narrators: "Narrators", routes: "Routes", review: "Review" };
const RECHECK_AFTER_MS = 5 * 60 * 1000;

const main = document.getElementById("main");
let token = 0;
let lastKey = null;
let lastView = null;
let cleanup = null;
let rendered = 0;
let settledFor = null;         // the address whose view and profile drawer are on screen
let lastCheck = Date.now();

const omit = (obj, key) => { const out = { ...obj }; delete out[key]; return out; };

function syncNav(view, params) {
  for (const a of document.querySelectorAll("#nav a")) {
    a.setAttribute("href", build(a.dataset.view, a.dataset.view === view ? omit(viewParams(view, params), "n") : carry(params)));
    if (a.dataset.view === view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
}

async function onState() {
  const address = location.hash;
  const { view, params, unknown } = parse();
  const f = readFilters(params);
  const sl = slice(f);
  syncNav(view, params);
  syncFilterBar(f, sl);
  const key = build(view, omit(params, "n"));
  if (key !== lastKey) {
    lastKey = key;
    await renderView(view, params, f, sl, unknown);
  }
  try { syncDrawer(params.n || null); } catch (err) { console.error(err); }
  settledFor = address;
}

// The view has changed the address itself (a row opened, for instance): nothing to render again.
function onUrl() {
  const { view, params } = parse();
  lastKey = build(view, omit(params, "n"));
  syncNav(view, params);
  settledFor = location.hash;
}

async function renderView(view, params, f, sl, unknown) {
  const mine = ++token;
  const focusKey = document.activeElement && main.contains(document.activeElement) ? document.activeElement.getAttribute("data-focus-key") : null;
  if (cleanup) { try { cleanup(); } catch { /* ignore */ } cleanup = null; }
  const changedView = view !== lastView;
  if (changedView) clear(main).appendChild(loading("Loading the view…"));
  try {
    const mod = await MODULES[view]();
    if (mine !== token) return;
    const container = h("div", { class: `view view-${view}`, "data-view": view });
    if (unknown) container.appendChild(h("div", { class: "note warn" }, `There is no view called “${unknown}”; the Ṭabaqāt view is shown instead.`));
    const result = await mod.render(container, { params, f, sl });
    if (mine !== token) { if (typeof result === "function") result(); return; }
    clear(main).appendChild(container);
    cleanup = typeof result === "function" ? result : null;
    document.title = `${TITLES[view]} · Ṭabaqāt Dashboard`;
    if (changedView && lastView !== null) window.scrollTo(0, 0);
    lastView = view;
    if (focusKey) {
      const again = [...main.querySelectorAll("[data-focus-key]")].find((el) => el.getAttribute("data-focus-key") === focusKey);
      if (again) again.focus({ preventScroll: false });
    }
  } catch (err) {
    if (mine !== token) return;
    console.error(err);
    clear(main).appendChild(h("div", { class: "error-box", role: "alert" },
      h("strong", {}, "This view could not be displayed. "), String(err && err.message ? err.message : err)));
  } finally {
    if (mine === token) { rendered += 1; main.setAttribute("data-rendered", String(rendered)); }
  }
}

function renderFreshness() {
  const m = db.manifest, t = db.tab.metrics;
  const el = clear(document.getElementById("freshness"));
  const gen = new Date(m.generated_at);
  const genText = Number.isNaN(gen.getTime()) ? m.generated_at
    : `${gen.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" })} UTC`;
  const ageH = (Date.now() - gen.getTime()) / 3.6e6;
  const age = Number.isNaN(ageH) ? "" : ageH < 1 ? " (less than an hour ago)" : ageH < 48 ? ` (${Math.round(ageH)} hours ago)` : ` (${Math.round(ageH / 24)} days ago)`;
  const commit = m.commit && m.commit.sha
    ? (m.commit.url ? h("a", { href: m.commit.url, target: "_blank", rel: "noopener noreferrer" }, m.commit.short) : m.commit.short)
    : "a working copy";
  append(el, [
    h("span", {}, "Dataset generated ", h("strong", {}, genText), age),
    h("span", {}, "from commit ", commit),
    m.repository && m.repository.url ? h("span", {}, "repository ", h("a", { href: m.repository.url, target: "_blank", rel: "noopener noreferrer" }, m.repository.slug)) : null,
    h("span", { class: "fresh-extra" }, `${fmt(t.narrators)} narrators · ${fmt(t.records)} records · ${fmt(t.routes)} routes`),
    h("span", { class: "fresh-extra", id: "dataset-version" }, `dataset ${m.dataset_version}`)]);
  document.getElementById("footer").append(" ", h("span", {}, `Dataset version ${m.dataset_version}.`));
}

// "Skip to content" moves the keyboard focus to the content.  The address is left alone: the hash
// holds the view and its filters, and following the link's own #main would replace them.
function setupSkipLink() {
  const link = document.querySelector(".skip-link");
  if (!link) return;
  link.addEventListener("click", (e) => {
    e.preventDefault();
    main.focus();
    main.scrollIntoView({ block: "start" });
  });
}

function setupTheme() {
  const btn = document.getElementById("theme-toggle");
  const label = () => {
    const t = document.documentElement.getAttribute("data-theme");
    btn.textContent = t === "dark" ? "Dark" : t === "light" ? "Light" : "Auto";
    btn.title = "Colour theme: click to cycle Auto → Light → Dark";
  };
  label();
  btn.addEventListener("click", () => {
    const t = document.documentElement.getAttribute("data-theme");
    const next = t === null ? "light" : t === "light" ? "dark" : null;
    if (next) document.documentElement.setAttribute("data-theme", next); else document.documentElement.removeAttribute("data-theme");
    try { if (next) localStorage.setItem("jarh-dashboard-theme", next); else localStorage.removeItem("jarh-dashboard-theme"); } catch { /* ignore */ }
    label();
  });
}

// The site is rebuilt whenever the repository changes.  A page left open learns of it when the
// reader comes back to the tab, and offers to load the new dataset.
function watchForUpdates() {
  document.addEventListener("visibilitychange", async () => {
    if (document.visibilityState !== "visible" || Date.now() - lastCheck < RECHECK_AFTER_MS) return;
    lastCheck = Date.now();
    try {
      const latest = await fetchManifest();
      if (latest.dataset_version === db.manifest.dataset_version || document.getElementById("update-banner")) return;
      document.getElementById("topbar").after(h("div", { class: "update-banner", id: "update-banner", role: "status" },
        "The repository has changed and a newer dataset has been published. ",
        h("button", { type: "button", class: "btn small primary", onclick: () => location.reload() }, "Load it")));
    } catch { /* offline or mid-deployment: try again next time */ }
  });
}

async function start() {
  installTooltips();
  setupTheme();
  setupSkipLink();
  let ready;
  window.tabaqat = { ready: new Promise((resolve) => { ready = resolve; }) };
  try {
    await loadCore();
  } catch (err) {
    console.error(err);
    clear(main).appendChild(h("div", { class: "error-box", role: "alert", id: "load-error" },
      h("strong", {}, "The Ṭabaqāt data could not be loaded. "), String(err && err.message ? err.message : err),
      h("div", { class: "small", style: { marginTop: "6px" } },
        "The dataset is produced by the build (dashboard/scripts/generate_dashboard_data.py). If you are running the dashboard locally, generate the data first and serve the dashboard folder over HTTP.")));
    document.getElementById("freshness").textContent = "Dataset unavailable";
    ready(false);
    return;
  }
  renderFreshness();
  if (db.tab.schema > SUPPORTED_SCHEMA) {
    document.getElementById("topbar").after(h("div", { class: "update-banner", role: "status" },
      `This page was built for dataset format ${SUPPORTED_SCHEMA}; the published data uses format ${db.tab.schema}. Reload the page to fetch the matching version.`));
  }
  mountFilterBar(document.getElementById("filterbar"));
  window.addEventListener("hashchange", onState);
  window.addEventListener("tabaqat:state", onState);
  window.addEventListener("tabaqat:url", onUrl);
  watchForUpdates();
  try { await onState(); } catch (err) { console.error(err); }
  // A small handle for the browser tests and for the curious.
  Object.assign(window.tabaqat, {
    db, views: VIEWS,
    state: () => parse(),
    counts: () => { const { params } = parse(); const sl = slice(readFilters(params)); return { narrators: sl.narrators.length, routes: sl.routes.length, unresolved: sl.unresolved.length }; },
    narratorIds: () => { const { params } = parse(); return slice(readFilters(params)).narrators.map((n) => n.id); },
    rendered: () => rendered,
    // True once the view and the profile drawer of the current address are on screen.
    settled: () => settledFor === location.hash,
  });
  ready(true);
}

start();
