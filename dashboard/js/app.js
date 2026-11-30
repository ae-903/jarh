// Bootstrap, routing and global controls.
import { h, clear, installTooltips, loading, fmt } from "./util.js";
import { state, loadManifest, setStandard } from "./store.js";
import { destroyCharts } from "./charts.js";
import { closeDrawer } from "./common.js";

const VIEWS = {
  overview: () => import("./views/overview.js"),
  unique: () => import("./views/unique.js"),
  network: () => import("./views/network.js"),
  chains: () => import("./views/chains.js"),
  narrations: () => import("./views/narrations.js"),
  narrators: () => import("./views/narrators.js"),
  sources: () => import("./views/sources.js"),
  statistics: () => import("./views/statistics.js"),
  audit: () => import("./views/audit.js"),
};

const main = document.getElementById("main");
let renderToken = 0;
let currentCleanup = null;

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [view, query] = raw.split("?");
  return { view: VIEWS[view] ? view : "overview", params: Object.fromEntries(new URLSearchParams(query || "")) };
}

async function route() {
  const { view, params } = parseHash();
  state.view = view;
  state.params = params;
  document.querySelectorAll("#nav a").forEach((a) => {
    if (a.dataset.view === view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  const token = ++renderToken;
  if (currentCleanup) { try { currentCleanup(); } catch { /* ignore */ } currentCleanup = null; }
  destroyCharts();
  closeDrawer();
  clear(main).appendChild(loading("Loading section…"));
  try {
    const mod = await VIEWS[view]();
    if (token !== renderToken) return;
    const container = h("div", { class: `view view-${view}` });
    const cleanup = await mod.render(container, params);
    if (token !== renderToken) { if (typeof cleanup === "function") cleanup(); return; }
    clear(main).appendChild(container);
    currentCleanup = typeof cleanup === "function" ? cleanup : null;
    const title = document.querySelector(`#nav a[data-view="${view}"]`)?.textContent || "Overview";
    document.title = `${title} · Isnād Research Dashboard`;
  } catch (err) {
    if (token !== renderToken) return;
    console.error(err);
    clear(main).appendChild(h("div", { class: "error-box", role: "alert" },
      h("strong", {}, "This section could not be displayed. "), String(err && err.message ? err.message : err)));
  }
}

function renderFreshness(m) {
  const el = document.getElementById("freshness");
  clear(el);
  const gen = new Date(m.generated_at);
  const genText = Number.isNaN(gen.getTime()) ? m.generated_at
    : `${gen.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" })} UTC`;
  const ageH = (Date.now() - gen.getTime()) / 3.6e6;
  const age = ageH < 1 ? "less than an hour ago" : ageH < 48 ? `${Math.round(ageH)} hours ago` : `${Math.round(ageH / 24)} days ago`;
  const commit = m.commit?.sha
    ? (m.commit.url ? h("a", { href: m.commit.url, target: "_blank", rel: "noopener noreferrer" }, m.commit.short) : m.commit.short)
    : "working copy";
  el.append(
    h("span", {}, "Dataset generated ", h("strong", {}, genText), ` (${age})`),
    h("span", {}, "from commit ", commit),
    m.repository?.url ? h("span", {}, "repository ", h("a", { href: m.repository.url, target: "_blank", rel: "noopener noreferrer" }, m.repository.slug)) : null,
    h("span", {}, `methodology v${m.methodology_version}`),
    h("span", {}, `${fmt(m.counts.records_parsed)} of ${fmt(m.counts.narration_files)} narration files parsed`),
    h("span", {}, `${fmt(m.counts.occurrences_counted)} isnād occurrences`),
    h("span", { title: "Your browser's current time (not the dataset time)" }, `viewed ${new Date().toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })} (your time)`));
  const footer = document.getElementById("footer");
  footer.append(" ", h("span", {}, `Dataset version ${m.dataset_version}.`));
}

function setupControls() {
  const toggle = document.getElementById("standard-toggle");
  const sync = () => toggle.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.value === state.standard)));
  sync();
  toggle.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-value]");
    if (!b || b.dataset.value === state.standard) return;
    setStandard(b.dataset.value);
    sync();
    route();
  });
  const themeBtn = document.getElementById("theme-toggle");
  const label = () => {
    const t = document.documentElement.getAttribute("data-theme");
    themeBtn.textContent = t === "dark" ? "Dark" : t === "light" ? "Light" : "Auto";
    themeBtn.title = "Colour theme: click to cycle Auto → Light → Dark";
  };
  label();
  themeBtn.addEventListener("click", () => {
    const t = document.documentElement.getAttribute("data-theme");
    const next = t === null ? "light" : t === "light" ? "dark" : null;
    if (next) document.documentElement.setAttribute("data-theme", next); else document.documentElement.removeAttribute("data-theme");
    try { if (next) localStorage.setItem("jarh-dashboard-theme", next); else localStorage.removeItem("jarh-dashboard-theme"); } catch { /* ignore */ }
    label();
    route();
  });
}

async function start() {
  installTooltips();
  setupControls();
  try {
    const m = await loadManifest();
    renderFreshness(m);
  } catch (err) {
    clear(main).appendChild(h("div", { class: "error-box", role: "alert" },
      h("strong", {}, "The dashboard data could not be loaded. "),
      "The dataset is produced by the build (dashboard/scripts/generate_dashboard_data.py). ",
      "If you are running the dashboard locally, generate the data first and serve the folder over HTTP. ",
      h("div", { class: "small", style: { marginTop: "6px" } }, String(err.message || err))));
    document.getElementById("freshness").textContent = "Dataset unavailable";
    return;
  }
  window.addEventListener("hashchange", route);
  route();
}

start();
