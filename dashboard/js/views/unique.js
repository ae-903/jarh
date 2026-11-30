import { h, fmt, pct, infoButton, chip, select, downloadCSV } from "../util.js";
import { state, load, getIndex, navigate, sourceTitle, nodeInfo } from "../store.js";
import { DataTable } from "../table.js";
import { chartPanel } from "../charts.js";
import { sequenceChain, chainLink, openChain, addToCompare, narrationLink, openDrawer } from "../common.js";

export async function render(el) {
  const [summary, chains, audit, sources] = await Promise.all([load("summary"), load("chains"), load("audit"), load("sources")]);
  const idx = await getIndex();
  const std = state.standard;
  const D = summary.definitions;
  const C = summary.confirmed, P = summary.provisional;
  const potentialGroups = chains.provisional.complete.filter((c) => (c.confirmed_members || []).length > 1).length;

  el.appendChild(h("div", { class: "view-head" }, h("div", {}, h("h2", {}, "Unique Isnād Analysis"),
    h("p", {}, "How many recorded chains are genuinely distinct, how many repeat, and where chains overlap. Rates are calculated over classified occurrences only; unresolved occurrences are reported separately."))));

  // ---------------------------------------------------------------- metrics table
  const rows = [
    ["occurrences", C.occurrences, P.occurrences],
    ["occurrences_classified", C.occurrences_classified, P.occurrences_classified],
    ["occurrences_unresolved", C.occurrences_unresolved, P.occurrences_unresolved],
    ["unique_complete", C.unique_complete, P.unique_complete],
    ["unique_complete_classified", C.unique_complete_classified, P.unique_complete_classified],
    ["duplicate_occurrences", C.duplicate_occurrences, P.duplicate_occurrences],
    ["duplication_rate", pct(C.duplication_rate), pct(P.duplication_rate)],
    ["unique_chain_ratio", pct(C.unique_chain_ratio), pct(P.unique_chain_ratio)],
    ["cross_source_chains", C.cross_source_chains, P.cross_source_chains],
    ["cross_source_occurrences", C.cross_source_occurrences, P.cross_source_occurrences],
    ["additional_source_attestations", C.additional_source_attestations, P.additional_source_attestations],
    ["source_exclusive_chains", C.source_exclusive_chains, P.source_exclusive_chains],
    ["repeated_within_source_chains", C.repeated_within_source_chains, P.repeated_within_source_chains],
    ["repeated_within_source_occurrences", C.repeated_within_source_occurrences, P.repeated_within_source_occurrences],
    ["unique_core", C.unique_core, P.unique_core],
    ["unique_core_classified", C.unique_core_classified, P.unique_core_classified],
    ["core_duplicate_occurrences", C.core_duplicate_occurrences, P.core_duplicate_occurrences],
    ["chains_differing_only_compiler_side", C.chains_differing_only_compiler_side, P.chains_differing_only_compiler_side],
  ];
  el.appendChild(h("div", { class: "grid two" },
    h("section", { class: "panel" }, h("h3", {}, "Uniqueness and duplication metrics"),
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Metric"), h("th", { class: "num" }, "Confirmed"), h("th", { class: "num" }, "Provisional"))),
        h("tbody", {}, rows.map(([k, a, b]) => h("tr", {},
          h("td", {}, h("span", { style: { display: "inline-flex", gap: "6px", alignItems: "center" } }, D[k]?.label || k, infoButton(D[k]))),
          h("td", { class: "num" }, typeof a === "number" ? fmt(a) : a), h("td", { class: "num" }, typeof b === "number" ? fmt(b) : b))),
          h("tr", {}, h("td", {}, "Potential duplicate groups (need review)"), h("td", { class: "num" }, fmt(potentialGroups)), h("td", { class: "num" }, "—")))))),
    h("div", {},
      chartPanel({ title: "Occurrences vs. unique isnāds", labels: ["Occurrences", "Unique complete isnāds", "Unique core routes"],
        datasets: [{ label: "Confirmed", data: [C.occurrences, C.unique_complete, C.unique_core] }, { label: "Provisional", data: [P.occurrences, P.unique_complete, P.unique_core] }],
        filename: "occurrences-vs-unique", height: 260 }),
      chartPanel({ title: "Classified vs. unresolved occurrences", labels: ["Confirmed", "Provisional"], stacked: true,
        datasets: [
          { label: "Classified", data: [C.occurrences_classified, P.occurrences_classified] },
          { label: "Incomplete", data: [C.occurrences_incomplete, P.occurrences_incomplete] },
          { label: "Unnamed / descriptive", data: [C.occurrences_unresolved_reference, P.occurrences_unresolved_reference] },
          { label: "Identity unresolved", data: [C.occurrences_identity_unresolved, P.occurrences_identity_unresolved] }],
        filename: "classification", height: 220, horizontal: true }))));

  // ---------------------------------------------------------------- most frequently recorded isnāds
  const complete = chains[std].complete;
  const repeated = complete.filter((c) => c.n_occ > 1);
  const chainCols = [
    { key: "id", label: "Isnād", render: (c) => chainLink(c.id) },
    { key: "seq", label: "Ordered narrators", sortable: false, render: (c) => sequenceChain(idx, c.seq, c.links), csv: (c) => c.seq.map((s) => nodeInfo(idx, s).label).join(" > ") },
    { key: "n_occ", label: "Occurrences", num: true },
    { key: "n_src", label: "Books", num: true },
    { key: "sources", label: "Sources", sortable: false, render: (c) => Object.keys(c.sources).join(", "), csv: (c) => Object.entries(c.sources).map(([s, n]) => `${s}:${n}`).join("; ") },
    { key: "duplicate_class", label: "Classification" },
  ];
  const expandChain = (c) => h("div", {}, h("ul", { class: "list-plain" }, c.occ.map((oid) => {
    const o = idx.occurrences.get(oid);
    return h("li", { class: "small" }, narrationLink(o.narration_id), ` route ${o.route} · ${sourceTitle(idx, o.source)}`);
  })), h("button", { type: "button", class: "btn small", onclick: () => openChain(c.id) }, "Full evidence"));
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, `Isnāds recorded more than once (${fmt(repeated.length)})`),
    h("p", { class: "small muted" }, "Each row is one unique isnād with every recorded occurrence. Expand a row or open the evidence to see why the occurrences were grouped."),
    repeated.length ? new DataTable({ columns: chainCols, rows: repeated, initialSort: { key: "n_occ", dir: "desc" }, expand: expandChain, exportName: `repeated-isnads-${std}` }).el
      : h("p", { class: "muted" }, "No isnād is recorded more than once under this standard.")));

  // ---------------------------------------------------------------- potential duplicates
  if (std === "confirmed") {
    const pot = audit.potential_duplicates;
    el.appendChild(h("section", { class: "panel" }, h("h3", {}, `Potential duplicate isnāds (${fmt(pot.length)})`),
      h("p", { class: "small muted" }, "Distinct confirmed isnāds that would be identical if the pending potential identity matches were accepted. They are counted separately until a scholar confirms the identities in dashboard/config/narrator_identities.toml."),
      pot.length ? new DataTable({
        columns: [
          { key: "confirmed_chains", label: "Confirmed isnāds", render: (p) => h("div", { class: "chips" }, p.confirmed_chains.map((c) => chainLink(c))), csv: (p) => p.confirmed_chains.join("; ") },
          { key: "n_occ", label: "Occurrences", num: true },
          { key: "differences", label: "Unconfirmed positions", render: (p) => h("div", {}, p.differences.map((d) => h("div", { class: "small" }, `#${d.position + 1}: ${d.displays.join(" / ")}`))), csv: (p) => p.differences.map((d) => d.displays.join(" / ")).join("; "), sortable: false },
          { key: "incomplete", label: "Status", render: (p) => p.incomplete ? chip("incomplete chains", "warn") : chip("identity review", "prov"), csv: (p) => (p.incomplete ? "incomplete" : "identity review") },
          { key: "compare", label: "", sortable: false, csv: false, render: (p) => h("button", { type: "button", class: "btn small", onclick: () => { addToCompare(p.confirmed_chains[0]); addToCompare(p.confirmed_chains[1]); } }, "Compare") },
        ], rows: pot, rowKey: (p) => p.provisional_chain, initialSort: { key: "n_occ", dir: "desc" }, exportName: "potential-duplicates" }).el
        : h("p", { class: "muted" }, "None.")));
  }

  // ---------------------------------------------------------------- source exclusivity
  const per = sources.sources.map((s) => ({ ...s, st: s.stats[std] })).filter((s) => s.st && s.st.unique_complete);
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Source exclusivity by hadith book"),
    h("p", { class: "small muted" }, "“Exclusive” means the isnād is not attested in any other book of this collection — not that it is unique in all hadith literature."),
    new DataTable({
      columns: [
        { key: "display_title", label: "Hadith book", render: (s) => h("button", { type: "button", class: "linkish", onclick: () => navigate("chains", { book: s.source_id }) }, s.display_title) },
        { key: "source_id", label: "ID" },
        { key: "uc", label: "Distinct isnāds", num: true, sort: (s) => s.st.unique_complete, render: (s) => fmt(s.st.unique_complete), csv: (s) => s.st.unique_complete },
        { key: "ex", label: "Exclusive", num: true, sort: (s) => s.st.exclusive_chains, render: (s) => fmt(s.st.exclusive_chains), csv: (s) => s.st.exclusive_chains },
        { key: "exp", label: "% exclusive", num: true, sort: (s) => 100 - (s.st.shared_pct || 0), render: (s) => pct(100 - (s.st.shared_pct || 0)), csv: (s) => 100 - (s.st.shared_pct || 0) },
        { key: "core_ex", label: "Exclusive core routes", num: true, sort: (s) => s.st.core_exclusive, render: (s) => fmt(s.st.core_exclusive), csv: (s) => s.st.core_exclusive },
      ], rows: per, rowKey: (s) => s.source_id, initialSort: { key: "uc", dir: "desc" }, exportName: `source-exclusivity-${std}` }).el));

  // ---------------------------------------------------------------- overlaps
  const ov = audit.overlaps[std];
  const labels = audit.relation_labels;
  const relKeys = Object.keys(labels);
  el.appendChild(chartPanel({ title: "Chain overlap between distinct isnāds",
    description: "Pairs of distinct isnāds that share at least one transmission link, by relation. Shared segments are never counted as duplicates.",
    labels: relKeys.map((k) => labels[k]), horizontal: true, datasets: [{ label: "Pairs of distinct isnāds", data: relKeys.map((k) => ov.relation_counts[k] || 0) }],
    filename: "chain-overlaps", onClick: (i) => { relSel.value = relKeys[i]; refreshPairs(); } }));
  let relation = relKeys[0];
  const relSel = select(relKeys.map((k) => ({ value: k, label: labels[k] })), relation, () => refreshPairs(), { "aria-label": "Relation" });
  const pairTable = new DataTable({
    columns: [
      { key: "a", label: "Isnād A", render: (p) => chainLink(p.a) },
      { key: "b", label: "Isnād B", render: (p) => chainLink(p.b) },
      { key: "relations", label: "Relations", sortable: false, render: (p) => h("div", { class: "chips" }, p.relations.map((r) => chip(r))), csv: (p) => p.relations.join("; ") },
      { key: "shared_length", label: "Longest shared segment", num: true },
      { key: "cmp", label: "", sortable: false, csv: false, render: (p) => h("button", { type: "button", class: "btn small", onclick: () => { addToCompare(p.a); addToCompare(p.b); } }, "Compare") },
    ], rows: [], rowKey: (p) => `${p.a}|${p.b}`, initialSort: { key: "shared_length", dir: "desc" }, exportName: `overlap-pairs-${std}` });
  function refreshPairs() {
    relation = relSel.value;
    pairTable.setRows(ov.pairs.filter((p) => p.relations.includes(relation)));
  }
  refreshPairs();
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Overlapping pairs"),
    h("div", { class: "toolbar" }, h("label", {}, "Relation ", relSel), ov.pairs_truncated ? chip("list truncated; counts are complete", "warn") : null),
    pairTable.el));

  // ---------------------------------------------------------------- shared segments
  const segs = ov.top_segments;
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Most widely shared transmission segments"),
    h("p", { class: "small muted" }, "Contiguous runs of at least three narrators that occur in several distinct isnāds — the main points of convergence in the collection."),
    segs.length ? new DataTable({
      columns: [
        { key: "sequence", label: "Segment", sortable: false, render: (s) => sequenceChain(idx, s.sequence), csv: (s) => s.sequence.map((x) => nodeInfo(idx, x).label).join(" > ") },
        { key: "length", label: "Narrators", num: true },
        { key: "chains", label: "Distinct isnāds", num: true },
        { key: "show", label: "", sortable: false, csv: false, render: (s) => h("button", { type: "button", class: "btn small", onclick: () => showSegment(idx, complete, s) }, "Isnāds") },
      ], rows: segs, rowKey: (s) => s.sequence.join(">"), initialSort: { key: "chains", dir: "desc" }, exportName: `shared-segments-${std}` }).el
      : h("p", { class: "muted" }, "No shared segments.")));

  // ---------------------------------------------------------------- core groups
  const coreRows = chains[std].core.filter((c) => (c.complete_variants || []).length > 1);
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, `Core routes shared by several complete isnāds (${fmt(coreRows.length)})`),
    h("p", { class: "small muted" }, "These complete isnāds differ only in the documented compiler-side segment (the collector or transmitters of the compilation)."),
    coreRows.length ? new DataTable({
      columns: [
        { key: "id", label: "Core route", render: (c) => chainLink(c.id) },
        { key: "seq", label: "Narrators", sortable: false, render: (c) => sequenceChain(idx, c.seq, c.links), csv: (c) => c.seq.map((x) => nodeInfo(idx, x).label).join(" > ") },
        { key: "variants", label: "Complete isnāds", sortable: false, render: (c) => h("div", { class: "chips" }, c.complete_variants.map((v) => chainLink(v))), csv: (c) => c.complete_variants.join("; ") },
        { key: "n_src", label: "Books", num: true },
        { key: "n_occ", label: "Occurrences", num: true },
      ], rows: coreRows, initialSort: { key: "n_occ", dir: "desc" }, exportName: `core-groups-${std}` }).el : h("p", { class: "muted" }, "None.")));

  el.appendChild(h("div", { class: "toolbar" },
    h("button", { type: "button", class: "btn", onclick: () => downloadCSV(`summary-${std}.csv`, Object.entries(summary[std]).map(([k, v]) => ({ k, label: D[k]?.label || k, v })),
      [{ key: "k", label: "metric" }, { key: "label", label: "label" }, { key: "v", label: "value" }]) }, "Export summary statistics (CSV)")));
}

function showSegment(idx, complete, seg) {
  const key = seg.sequence.join(">");
  const hits = complete.filter((c) => c.seq.join(">").includes(key));
  openDrawer("Isnāds containing this segment", h("div", {},
    sequenceChain(idx, seg.sequence),
    h("p", {}, `${hits.length} distinct isnāds contain this segment.`),
    h("ul", { class: "list-plain" }, hits.map((c) => h("li", {}, chainLink(c.id), " ", sequenceChain(idx, c.seq, c.links, { highlight: new Set(seg.sequence) }))))));
}
