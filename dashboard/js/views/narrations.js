import { h, fmt, chip, select, searchInput, normalise, downloadJSON } from "../util.js";
import { state, getIndex, load, sourceTitle } from "../store.js";
import { DataTable } from "../table.js";
import { narrationLink, openNarration, fileLink, referenceText, sourceChip } from "../common.js";

export async function render(el, params) {
  const idx = await getIndex();
  await load("chains");
  const std = state.standard;
  const key = std === "confirmed" ? "c" : "p";
  const chainMap = idx.chains[std].complete;

  // Per-narration statistics for the current standard.
  const rows = [...idx.narrations.values()].map((n) => {
    const occs = idx.occByNarration.get(n.id) || [];
    const counted = occs.filter((o) => o.counted);
    const chains = new Set(counted.map((o) => o[key].chain));
    const cores = new Set(counted.map((o) => o[key].core).filter(Boolean));
    const lengths = counted.map((o) => o[key].length);
    const repeatedElsewhere = counted.filter((o) => (chainMap.get(o[key].chain)?.n_occ || 0) > 1).length;
    const crossChains = [...chains].filter((c) => chainMap.get(c)?.cross_source).length;
    const narrators = new Set(counted.flatMap((o) => o.m.filter((m) => m.k === "narrator").map((m) => (key === "c" ? m.c : m.p))));
    const names = occs.flatMap((o) => o.m.map((m) => `${m.n} ${m.ar || ""} ${m.ln || ""}`)).join(" ");
    let status = "complete";
    if (!occs.length) status = "no isnād";
    else if (!counted.length) status = "borrowed chain only";
    else if (counted.some((o) => o[key].incomplete)) status = "incomplete";
    else if (counted.some((o) => o[key].unresolved_reference)) status = "unnamed narrator";
    else if (counted.some((o) => o[key].unresolved_positions.length)) status = "identity unresolved";
    return { ...n, occ_count: counted.length, recorded: occs.length, unique: chains.size, cores: cores.size,
      dup: repeatedElsewhere, cross: crossChains, len_min: lengths.length ? Math.min(...lengths) : null,
      len_max: lengths.length ? Math.max(...lengths) : null, narrators: narrators.size, status, ref: referenceText(n),
      book: sourceTitle(idx, n.source), hay: normalise(`${n.id} ${n.title || ""} ${names}`) };
  });

  const f = { text: "", folder: "", book: "", chains: "", dup: "", status: "", minLen: 0, maxLen: 0 };
  if (params.filter === "single") f.chains = "1";
  if (params.filter === "multi") f.chains = "2";
  if (params.filter === "none") f.chains = "0";
  if (params.book) f.book = params.book;

  el.appendChild(h("div", { class: "view-head" }, h("div", {}, h("h2", {}, "Narration Explorer"),
    h("p", {}, "Every narration record in the repository. Open a record to see all of its isnāds as a branching transmission tree, grouped where chains are identical."))));
  const folders = [...new Set(rows.map((r) => r.folder || "."))].sort();
  const books = [...idx.sources.values()].sort((a, b) => a.display_title.localeCompare(b.display_title));
  el.appendChild(h("div", { class: "panel" },
    h("div", { class: "toolbar" },
      h("span", { class: "grow" }, searchInput("Search ID, title or narrator (English or Arabic)…", (v) => { f.text = v; refresh(); })),
      select([{ value: "", label: "All folders" }, ...folders.map((x) => ({ value: x, label: x }))], f.folder, (v) => { f.folder = v; refresh(); }, { "aria-label": "Folder" }),
      select([{ value: "", label: "All hadith books" }, ...books.map((b) => ({ value: b.source_id, label: `${b.display_title} (${b.source_id})` }))], f.book, (v) => { f.book = v; refresh(); }, { "aria-label": "Hadith book" })),
    h("div", { class: "toolbar" },
      select([{ value: "", label: "Any number of isnāds" }, { value: "0", label: "No counted isnād" }, { value: "1", label: "One isnād" }, { value: "2", label: "Several isnāds" }], f.chains, (v) => { f.chains = v; refresh(); }, { "aria-label": "Number of isnāds" }),
      select([{ value: "", label: "Any duplication status" }, { value: "dup", label: "Contains a repeated isnād" }, { value: "cross", label: "Contains a cross-book isnād" }, { value: "none", label: "No repeated isnād" }], f.dup, (v) => { f.dup = v; refresh(); }, { "aria-label": "Duplication status" }),
      select([{ value: "", label: "Any completeness" }, ...["complete", "incomplete", "unnamed narrator", "identity unresolved", "no isnād", "borrowed chain only"].map((s) => ({ value: s, label: s }))], f.status, (v) => { f.status = v; refresh(); }, { "aria-label": "Completeness" }),
      h("label", {}, "Chain length ", num(f.minLen, (v) => { f.minLen = v; refresh(); }, "min"), "–", num(f.maxLen, (v) => { f.maxLen = v; refresh(); }, "max")),
      h("span", { class: "grow" }),
      h("button", { type: "button", class: "btn small", onclick: () => downloadJSON(`narrations-${std}.json`, table.sorted.map(({ hay, ...r }) => r)) }, "Export JSON"))));

  const table = new DataTable({
    columns: [
      { key: "id", label: "Narration", render: (r) => narrationLink(r.id) },
      { key: "title", label: "Title" },
      { key: "folder", label: "Folder", render: (r) => h("code", { class: "small" }, r.folder || ".") },
      { key: "book", label: "Hadith book", render: (r) => h("span", {}, sourceChip(idx, r.source), " ", r.book) },
      { key: "occ_count", label: "Isnād occurrences", num: true },
      { key: "unique", label: "Unique isnāds", num: true },
      { key: "cores", label: "Core routes", num: true },
      { key: "dup", label: "Repeated occurrences", num: true, title: "Occurrences whose isnād is recorded more than once in the collection" },
      { key: "cross", label: "Cross-book isnāds", num: true },
      { key: "len", label: "Chain length", num: true, sort: (r) => r.len_max, render: (r) => r.len_min === null ? "—" : (r.len_min === r.len_max ? String(r.len_min) : `${r.len_min}–${r.len_max}`), csv: (r) => (r.len_min === null ? "" : `${r.len_min}-${r.len_max}`) },
      { key: "narrators", label: "Narrators", num: true },
      { key: "ref", label: "Source reference" },
      { key: "status", label: "Completeness", render: (r) => chip(r.status, r.status === "complete" ? "ok" : "warn") },
      { key: "file", label: "File", sortable: false, render: (r) => fileLink(r.path), csv: (r) => r.path },
      { key: "vis", label: "", sortable: false, csv: false, render: (r) => h("button", { type: "button", class: "btn small", onclick: () => openNarration(r.id) }, "Visualise") },
    ], rows: [], initialSort: { key: "id", dir: "asc" }, exportName: `narrations-${std}` });
  el.appendChild(h("section", { class: "panel" }, table.el));

  function refresh() {
    const q = normalise(f.text);
    table.setRows(rows.filter((r) => {
      if (q && !r.hay.includes(q)) return false;
      if (f.folder && (r.folder || ".") !== f.folder) return false;
      if (f.book && r.source !== f.book) return false;
      if (f.chains === "0" && r.occ_count !== 0) return false;
      if (f.chains === "1" && r.occ_count !== 1) return false;
      if (f.chains === "2" && r.occ_count < 2) return false;
      if (f.dup === "dup" && !r.dup) return false;
      if (f.dup === "cross" && !r.cross) return false;
      if (f.dup === "none" && r.dup) return false;
      if (f.status && r.status !== f.status) return false;
      if (f.minLen && (r.len_max === null || r.len_max < f.minLen)) return false;
      if (f.maxLen && (r.len_min === null || r.len_min > f.maxLen)) return false;
      return true;
    }));
  }
  refresh();
  if (params.id) openNarration(params.id);
}

function num(value, onChange, placeholder) {
  const el = h("input", { type: "number", min: "0", value: value || "", placeholder, "aria-label": placeholder });
  el.addEventListener("change", () => onChange(Number(el.value) || 0));
  return el;
}
