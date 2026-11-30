import { h } from "../util.js";
import { state, load, getIndex, navigate, nodeInfo } from "../store.js";
import { chartPanel } from "../charts.js";
import { openChain, openNarrator, openEdge } from "../common.js";

export async function render(el) {
  const [stats, summary, sources] = await Promise.all([load("stats"), load("summary"), load("sources")]);
  const idx = await getIndex();
  const std = state.standard;
  const S = stats[std], Sum = summary[std];
  const C = summary.confirmed, P = summary.provisional;
  const label = (id) => nodeInfo(idx, id).label;

  el.appendChild(h("div", { class: "view-head" }, h("div", {}, h("h2", {}, "Statistical Analysis"),
    h("p", {}, `Charts for the ${std} identity standard. Hover for values; select bars to open the underlying records. Every chart can be downloaded as PNG.`))));

  const grid = h("div", { class: "grid two" });
  el.appendChild(grid);
  const add = (p) => grid.appendChild(p);

  add(chartPanel({ title: "Total isnād occurrences vs. unique isnāds", labels: ["Occurrences", "Unique complete isnāds", "Unique core routes"],
    datasets: [{ label: "Confirmed", data: [C.occurrences, C.unique_complete, C.unique_core] }, { label: "Provisional", data: [P.occurrences, P.unique_complete, P.unique_core] }],
    filename: "occurrences-vs-unique", onClick: (i) => navigate(i === 0 ? "narrations" : "chains", i === 2 ? { level: "core" } : {}) }));
  add(chartPanel({ title: "Unique vs. duplicate occurrences (classified)", type: "doughnut",
    labels: ["First occurrence of a chain", "Duplicate occurrence"],
    datasets: [{ label: "Occurrences", data: [Sum.unique_complete_classified, Sum.duplicate_occurrences] }], filename: "unique-vs-duplicate",
    onClick: (i) => navigate("chains", { filter: i === 1 ? "confirmed-dup" : "single" }) }));
  add(chartPanel({ title: "Confirmed vs. unresolved chain classification", type: "doughnut",
    labels: ["Classified", "Incomplete", "Unnamed / descriptive reference", "Identity unresolved"],
    datasets: [{ label: "Occurrences", data: [S.classification.classified, S.classification.incomplete, S.classification.unresolved_reference, S.classification.identity_unresolved] }],
    filename: "classification", onClick: (i) => navigate(i === 3 ? "audit" : "chains", i === 3 ? { tab: "identity" } : { filter: i === 0 ? "" : "unresolved" }) }));
  add(chartPanel({ title: "Narrations with one vs. several isnāds", type: "doughnut",
    labels: ["One isnād", "Several isnāds", "No counted isnād"],
    datasets: [{ label: "Narrations", data: [Sum.narrations_single_isnad, Sum.narrations_multiple_isnad, Sum.narrations - Sum.narrations_single_isnad - Sum.narrations_multiple_isnad] }],
    filename: "single-vs-multiple", onClick: (i) => navigate("narrations", { filter: ["single", "multi", "none"][i] }) }));
  add(chartPanel({ title: "Isnād occurrences per narration", labels: S.occurrences_per_narration.map((d) => String(d.n)),
    datasets: [{ label: "Narrations", data: S.occurrences_per_narration.map((d) => d.narrations) }], filename: "occurrences-per-narration",
    onClick: (i) => navigate("narrations", { filter: S.occurrences_per_narration[i].n > 1 ? "multi" : "single" }) }));
  add(chartPanel({ title: "Unique isnāds per narration", labels: S.unique_per_narration.map((d) => String(d.n)),
    datasets: [{ label: "Narrations", data: S.unique_per_narration.map((d) => d.narrations) }], filename: "unique-per-narration" }));
  add(chartPanel({ title: "Distribution of isnād lengths", description: "Transmitter positions per occurrence (named or unnamed narrators including the collector).",
    labels: S.length_distribution.map((d) => String(d.length)), datasets: [{ label: "Occurrences", data: S.length_distribution.map((d) => d.occurrences) }], filename: "length-distribution" }));
  add(chartPanel({ title: "How often each unique isnād is recorded", labels: S.repetition_distribution.map((d) => `${d.occurrences}×`),
    datasets: [{ label: "Unique isnāds", data: S.repetition_distribution.map((d) => d.chains) }], filename: "repetition-distribution",
    onClick: (i) => navigate("chains", S.repetition_distribution[i].occurrences === 1 ? { occ: "1" } : { filter: "repeated" }) }));
  add(chartPanel({ title: "Number of books per unique isnād", labels: S.sources_per_chain.map((d) => String(d.sources)),
    datasets: [{ label: "Unique isnāds", data: S.sources_per_chain.map((d) => d.chains) }], filename: "sources-per-chain",
    onClick: (i) => navigate("chains", { src: String(Math.min(4, S.sources_per_chain[i].sources)) }) }));

  const folders = S.per_folder.filter((f) => f.narrations);
  el.appendChild(chartPanel({ title: "Narrations, occurrences and unique isnāds per folder", labels: folders.map((f) => f.folder), horizontal: true,
    datasets: [{ label: "Narrations", data: folders.map((f) => f.narrations) }, { label: "Isnād occurrences", data: folders.map((f) => f.occurrences) }, { label: "Unique isnāds", data: folders.map((f) => f.unique) }],
    filename: "per-folder", onClick: (i) => navigate("chains", { folder: folders[i].folder }) }));

  const books = sources.sources.filter((s) => s.stats[std]?.occurrences).sort((a, b) => b.stats[std].occurrences - a.stats[std].occurrences);
  el.appendChild(chartPanel({ title: "Total and distinct isnāds per hadith book", labels: books.map((b) => b.source_id), horizontal: true,
    datasets: [{ label: "Occurrences", data: books.map((b) => b.stats[std].occurrences) }, { label: "Distinct isnāds", data: books.map((b) => b.stats[std].unique_complete) }, { label: "Distinct core routes", data: books.map((b) => b.stats[std].unique_core) }],
    filename: "per-book", onClick: (i) => navigate("chains", { book: books[i].source_id }) }));
  el.appendChild(chartPanel({ title: "Source-exclusive vs. shared isnāds per book", labels: books.map((b) => b.source_id), horizontal: true, stacked: true,
    datasets: [{ label: "Exclusive", data: books.map((b) => b.stats[std].exclusive_chains) }, { label: "Shared with other books", data: books.map((b) => b.stats[std].shared_chains) }],
    filename: "exclusive-vs-shared", onClick: (i) => navigate("chains", { book: books[i].source_id }) }));

  const chains = await load("chains");
  const cmap = new Map(chains[std].complete.map((c) => [c.id, c]));
  const top = S.top_chains.map((id) => cmap.get(id)).filter((c) => c && c.n_occ > 1).slice(0, 15);
  const grid2 = h("div", { class: "grid two" });
  el.appendChild(grid2);
  grid2.appendChild(chartPanel({ title: "Most frequently recorded isnāds", empty: "No isnād is recorded more than once under this standard.",
    labels: top.map((c) => `${c.id} (${c.seq.length})`), horizontal: true, datasets: [{ label: "Occurrences", data: top.map((c) => c.n_occ) }, { label: "Books", data: top.map((c) => c.n_src) }],
    filename: "top-isnads", onClick: (i) => openChain(top[i].id) }));
  const tn = S.top_narrators.slice(0, 25);
  grid2.appendChild(chartPanel({ title: "Most frequently occurring narrators", labels: tn.map(([id]) => label(id)), horizontal: true,
    datasets: [{ label: "Appearances", data: tn.map(([, n]) => n) }, { label: "Distinct isnāds", data: tn.map(([, , c]) => c) }],
    filename: "top-narrators", onClick: (i) => openNarrator(tn[i][0]) }));
  const te = S.top_edges.slice(0, 20);
  el.appendChild(chartPanel({ title: "Most frequent transmission relationships (student → teacher)", labels: te.map(([a, b]) => `${label(a)} → ${label(b)}`), horizontal: true,
    datasets: [{ label: "Occurrences", data: te.map(([, , n]) => n) }, { label: "Distinct isnāds", data: te.map(([, , , c]) => c) }],
    filename: "top-relationships", onClick: (i) => openEdge(te[i][0], te[i][1]) }));

  const growth = stats.growth;
  if (growth.available && growth.points.length > 1) {
    el.appendChild(chartPanel({ title: "Growth of the collection (narration files in narrations/)", type: "line",
      description: `Reconstructed from the repository's git history${growth.shallow ? " (shallow history: early commits may be missing)" : ""}. Each point is a commit that changed narrations/.`,
      labels: growth.points.map((p) => p.date.slice(0, 10)), datasets: [{ label: "Narration files", data: growth.points.map((p) => p.files), fill: false, tension: 0.15 }],
      filename: "growth" }));
  } else {
    el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Growth of the collection"),
      h("p", { class: "muted" }, `Not shown: ${growth.reason || "no reliable history is available"}.`)));
  }
  el.appendChild(h("p", { class: "small muted" }, "The source overlap heatmap is in the Hadith Books & Sources section."));
}
