// Shared pieces of the Ṭabaqāt dashboard: badges, cards, links, exports.
//
// Two numbers are never allowed to look alike:
//   Ṭabaqa – the narrator's generation in the named scheme (a property of the person);
//   Level  – the number of steps from ʿĀʾisha in one recorded route (a property of the route).
// Each is always written with its own word next to it.  Neither is coloured by value: a
// generation says nothing about reliability.
import { h, append, arabic, fmt, downloadCSV, downloadJSON, copyText } from "../../js/util.js";
import { db, nameOf, sourceTitle, STATE_SHORT, RESEARCH_SHORT, stateLabel, researchLabel, annLabel, fileUrl,
         listWords, exactLevel, label } from "./data.js";
import { openNarrator } from "./state.js";

// ------------------------------------------------------------------ text
// Append children, skipping null / false (the DOM's own append() would print them as text).
export function put(el, ...children) {
  return append(el, children);
}

// English prose that contains Arabic: every run of Arabic — a «…» quotation, or Arabic words joined
// by spaces, digits and light punctuation — is marked as Arabic and set right-to-left in the Arabic face.
const AR = "\\u0600-\\u06FF\\u0750-\\u077F\\u08A0-\\u08FF\\uFB50-\\uFDFF\\uFE70-\\uFEFF";
const ARABIC_RUN = new RegExp(`(«[^»]*»|[${AR}]+(?:[\\s\\d.:()\\[\\]/–—-]*[${AR}]+)*)`);
const HAS_ARABIC = new RegExp(`[${AR}]`);

export function mixed(text) {
  // split() with one capturing group alternates: prose, run, prose, run, …
  return String(text || "").split(ARABIC_RUN).map((part, i) => (
    i % 2 && HAS_ARABIC.test(part) ? h("span", { class: "ar-inline", lang: "ar", dir: "rtl" }, part) : part)).filter((part) => part !== "");
}

export function extLink(url, text, attrs = {}) {
  if (!url) return null;
  return h("a", { href: url, target: "_blank", rel: "noopener noreferrer", class: "ext", ...attrs }, text,
    h("span", { "aria-hidden": "true" }, " ↗"), h("span", { class: "sr-only" }, " (opens in a new tab)"));
}

export function fileLink(path, line, text) {
  if (!path) return null;
  const label = text || `${path}${line ? `, line ${line}` : ""}`;
  const url = fileUrl(path, line);
  return url ? extLink(url, label, { class: "ext mono small" }) : h("code", { class: "small" }, label);
}

export function quote(text, cls = "") {
  return h("blockquote", { class: `quote ${cls}`.trim(), lang: "ar", dir: "rtl" }, text);
}

export function plural(n, one, many) {
  return `${fmt(n)} ${n === 1 ? one : (many || `${one}s`)}`;
}

// ------------------------------------------------------------------ classification
// A narrator's statements in the scheme the dashboard shows.  Statements of another configured
// scheme stay on the narrator's row and are shown on the profile under that scheme's own name;
// they never stand in for a statement of this one.
export const inShownScheme = (items) => items.filter((x) => !db.scheme || x.scheme === db.scheme.id);

export function chosenAssertion(n) {
  const own = inShownScheme(n.assertions);
  for (const status of ["accepted", "disputed", "proposed"]) {
    const hit = own.find((a) => a.status === status);
    if (hit) return hit;
  }
  return null;
}

export function openValues(n) {
  // Generations that are on the table but not accepted (proposed, or the readings of a disputed entry).
  const status = n.state === "disputed" ? "disputed" : n.state === "proposed" ? "proposed" : null;
  if (!status) return [];
  return [...new Set(inShownScheme(n.assertions).filter((a) => a.status === status).map((a) => a.tabaqa))];
}

export function tabaqaText(n) {
  if (n.tabaqa !== null) return String(n.tabaqa);
  const open = openValues(n);
  if (open.length) return `${listWords(open, "or")} (${STATE_SHORT[n.state]})`;
  return STATE_SHORT[n.state] || n.state;
}

export function tabaqaBadge(n) {
  const gen = n.tabaqa !== null ? db.generations.get(n.tabaqa) : null;
  const title = n.tabaqa !== null
    ? `Ṭabaqa ${n.tabaqa}${gen ? `: ${gen.label}` : ""}${n.sub_rank ? ` — ${n.sub_rank}` : ""}`
    : `Ṭabaqa: ${stateLabel(n.state)}`;
  return h("span", { class: `badge tabaqa${n.tabaqa === null ? " open" : ""}`, title },
    h("span", { class: "lab" }, "Ṭabaqa"), " ", tabaqaText(n));
}

export function levelBadge(n) {
  if (!n.levels.length) {
    return h("span", { class: "badge level open", title: "No exact transmission level in an independent route" },
      h("span", { class: "lab" }, "Level"), " —");
  }
  return h("span", { class: "badge level", title: `Transmission ${listWords(n.levels.map((l) => `level ${l}`))} (steps from ʿĀʾisha, route by route)` },
    h("span", { class: "lab" }, "Level"), " ", n.levels.join(" · "));
}

// Level of one position in one route.
export function positionLevelText(m) {
  if (m.ls === "anchor") return "0";
  if (m.ls === "exact") return String(m.lv);
  if (m.min !== null && m.min !== undefined) return `≥ ${m.min}`;
  return "—";
}

export function positionLevelBadge(m) {
  const exact = exactLevel(m) !== null;
  const why = label("levels", m.ls);
  return h("span", { class: `badge level${exact ? "" : " open"}`, title: exact ? `Level ${m.lv}: ${why}` : why },
    h("span", { class: "lab" }, "Level"), " ", positionLevelText(m));
}

export function researchChip(n) {
  const kind = n.research === "researched" ? "ok" : n.research === "profile-empty" ? "prov" : "";
  return h("span", { class: `chip ${kind}`.trim(), title: `Research status: ${researchLabel(n.research)}` }, RESEARCH_SHORT[n.research] || n.research);
}

export function stateChip(state) {
  const kind = state === "assigned" ? "ok" : state === "disputed" ? "danger" : state === "proposed" || state === "ambiguous" ? "prov" : "";
  return h("span", { class: `chip ${kind}`.trim(), title: stateLabel(state) }, STATE_SHORT[state] || state);
}

export function annChip(type, text) {
  const known = !!db.tab.annotation_types[type];
  return h("span", { class: "chip ann", title: known ? db.tab.annotation_types[type].description : null },
    h("span", { class: `swatch ann-${known ? type : "other"}`, "aria-hidden": "true" }), text || annLabel(type));
}

// ------------------------------------------------------------------ narrators
export function narratorButton(id, text, attrs = {}) {
  const n = db.narrators.get(id);
  if (!n) return h("span", {}, text || id);
  return h("button", { type: "button", class: "linkish", "data-narrator": id, "data-focus-key": attrs.focusKey || null,
    onclick: () => openNarrator(id) }, text || n.name);
}

export function narratorCard(n) {
  const records = plural(n.n_records, "record");
  const label = `${n.name}. Ṭabaqa ${tabaqaText(n)}. ${n.levels.length ? `Transmission ${listWords(n.levels.map((l) => `level ${l}`))}` : "No exact transmission level"}. `
    + `${records}. ${researchLabel(n.research)}. Open profile.`;
  return h("button", { type: "button", class: "ncard", "data-narrator": n.id, "data-focus-key": `card:${n.id}`, "aria-label": label,
    onclick: () => openNarrator(n.id) },
    h("span", { class: "ncard-name" }, n.name),
    n.arabic ? h("span", { class: "ncard-ar ar", lang: "ar", dir: "rtl" }, n.arabic) : null,
    h("span", { class: "ncard-badges" }, tabaqaBadge(n), levelBadge(n)),
    h("span", { class: "ncard-meta" }, h("span", {}, records), researchChip(n)));
}

export function relationNames(list, max = 3) {
  // "Hishām ibn ʿUrwa, al-Aʿmash and 2 more"
  const names = list.slice(0, max).map((x) => nameOf(x.id));
  if (list.length > max) names.push(`${list.length - max} more`);
  return listWords(names);
}

// ------------------------------------------------------------------ exports
export const NARRATOR_COLUMNS = [
  { key: "id", label: "ID" },
  { key: "name", label: "Name" },
  { key: "full_name", label: "Full name" },
  { key: "arabic", label: "Arabic" },
  { key: "aliases", label: "Aliases", csv: (n) => [...n.aliases, ...n.arabic_aliases] },
  { key: "tabaqa", label: "Tabaqa (accepted)" },
  { key: "state", label: "Classification state" },
  { key: "tabaqa_open", label: "Tabaqa proposed or disputed", csv: (n) => openValues(n) },
  { key: "sub_rank", label: "Place within the generation" },
  { key: "source_entry", label: "Source entry", csv: (n) => (chosenAssertion(n) || {}).entry },
  { key: "source_page", label: "Source page", csv: (n) => (chosenAssertion(n) || {}).page },
  { key: "source_quote", label: "Source quotation", csv: (n) => (chosenAssertion(n) || {}).quote },
  { key: "source_url", label: "Source link", csv: (n) => (chosenAssertion(n) || {}).url },
  { key: "levels", label: "Transmission levels (exact, independent routes)", csv: (n) => n.levels },
  { key: "routes_per_level", label: "Routes per level", csv: (n) => Object.entries(n.lv).map(([k, v]) => `level ${k}: ${v}`) },
  { key: "n_records", label: "Linked records" },
  { key: "n_routes", label: "Routes" },
  { key: "records", label: "Record IDs" },
  { key: "sources", label: "Source collections" },
  { key: "teachers", label: "Teachers in this study", csv: (n) => n.teachers.map((x) => nameOf(x.id)) },
  { key: "students", label: "Named students", csv: (n) => n.students.map((x) => nameOf(x.id)) },
  { key: "research", label: "Research status" },
  { key: "profile", label: "Profile file", csv: (n) => (n.profile ? n.profile.path : null) },
  { key: "identity_status", label: "Identity status", csv: (n) => n.identity.status },
  { key: "occurs", label: "Occurs in the routes" },
];

export function chainText(r, { order = "source" } = {}) {
  // Textual form of a route.  "source": in the direction the report was passed on (ʿĀʾisha's side first).
  const last = r.m.length - 1;
  const idx = r.m.map((_, i) => i);
  if (order === "source") idx.reverse();
  const breaks = new Map();
  for (const a of r.ann) {
    if (a.scope === "edge" && a.from !== null && a.to !== null) {
      const lo = Math.min(a.from, a.to), hi = Math.max(a.from, a.to);
      for (let i = lo; i < hi; i += 1) breaks.set(i, annLabel(a.t));
    }
  }
  const node = (m) => {
    const n = m.id ? db.narrators.get(m.id) : null;
    const name = n ? n.name : m.k === "gap" ? `[omitted transmitters, number unknown: ${m.n}]` : m.n;
    const tag = m.k === "narrator" && !m.id ? " [unresolved mention]" : m.k === "anonymous" ? " [unnamed]" : m.k === "descriptor" ? " [description]" : "";
    const lv = m.ls === "anchor" || m.ls === "exact" ? ` (level ${m.lv})` : m.min !== null && m.min !== undefined ? ` (at least level ${m.min})` : "";
    return `${name}${tag}${lv}`;
  };
  let out = "";
  idx.forEach((i, step) => {
    if (step > 0) {
      const edge = order === "source" ? i : i - 1;          // link between positions edge and edge + 1
      const cite = r.links[edge] === "~";
      const brk = breaks.get(edge);
      out += brk ? ` → [break marked: ${brk}] → ` : cite ? (order === "source" ? " ⇢ (cited by) " : " ⇢ (cites) ") : (order === "source" ? " → " : " ← ");
    }
    out += node(r.m[i]);
  });
  return last < 0 ? "" : out;
}

export const ROUTE_COLUMNS = [
  { key: "key", label: "Route key" },
  { key: "id", label: "Occurrence" },
  { key: "nid", label: "Record" },
  { key: "src", label: "Source" },
  { key: "source_title", label: "Source title", csv: (r) => sourceTitle(r.src) },
  { key: "route", label: "Route", csv: (r) => [r.route ? `route ${r.route}` : "", ...(r.branch || [])].filter(Boolean) },
  { key: "independent", label: "Independent" },
  { key: "borrowed_from", label: "Reproduced from" },
  { key: "status", label: "Level status" },
  { key: "annotations", label: "Supplementary annotations", csv: (r) => r.ann.map((a) => a.a) },
  { key: "chain", label: "Chain with levels (source side first)", csv: (r) => chainText(r) },
  { key: "en", label: "English (as recorded)" },
  { key: "arabic", label: "Arabic (as recorded)" },
  { key: "path", label: "File" },
  { key: "line", label: "Line" },
];

export const UNRESOLVED_COLUMNS = [
  { key: "form", label: "Recorded form" }, { key: "arabic", label: "Arabic" }, { key: "nid", label: "Record" },
  { key: "route", label: "Occurrence" }, { key: "pos", label: "Position", csv: (u) => u.pos + 1 },
  { key: "level", label: "Level", csv: (u) => (u.ls === "exact" ? u.lv : u.min !== null && u.min !== undefined ? `≥ ${u.min}` : "") },
  { key: "reason", label: "Why unresolved" },
  { key: "candidates", label: "Candidates", csv: (u) => u.candidates.map((c) => `${c.name} (${c.id})`) },
  { key: "path", label: "File" }, { key: "line", label: "Line" },
];

const cell = (row, c) => {
  const v = c.csv ? c.csv(row) : row[c.key];
  return v === undefined ? null : v;
};

// The two export buttons of a list.  `rows()` must return exactly the rows the list shows.
export function exportButtons(name, rows, columns, describe) {
  const csvCols = columns.map((c) => ({ ...c, csv: (r) => cell(r, c) }));
  const stamp = () => `${name}-${db.manifest.dataset_version}`;
  return h("span", { class: "export-buttons" },
    h("button", { type: "button", class: "btn small", "data-export": "csv", "data-focus-key": `export-csv:${name}`,
      onclick: () => downloadCSV(`${stamp()}.csv`, rows(), csvCols) }, "Export CSV"),
    h("button", { type: "button", class: "btn small", "data-export": "json", "data-focus-key": `export-json:${name}`,
      onclick: () => {
        const list = rows();
        downloadJSON(`${stamp()}.json`, {
          dataset_version: db.manifest.dataset_version, generated_at: db.manifest.generated_at,
          commit: db.manifest.commit ? db.manifest.commit.sha : null, selection: describe ? describe() : null,
          count: list.length, rows: list.map((r) => Object.fromEntries(columns.map((c) => [c.key, cell(r, c)]))),
        });
      } }, "Export JSON"));
}

export function copyButton(text, label = "Copy") {
  return h("button", { type: "button", class: "btn small ghost", onclick: () => copyText(typeof text === "function" ? text() : text) }, label);
}

export function emptyBox(text, action) {
  return h("div", { class: "empty", role: "status" }, h("p", {}, text), action || null);
}

export function arabicLine(text, cls = "") {
  return text ? arabic(text, cls) : null;
}

// The inline Markdown that the narrator profiles use in their prose and citations:
// [label](https://…), **strong**, *emphasis*, and "--" between page numbers.  Built from DOM
// nodes, never innerHTML; a link is made only for an https address, anything else stays text.
const INLINE_MARKDOWN = /(\[[^\]\n]+\]\([^)\s]+\)|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/;

export function emphasis(text) {
  return String(text || "").split(INLINE_MARKDOWN).map((part, i) => {
    if (!(i % 2)) return part.replace(/(\d)--(?=\d)/g, "$1–");
    const link = /^\[([^\]\n]+)\]\(([^)\s]+)\)$/.exec(part);
    if (link) return /^https:\/\/[^\s"'<>]+$/.test(link[2]) ? extLink(link[2], emphasis(link[1])) : [emphasis(link[1]), ` (${link[2]})`];
    return part.startsWith("**") ? h("strong", {}, part.slice(2, -2)) : h("em", {}, part.slice(1, -1));
  }).flat().filter((part) => part !== "");
}
