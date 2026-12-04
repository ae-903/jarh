// The filter bar: one row of single-choice controls above everything it scopes.
import { h, clear, debounce, fmt, copyText } from "../../js/util.js";
import { db, sourceTitle, STATE_SHORT, STATE_ORDER, RESEARCH_ORDER, stateLabel, researchLabel, annLabel } from "./data.js";
import { parse, update, go, FILTER_KEYS } from "./state.js";
import { put } from "./ui.js";

let els = null;

export function mountFilterBar(root) {
  const t = db.tab, m = t.metrics;
  const field = (label, control, cls = "") => h("label", { class: `field ${cls}`.trim() }, h("span", {}, label), control);
  const choice = (key, options) => {
    const el = h("select", { id: `f-${key}`, "data-filter": key }, options.map((o) => h("option", { value: o.value }, o.label)));
    el.addEventListener("change", () => update({ [key]: el.value }));
    return el;
  };

  const q = h("input", { type: "search", id: "f-q", "data-filter": "q", placeholder: "Name, Arabic, alias or ID",
    autocomplete: "off", spellcheck: "false", enterkeyhint: "search" });
  // Typing rewrites the current history entry instead of adding one per keystroke.
  q.addEventListener("input", debounce(() => update({ q: q.value.trim() }, { replace: true }), 180));

  const g = choice("g", [
    { value: "", label: "All generations" },
    ...(t.scheme ? t.scheme.tabaqat.map((x) => ({ value: String(x.n), label: `${x.n} · ${x.label} (${x.narrators})` })) : []),
    { value: "u", label: `No assigned ṭabaqa (${m.narrators - m.assigned})` },
  ]);
  const lv = choice("lv", [
    { value: "", label: "All levels" },
    ...Array.from({ length: m.max_level + 1 }, (_, i) => ({ value: String(i), label: i === 0 && t.anchor ? `Level 0 (${t.anchor.short})` : `Level ${i}` })),
  ]);
  const src = choice("src", [
    { value: "", label: "All sources" },
    ...t.sources.slice().sort((a, b) => a.title.localeCompare(b.title)).map((s) => ({ value: s.id, label: `${s.title} (${s.id})` })),
  ]);
  const ann = choice("ann", [
    { value: "", label: "All" },
    ...Object.keys(t.annotation_types).map((k) => ({ value: k, label: `${annLabel(k)} (${m.annotations[k] || 0})` })),
    { value: "any", label: "Any annotation" },
    { value: "none", label: "No annotation" },
  ]);
  const st = choice("st", [
    { value: "", label: "All states" },
    ...STATE_ORDER().filter((s) => m.states[s]).map((s) => ({ value: s, label: `${STATE_SHORT[s] || s} (${m.states[s]})` })),
  ]);
  const research = new Map();
  for (const n of db.population) research.set(n.research, (research.get(n.research) || 0) + 1);
  const rs = choice("rs", [
    { value: "", label: "All" },
    ...RESEARCH_ORDER.filter((r) => t.labels.research[r]).map((r) => ({ value: r, label: `${researchLabel(r)} (${research.get(r) || 0})` })),
  ]);

  const clearBtn = h("button", { type: "button", class: "btn small", id: "f-clear", onclick: () => {
    const { view, params } = parse();
    const next = { ...params };
    for (const k of FILTER_KEYS) delete next[k];
    q.value = "";
    go(view, next);
  } }, "Clear filters");
  const copyBtn = h("button", { type: "button", class: "btn small", id: "f-copy", title: "Copy a link to this view with its filters",
    onclick: () => copyText(location.href) }, "Copy link");

  const count = h("span", { class: "filter-count", id: "f-count", role: "status", "aria-live": "polite" });
  const chips = h("span", { class: "filter-chips", id: "f-chips" });
  const note = h("span", { class: "filter-note muted", id: "f-note" });

  // On a narrow screen the controls fold away behind one button, so that the content is not
  // pushed off the first screen; the count and the active filters stay visible.
  const toggle = h("button", { type: "button", class: "btn small filter-toggle", id: "f-toggle", "aria-expanded": "false", "aria-controls": "filter-fields" }, "Filters");
  const bar = h("section", { class: "filterbar", "aria-label": "Filters" });
  toggle.addEventListener("click", () => {
    const open = !bar.classList.contains("open");
    bar.classList.toggle("open", open);
    toggle.setAttribute("aria-expanded", String(open));
    if (open) q.focus();
  });
  put(bar,
    toggle,
    h("div", { class: "filter-row", id: "filter-fields" },
      field("Narrator", q, "search"),
      field("Ṭabaqa (generation)", g),
      field("Transmission level", lv),
      field("Source collection", src),
      field("Annotation", ann),
      field("Classification", st),
      field("Research status", rs),
      h("div", { class: "filter-actions" }, clearBtn, copyBtn)),
    h("div", { class: "filter-status" }, count, chips, note));
  clear(root).appendChild(bar);
  root.hidden = false;
  els = { q, g, lv, src, ann, st, rs, clearBtn, count, chips, note, toggle };
}

function chipText(key, f) {
  switch (key) {
    case "q": return `Narrator: “${f.q}”`;
    case "g": return f.g === "u" ? "No assigned ṭabaqa" : `Ṭabaqa ${f.g}`;
    case "lv": return `Level ${f.lv}`;
    case "src": return `Source: ${sourceTitle(f.src)}`;
    case "ann": return f.ann === "any" ? "Any annotation" : f.ann === "none" ? "No annotation" : `Annotation: ${annLabel(f.ann)}`;
    case "st": return `Classification: ${STATE_SHORT[f.st] || stateLabel(f.st)}`;
    case "rs": return `Research: ${researchLabel(f.rs)}`;
    default: return key;
  }
}

export function syncFilterBar(f, sl) {
  if (!els) return;
  const m = db.tab.metrics;
  for (const k of ["g", "lv", "src", "ann", "st", "rs"]) els[k].value = f[k] === undefined ? "" : String(f[k]);
  // Leave the search box alone while the reader is typing in it.
  if (document.activeElement !== els.q) els.q.value = f.q || "";
  els.clearBtn.disabled = !f.active.length;
  els.toggle.textContent = f.active.length ? `Filters (${f.active.length} active)` : "Filters";
  els.count.textContent = f.active.length
    ? `Showing ${fmt(sl.narrators.length)} of ${fmt(m.narrators)} narrators · ${fmt(sl.routes.length)} of ${fmt(m.routes)} routes`
    : `${fmt(m.narrators)} narrators · ${fmt(m.routes)} routes · no filter active`;
  clear(els.chips);
  for (const key of f.active) {
    els.chips.appendChild(h("span", { class: "chip filter-chip" }, chipText(key, f),
      h("button", { type: "button", "aria-label": `Remove filter: ${chipText(key, f)}`, "data-remove-filter": key,
        onclick: () => { if (key === "q") els.q.value = ""; update({ [key]: null }); } }, "×")));
  }
  els.note.textContent = f.ignored.length ? `Ignored (not a value of this dataset): ${f.ignored.join(", ")}` : "";
}
