import { h, chip, select, searchInput, normalise, downloadJSON, downloadCSV, segmented } from "../util.js";
import { state, load, getIndex, nodeInfo, sourceTitle, navigate } from "../store.js";
import { DataTable } from "../table.js";
import { sequenceChain, chainLink, narrationLink, occurrenceChain, openChain, addToCompare, fileLink, referenceText, sourceChip } from "../common.js";

const STATUS = [
  { value: "", label: "All isnāds" },
  { value: "cross", label: "Shared by several books" },
  { value: "exclusive", label: "Source-exclusive" },
  { value: "repeated", label: "Recorded more than once (any)" },
  { value: "within", label: "Repeated within one book" },
  { value: "confirmed-dup", label: "Confirmed duplicates (classified)" },
  { value: "potential", label: "Potential duplicates (need review)" },
  { value: "single", label: "Recorded once" },
  { value: "incomplete", label: "Incomplete chains" },
  { value: "unresolved", label: "Incomplete or unresolved" },
  { value: "abbreviated", label: "Abbreviated (cited)" },
];

export async function render(el, params) {
  const idx = await getIndex();
  await load("chains");
  const std = state.standard;
  let level = params.level === "core" ? "core" : "complete";
  const f = {
    text: "", narrator: params.narrator || "", book: params.book || "", folder: params.folder || "",
    status: params.filter || "", minOcc: params.occ ? Number(params.occ) : 0, exactOcc: params.occ === "1",
    minSrc: params.src ? Number(params.src) : 0, exactSrc: params.src && params.src !== "4" ? Number(params.src) : 0,
    minLen: 0, maxLen: 0,
  };

  el.appendChild(h("div", { class: "view-head" }, h("div", {}, h("h2", {}, "Unique Isnād Explorer"),
    h("p", {}, "Every unique isnād with all of its recorded occurrences. Expand a row to see each occurrence exactly as written in its file, or open the evidence view to see why occurrences were grouped."))));

  const books = [...idx.sources.values()].sort((a, b) => a.display_title.localeCompare(b.display_title));
  const folders = [...new Set([...idx.narrations.values()].map((n) => n.folder || "."))].sort();
  const narratorFilter = h("span", {});
  const controls = h("div", { class: "panel" },
    h("div", { class: "toolbar" },
      segmented([{ value: "complete", label: "Complete isnāds" }, { value: "core", label: "Core routes" }], level, (v) => { level = v; refresh(); }, "Chain level"),
      h("span", { class: "grow" }, searchInput("Search narrator (English or Arabic) or isnād ID…", (v) => { f.text = v; refresh(); }, "")),
      select([{ value: "", label: "All hadith books" }, ...books.map((b) => ({ value: b.source_id, label: `${b.display_title} (${b.source_id})` }))], f.book, (v) => { f.book = v; refresh(); }, { "aria-label": "Hadith book" }),
      select([{ value: "", label: "All folders" }, ...folders.map((x) => ({ value: x, label: x }))], f.folder, (v) => { f.folder = v; refresh(); }, { "aria-label": "Folder" }),
      select(STATUS, f.status, (v) => { f.status = v; refresh(); }, { "aria-label": "Status" })),
    h("div", { class: "toolbar" },
      h("label", {}, "Length ", numberInput(f.minLen, (v) => { f.minLen = v; refresh(); }, "min"), "–", numberInput(f.maxLen, (v) => { f.maxLen = v; refresh(); }, "max")),
      h("label", {}, "Min. occurrences ", numberInput(f.minOcc, (v) => { f.minOcc = v; f.exactOcc = false; refresh(); })),
      h("label", {}, "Min. books ", numberInput(f.minSrc, (v) => { f.minSrc = v; f.exactSrc = 0; refresh(); })),
      narratorFilter,
      h("span", { class: "grow" }),
      h("button", { type: "button", class: "btn small", onclick: () => downloadJSON(`isnads-${std}-${level}.json`, table.sorted) }, "Export JSON"),
      h("button", { type: "button", class: "btn small", onclick: () => exportOccurrences(idx, std) }, "All occurrences (CSV)")));
  el.appendChild(controls);
  if (f.narrator) {
    narratorFilter.append(chip(`Narrator: ${nodeInfo(idx, f.narrator).label}`, "accent"), " ",
      h("button", { type: "button", class: "btn small ghost", onclick: () => navigate("chains", {}) }, "✕"));
  }

  const columns = [
    { key: "id", label: "ID", render: (c) => chainLink(c.id) },
    { key: "seq", label: "Ordered narrators", sortable: false, render: (c) => sequenceChain(idx, c.seq, c.links, { highlight: new Set([f.narrator]) }),
      csv: (c) => c.seq.map((s) => nodeInfo(idx, s).label).join(" > ") },
    { key: "arabic", label: "Arabic", sortable: false, render: (c) => arabicNames(idx, c.seq), csv: (c) => c.seq.map((s) => nodeInfo(idx, s).arabic || "").join(" < ") },
    { key: "length", label: "Length", num: true },
    { key: "n_occ", label: "Occurrences", num: true },
    { key: "n_src", label: "Books", num: true },
    { key: "n_nar", label: "Narrations", num: true },
    { key: "sources", label: "Hadith books", sortable: false, render: (c) => h("div", { class: "chips" }, Object.entries(c.sources).map(([s, n]) => h("span", { class: "chip", title: sourceTitle(idx, s) }, n > 1 ? `${s} ×${n}` : s))),
      csv: (c) => Object.entries(c.sources).map(([s, n]) => `${s}:${n}`).join("; ") },
    { key: "duplicate_class", label: "Duplicate classification", render: (c) => h("div", {}, c.duplicate_class, c.potential_duplicates?.length ? h("div", {}, chip("potential duplicate", "prov")) : null),
      csv: (c) => c.duplicate_class + (c.potential_duplicates?.length ? " (potential duplicate)" : "") },
    { key: "excl", label: "Exclusivity", sort: (c) => c.n_src, render: (c) => c.cross_source ? chip("shared", "ok") : chip(`only ${c.exclusive_source}`), csv: (c) => (c.cross_source ? "cross-source" : `exclusive:${c.exclusive_source}`) },
    { key: "completeness", label: "Completeness / identity", render: (c) => chip(c.completeness, c.completeness === "complete" ? "ok" : "warn") },
  ];
  const table = new DataTable({ columns, rows: [], initialSort: { key: "n_occ", dir: "desc" }, exportName: `unique-isnads-${std}`,
    expand: (c) => expandRow(idx, c) });
  el.appendChild(h("section", { class: "panel" }, table.el));

  function refresh() {
    const rows = [...idx.chains[std][level].values()].filter((c) => matches(c));
    table.exportName = `unique-isnads-${std}-${level}`;
    table.setRows(rows);
  }
  function matches(c) {
    if (f.narrator && !c.seq.includes(f.narrator)) return false;
    if (f.book && !(f.book in c.sources)) return false;
    if (f.folder && !c.folders.includes(f.folder)) return false;
    if (f.exactOcc && c.n_occ !== 1) return false;
    if (f.minOcc && c.n_occ < f.minOcc) return false;
    if (f.exactSrc && c.n_src !== f.exactSrc) return false;
    if (f.minSrc && c.n_src < f.minSrc) return false;
    if (f.minLen && c.length < f.minLen) return false;
    if (f.maxLen && c.length > f.maxLen) return false;
    switch (f.status) {
      case "cross": if (!c.cross_source) return false; break;
      case "exclusive": if (c.cross_source) return false; break;
      case "repeated": if (c.n_occ < 2) return false; break;
      case "within": if (!c.repeated_within_source) return false; break;
      case "confirmed-dup": if (c.n_occ < 2 || !c.classified) return false; break;
      case "potential": if (!(c.potential_duplicates?.length || (c.confirmed_members || []).length > 1)) return false; break;
      case "single": if (c.n_occ !== 1) return false; break;
      case "incomplete": if (c.completeness !== "incomplete") return false; break;
      case "unresolved": if (c.completeness === "complete" || c.completeness === "abbreviated (cited)") return false; break;
      case "abbreviated": if (!c.occ.some((o) => idx.occurrences.get(o)?.[state.standard === "confirmed" ? "c" : "p"].abbreviated)) return false; break;
      default: break;
    }
    if (f.text) {
      const q = normalise(f.text);
      const hay = normalise([c.id, ...c.seq.map((s) => { const i = nodeInfo(idx, s); return `${i.label} ${i.arabic || ""}`; }),
        ...c.occ.map((o) => { const occ = idx.occurrences.get(o); return occ ? `${occ.narration_id} ${occ.m.map((m) => `${m.n} ${m.ar || ""}`).join(" ")}` : ""; })].join(" "));
      if (!hay.includes(q)) return false;
    }
    return true;
  }
  refresh();
  if (params.chain) { table.expandRow(params.chain); openChain(params.chain); }
}

function numberInput(value, onChange, placeholder = "") {
  const el = h("input", { type: "number", min: "0", value: value || "", placeholder, "aria-label": placeholder || "number" });
  el.addEventListener("change", () => onChange(Number(el.value) || 0));
  return el;
}

function arabicNames(idx, seq) {
  const names = seq.map((s) => nodeInfo(idx, s).arabic);
  if (names.filter(Boolean).length < 2) return h("span", { class: "muted small" }, "—");
  return h("span", { class: "ar small", lang: "ar", dir: "rtl" }, names.map((n) => n || "…").join(" ← "));
}

function expandRow(idx, c) {
  const wrap = h("div", {});
  wrap.appendChild(h("div", { class: "toolbar" },
    h("button", { type: "button", class: "btn small primary", onclick: () => openChain(c.id) }, "Evidence & details"),
    h("button", { type: "button", class: "btn small", onclick: () => navigate("network", { chain: c.id }) }, "Visualise"),
    h("button", { type: "button", class: "btn small", onclick: () => addToCompare(c.id) }, "Compare")));
  wrap.appendChild(h("p", { class: "small muted" }, `${c.n_occ} recorded occurrence${c.n_occ === 1 ? "" : "s"} in ${c.n_src} book${c.n_src === 1 ? "" : "s"}:`));
  for (const oid of c.occ) {
    const o = idx.occurrences.get(oid);
    if (!o) continue;
    const n = idx.narrations.get(o.narration_id);
    wrap.appendChild(h("div", { class: "route-card" },
      h("header", {}, h("span", {}, sourceChip(idx, o.source), " ", sourceTitle(idx, o.source), " · ", narrationLink(o.narration_id), ` · route ${o.route}`), fileLink(o.path, o.line)),
      referenceText(n) ? h("div", { class: "small muted" }, referenceText(n)) : null,
      occurrenceChain(idx, o)));
  }
  return wrap;
}

function exportOccurrences(idx, std) {
  const key = std === "confirmed" ? "c" : "p";
  const rows = [...idx.occurrences.values()].map((o) => ({
    occurrence: o.id, narration: o.narration_id, source: o.source, source_title: sourceTitle(idx, o.source), folder: o.folder,
    route: o.route, counted: o.counted, excluded_reason: o.excluded_reason || "", chain: o[key].chain, core: o[key].core || "",
    classified: o[key].classified, length: o[key].length, flags: o.flags.join("; "),
    narrators: o.m.map((m) => m.n).join(" > "), arabic: o.m.map((m) => m.ar || "").join(" < "),
    reference: referenceText(idx.narrations.get(o.narration_id)), file: o.path, line: o.line,
  }));
  downloadCSV(`isnad-occurrences-${std}.csv`, rows, Object.keys(rows[0] || {}).map((k) => ({ key: k, label: k })));
}
