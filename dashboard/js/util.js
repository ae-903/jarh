// Shared helpers.  All user-visible text is inserted with textContent (never
// innerHTML), because narration text is untrusted input.

export function h(tag, attrs = {}, ...children) {
  if (attrs instanceof Node || typeof attrs === "string" || typeof attrs === "number" || Array.isArray(attrs)) {
    children.unshift(attrs);
    attrs = {};
  }
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "href") el.setAttribute("href", safeHref(v));
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  append(el, children);
  return el;
}

export function append(el, children) {
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

export function safeHref(url) {
  const s = String(url || "");
  if (s.startsWith("#") || s.startsWith("https://github.com/") || s.startsWith("./") || /^[a-z0-9_.\/-]+$/i.test(s)) return s;
  // A relative path with a query or a fragment ("../#/network").  No scheme can hide in it: the
  // part before the "?" or "#" holds no colon, and it does not start with "//".
  if (/^(?!\/\/)[a-z0-9_.\/-]+[?#][^\s"'<>]*$/i.test(s)) return s;
  if (s.startsWith("https://") && !/[\s"'<>]/.test(s)) return s;
  return "#";
}

export const fmt = (n, digits = 0) => {
  if (n === null || n === undefined || Number.isNaN(n)) return "—";
  return Number(n).toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: 0 });
};
export const pct = (n) => (n === null || n === undefined ? "—" : `${fmt(n, 1)}%`);

export function arabic(text, cls = "") {
  if (!text) return null;
  return h("span", { class: `ar ${cls}`.trim(), lang: "ar", dir: "rtl" }, text);
}

export function chip(text, kind = "") {
  return h("span", { class: `chip ${kind}`.trim() }, text);
}

export function debounce(fn, ms = 200) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}

export function normalise(s) {
  // Search normalisation: case-, diacritic- and apostrophe-insensitive; Arabic without vowels.
  return String(s || "")
    .normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/[ʿʾ'’‘`]/g, "")
    .replace(/[ً-ٰٟـ]/g, "")
    .replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه")
    .toLowerCase();
}

export function download(filename, content, type = "text/plain;charset=utf-8") {
  const blob = content instanceof Blob ? content : new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  // The link only carries the download: it is kept out of sight and out of the keyboard's way.
  const a = h("a", { href: "#", download: filename, tabindex: "-1", "aria-hidden": "true", style: { display: "none" } });
  a.href = url;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 1000);
}

export function toCSV(rows, columns) {
  const esc = (v) => {
    if (v === null || v === undefined) return "";
    const s = Array.isArray(v) ? v.join("; ") : typeof v === "object" ? JSON.stringify(v) : String(v);
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const head = columns.map((c) => esc(c.label || c.key)).join(",");
  const body = rows.map((r) => columns.map((c) => esc(c.csv ? c.csv(r) : r[c.key])).join(","));
  return "﻿" + [head, ...body].join("\r\n");
}

export function downloadCSV(filename, rows, columns) {
  download(filename, toCSV(rows, columns), "text/csv;charset=utf-8");
}

export function downloadJSON(filename, obj) {
  download(filename, JSON.stringify(obj, null, 2), "application/json");
}

let toastTimer;
export function toast(message) {
  let el = document.querySelector(".toast");
  if (!el) { el = h("div", { class: "toast", role: "status" }); document.body.appendChild(el); }
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2600);
}

export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); toast("Copied to clipboard"); }
  catch { toast("Copy failed — select the text and copy it manually"); }
}

// ------------------------------------------------------------------ tooltips
let tipEl;
function showTip(target) {
  const label = target.getAttribute("data-tip-title");
  const body = target.getAttribute("data-tip");
  const formula = target.getAttribute("data-tip-formula");
  if (!body) return;
  if (!tipEl) { tipEl = h("div", { class: "tooltip", role: "tooltip", id: "tooltip" }); document.body.appendChild(tipEl); }
  clear(tipEl);
  if (label) tipEl.appendChild(h("strong", {}, label));
  if (label) tipEl.appendChild(h("br"));
  tipEl.appendChild(document.createTextNode(body));
  if (formula) tipEl.appendChild(h("div", { class: "formula" }, formula));
  tipEl.hidden = false;
  const r = target.getBoundingClientRect();
  const tw = tipEl.offsetWidth, th = tipEl.offsetHeight;
  let left = Math.min(Math.max(8, r.left + r.width / 2 - tw / 2), window.innerWidth - tw - 8);
  let top = r.bottom + 8;
  if (top + th > window.innerHeight - 8) top = Math.max(8, r.top - th - 8);
  tipEl.style.left = `${left}px`;
  tipEl.style.top = `${top}px`;
}
function hideTip() { if (tipEl) tipEl.hidden = true; }
export function installTooltips() {
  document.addEventListener("mouseover", (e) => { const t = e.target.closest("[data-tip]"); if (t) showTip(t); });
  document.addEventListener("mouseout", (e) => { if (e.target.closest("[data-tip]")) hideTip(); });
  document.addEventListener("focusin", (e) => { const t = e.target.closest("[data-tip]"); if (t) showTip(t); });
  document.addEventListener("focusout", hideTip);
  document.addEventListener("click", (e) => { const t = e.target.closest("button.info[data-tip]"); if (t) { e.preventDefault(); e.stopPropagation(); showTip(t); } }, true);
  window.addEventListener("scroll", hideTip, { passive: true });
}

export function infoButton(def) {
  if (!def) return null;
  return h("button", {
    type: "button", class: "info", "aria-label": `About: ${def.label || ""}. ${def.description || ""}`,
    "data-tip-title": def.label || "", "data-tip": def.description || "", "data-tip-formula": def.formula || null,
  }, "i");
}

export function loading(text = "Loading…") {
  return h("div", { class: "loading" }, h("span", { class: "spinner", "aria-hidden": "true" }), h("span", {}, text));
}

export function emptyState(text) {
  return h("div", { class: "empty" }, text);
}

export function select(options, value, onChange, attrs = {}) {
  const el = h("select", attrs, options.map((o) => h("option", { value: o.value, selected: String(o.value) === String(value) }, o.label)));
  el.addEventListener("change", () => onChange(el.value));
  return el;
}

export function searchInput(placeholder, onInput, value = "") {
  const el = h("input", { type: "search", placeholder, value, "aria-label": placeholder });
  el.addEventListener("input", debounce(() => onInput(el.value), 160));
  return el;
}

export function segmented(options, value, onChange, label) {
  const wrap = h("div", { class: "seg", role: "group", "aria-label": label || "" });
  const set = (v) => wrap.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.value === v)));
  for (const o of options) {
    wrap.appendChild(h("button", { type: "button", "data-value": o.value, "aria-pressed": String(o.value === value), title: o.title || null,
      onclick: () => { set(o.value); onChange(o.value); } }, o.label));
  }
  return wrap;
}

export function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export function palette() {
  return ["--c1", "--c2", "--c3", "--c4", "--c5", "--c6", "--c7", "--c8"].map(cssVar);
}

export function uniq(arr) { return [...new Set(arr)]; }

export function countBy(arr, fn) {
  const m = new Map();
  for (const x of arr) { const k = fn(x); m.set(k, (m.get(k) || 0) + 1); }
  return m;
}
