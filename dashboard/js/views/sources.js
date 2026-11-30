import { h, fmt, pct, chip, clear, segmented, downloadCSV, cssVar } from "../util.js";
import { state, load, getIndex, navigate, sourceTitle } from "../store.js";
import { DataTable } from "../table.js";
import { chartPanel } from "../charts.js";
import { chainLink, openDrawer, sequenceChain } from "../common.js";

export async function render(el) {
  const [data] = await Promise.all([load("sources"), load("chains")]);
  const idx = await getIndex();
  const std = state.standard;
  const rows = data.sources.map((s) => ({ ...s, st: s.stats[std] || {} }));

  el.appendChild(h("div", { class: "view-head" }, h("div", {}, h("h2", {}, "Hadith Books & Source Analysis"),
    h("p", {}, "Sources are discovered from the data: each narration ID prefix (documented as the folder README's “Narration prefix”) identifies one book. Folder names are not treated as books, so a book stored in a nested folder is still counted once."))));

  const n = (k) => ({ key: k, num: true, sort: (r) => r.st[k] ?? -1, render: (r) => (r.st[k] === null || r.st[k] === undefined ? "—" : fmt(r.st[k], 2)), csv: (r) => r.st[k] });
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Per-book statistics"),
    new DataTable({
      columns: [
        { key: "display_title", label: "Hadith book", render: (r) => h("div", {}, h("button", { type: "button", class: "linkish", onclick: () => navigate("chains", { book: r.source_id }) }, r.display_title),
          r.arabic_title ? h("div", { class: "ar small", lang: "ar", dir: "rtl" }, r.arabic_title) : null) },
        { key: "source_id", label: "ID" },
        { key: "compiler", label: "Compiler" },
        { ...n("narrations"), label: "Narrations" },
        { ...n("occurrences"), label: "Isnād occurrences" },
        { ...n("unique_complete"), label: "Distinct isnāds" },
        { ...n("unique_core"), label: "Distinct core routes" },
        { ...n("repeated_within"), label: "Repeated within book" },
        { ...n("shared_chains"), label: "Also in other books" },
        { ...n("exclusive_chains"), label: "Source-exclusive" },
        { key: "shared_pct", label: "% shared", num: true, sort: (r) => r.st.shared_pct ?? -1, render: (r) => pct(r.st.shared_pct), csv: (r) => r.st.shared_pct },
        { ...n("core_shared"), label: "Core routes shared" },
        { ...n("narrators"), label: "Narrators" },
        { ...n("length_mean"), label: "Avg. length" },
        { ...n("incomplete_or_unresolved"), label: "Incomplete / unresolved" },
        { key: "contribution", label: "Contribution to distinct isnāds", num: true, sort: (r) => r.st.contribution ?? -1,
          render: (r) => `${fmt(r.st.contribution)} (${pct(r.st.contribution_pct)})`, csv: (r) => r.st.contribution },
        { key: "folders", label: "Folder(s)", render: (r) => r.folders.join(", ") },
      ], rows, rowKey: (r) => r.source_id, initialSort: { key: "occurrences", dir: "desc" }, exportName: `sources-${std}` }).el));

  // ---------------------------------------------------------------- overlap heatmap
  let level = "complete", metric = "shared", showAll = false;
  const heatBox = h("div", {});
  const controls = h("div", { class: "toolbar" },
    segmented([{ value: "complete", label: "Complete isnāds" }, { value: "core", label: "Core routes" }], level, (v) => { level = v; drawHeat(); }, "Level"),
    segmented([{ value: "shared", label: "Shared count" }, { value: "jaccard", label: "Jaccard similarity" }], metric, (v) => { metric = v; drawHeat(); }, "Metric"),
    h("label", {}, (() => { const c = h("input", { type: "checkbox" }); c.addEventListener("change", () => { showAll = c.checked; drawHeat(); }); return c; })(), "Show books with no overlap"),
    h("button", { type: "button", class: "btn small", onclick: () => exportMatrix() }, "Export matrix (CSV)"));
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Source overlap matrix"),
    h("p", { class: "small muted" }, "Each cell is the number of distinct chains two books share. Jaccard similarity = shared distinct chains ÷ distinct chains in either book. Select a cell to list the shared chains."),
    controls, heatBox));

  function matrix() {
    const ov = data.overlap[std][level];
    const sizes = ov.sizes;
    const cells = new Map(ov.cells.map((c) => [`${c.a}|${c.b}`, c]));
    let ids = Object.keys(sizes).sort();
    if (!showAll) ids = ids.filter((s) => ov.cells.some((c) => c.a === s || c.b === s));
    return { ov, sizes, cells, ids };
  }
  function drawHeat() {
    clear(heatBox);
    const { ov, sizes, cells, ids } = matrix();
    if (!ids.length) { heatBox.appendChild(h("p", { class: "muted" }, `No two books share a ${level === "core" ? "core route" : "complete isnād"} under the ${std} standard.`)); return; }
    const max = Math.max(1, ...ov.cells.map((c) => (metric === "shared" ? c.shared : c.jaccard)));
    const accent = cssVar("--accent");
    const table = h("table", { class: "heatmap" },
      h("thead", {}, h("tr", {}, h("th", {}, ""), ids.map((s) => h("th", { title: sourceTitle(idx, s) }, s)))),
      h("tbody", {}, ids.map((a) => h("tr", {}, h("th", { title: sourceTitle(idx, a) }, `${a} (${sizes[a]})`), ids.map((b) => {
        if (a === b) return h("td", { class: "diag", title: `${sourceTitle(idx, a)}: ${sizes[a]} distinct chains` }, "");
        const c = cells.get(a < b ? `${a}|${b}` : `${b}|${a}`);
        if (!c) return h("td", { class: "zero", title: `${a} × ${b}: none shared` }, "0");
        const v = metric === "shared" ? c.shared : c.jaccard;
        const alpha = 0.18 + 0.82 * (v / max);
        const td = h("td", { title: `${sourceTitle(idx, a)} × ${sourceTitle(idx, b)}: ${c.shared} shared, Jaccard ${c.jaccard}`, tabindex: "0",
          style: { background: `color-mix(in srgb, ${accent} ${Math.round(alpha * 100)}%, transparent)`, color: alpha > 0.55 ? "var(--accent-ink)" : "var(--ink)" } },
          metric === "shared" ? String(c.shared) : c.jaccard.toFixed(2));
        const open = () => showShared(a, b, c);
        td.addEventListener("click", open);
        td.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
        return td;
      })))));
    heatBox.appendChild(h("div", { class: "heatmap-wrap" }, table));
  }
  function showShared(a, b, c) {
    const map = idx.chains[std][level];
    openDrawer("Shared chains", h("div", {},
      h("p", {}, `${sourceTitle(idx, a)} and ${sourceTitle(idx, b)} share ${c.shared} distinct ${level === "core" ? "core routes" : "complete isnāds"} (Jaccard ${c.jaccard}).`),
      h("ul", { class: "list-plain" }, c.chains.map((id) => { const ch = map.get(id); return h("li", {}, chainLink(id), ch ? sequenceChain(idx, ch.seq, ch.links) : null); }))),
      { subtitle: `${a} × ${b}` });
  }
  function exportMatrix() {
    const { cells, ids } = matrix();
    const out = ids.map((a) => {
      const row = { source: a };
      for (const b of ids) {
        const c = a === b ? null : cells.get(a < b ? `${a}|${b}` : `${b}|${a}`);
        row[b] = a === b ? "" : (c ? (metric === "shared" ? c.shared : c.jaccard) : 0);
      }
      return row;
    });
    downloadCSV(`source-overlap-${std}-${level}-${metric}.csv`, out, [{ key: "source", label: "source" }, ...ids.map((b) => ({ key: b, label: b }))]);
  }
  drawHeat();

  // ---------------------------------------------------------------- contribution chart
  const contrib = rows.filter((r) => r.st.unique_complete).sort((a, b) => (b.st.contribution || 0) - (a.st.contribution || 0));
  el.appendChild(chartPanel({ title: "Distinct isnāds contributed by each book",
    description: "Source-exclusive distinct chains (not attested in any other book of the collection) and chains shared with other books.",
    labels: contrib.map((r) => r.source_id), horizontal: true, stacked: true, filename: "source-contribution",
    datasets: [{ label: "Exclusive", data: contrib.map((r) => r.st.exclusive_chains) }, { label: "Shared", data: contrib.map((r) => r.st.shared_chains) }],
    onClick: (i) => navigate("chains", { book: contrib[i].source_id }) }));

  // ---------------------------------------------------------------- upset intersections
  let upLevel = "complete";
  const upBox = h("div", {});
  const drawUpset = () => {
    clear(upBox);
    const combos = data.overlap[std][upLevel].upset.filter((c) => c.size > 1);
    if (!combos.length) { upBox.appendChild(h("p", { class: "muted" }, "No chain is attested in more than one book at this level.")); return; }
    const max = Math.max(...combos.map((c) => c.chains));
    upBox.appendChild(h("div", { class: "upset" }, combos.slice(0, 40).map((c) => h("div", { class: "upset-row" },
      h("div", { class: "small" }, `${c.chains} chain${c.chains === 1 ? "" : "s"}`, h("div", { class: "upset-bar", style: { width: `${Math.max(4, (100 * c.chains) / max)}%` } })),
      h("div", { class: "upset-dots" }, c.sources.map((s) => h("span", { class: "chip accent", title: sourceTitle(idx, s) }, s)))))));
  };
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Combinations of books sharing the same chains"),
    h("p", { class: "small muted" }, "An UpSet-style view: each row is an exact combination of books and the number of distinct chains attested in precisely those books."),
    h("div", { class: "toolbar" }, segmented([{ value: "complete", label: "Complete isnāds" }, { value: "core", label: "Core routes" }], upLevel, (v) => { upLevel = v; drawUpset(); }, "Level")),
    upBox));
  drawUpset();

  // ---------------------------------------------------------------- identity notes
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Source identification"),
    h("ul", {},
      h("li", {}, "Every record's book is identified by its narration-ID prefix; titles come from the records' own Compilation fields (the most frequent value) and compilers from their Compiler fields."),
      h("li", {}, "Books sharing a title but with different compilers (e.g. two works titled al-Muṣannaf) are kept separate and labelled with the compiler."),
      h("li", {}, "If two prefixes ever denote the same book, map them in dashboard/config/sources.toml; the next build merges them."),
      data.empty_folders.length ? h("li", {}, "Folders with a README but no narrations yet: ", data.empty_folders.map((f) => [chip(f), " "])) : null)));
}
