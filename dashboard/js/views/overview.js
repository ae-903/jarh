import { h, fmt, pct, infoButton } from "../util.js";
import { state, load, navigate, getIndex } from "../store.js";
import { openChain } from "../common.js";

export function statCard(def, value, { alt = null, sub = null, onClick = null, label = null } = {}) {
  const tag = onClick ? "button" : "div";
  const card = h(tag, { class: "card", type: onClick ? "button" : null, onclick: onClick || null,
    title: onClick ? "Open the matching records" : null },
    h("div", { class: "k" }, h("span", {}, label || def?.label || ""), infoButton(def)),
    h("div", { class: "v" }, value, alt !== null && alt !== undefined ? h("span", { class: "alt", title: "Other identity standard" }, alt) : null),
    sub ? h("div", { class: "sub" }, sub) : null);
  return card;
}

export async function render(el) {
  const [summary, manifest, chains] = await Promise.all([load("summary"), Promise.resolve(state.manifest), load("chains")]);
  const D = summary.definitions;
  const std = state.standard;
  const other = std === "confirmed" ? "provisional" : "confirmed";
  const S = summary[std], O = summary[other];
  const otherLabel = other === "confirmed" ? "confirmed" : "provisional";
  const potentialGroups = chains.provisional.complete.filter((c) => (c.confirmed_members || []).length > 1).length;

  el.appendChild(h("div", { class: "view-head" },
    h("div", {}, h("h2", {}, "Overview"),
      h("p", {}, "Every figure is calculated from the current contents of the repository's narrations/ directory. ",
        "An isnād occurrence is one recorded transmission chain; a unique isnād is a distinct ordered sequence of narrators, counted once however many books, files or folders contain it."))));

  el.appendChild(h("div", { class: `note${std === "provisional" ? " prov" : ""}` },
    std === "confirmed"
      ? ["Showing the ", h("strong", {}, "confirmed"), " standard: narrators are treated as the same person only when the name is identical and specific, or the record (or the scholarly register) documents the identification. ",
         `${fmt(S.occurrences_unresolved)} of ${fmt(S.occurrences)} occurrences contain an element whose identity is not established, so the unique count is conservative (an upper bound). `,
         "Switch to Provisional (top right) to see the figures if the pending potential matches are accepted."]
      : ["Showing the ", h("strong", {}, "provisional"), " standard: potential identity matches (spelling variants, short names that match exactly one identified narrator, transmitter context) are accepted. ",
         "These figures are estimates that require scholarly review; the confirmed figures remain the authoritative count."]));

  // ------------------------------------------------------------ hero
  el.appendChild(h("div", { class: "hero", style: { marginTop: "16px" } },
    h("div", { class: "hero-card accent" },
      h("div", { class: "k" }, "Total isnād occurrences", infoButton(D.occurrences)),
      h("div", { class: "v" }, fmt(S.occurrences)),
      h("div", { class: "sub" }, `${fmt(S.occurrences_recorded)} recorded routes in ${fmt(S.narrations)} narration records; ${fmt(S.occurrences_excluded)} ${S.occurrences_excluded === 1 ? "repeats" : "repeat"} an already counted source occurrence.`)),
    h("div", { class: `hero-card ${std === "provisional" ? "prov" : "accent"}` },
      h("div", { class: "k" }, "Unique complete isnāds", infoButton(D.unique_complete)),
      h("div", { class: "v" }, fmt(S.unique_complete)),
      h("div", { class: "sub" }, `${fmt(O.unique_complete)} under the ${otherLabel} standard · ${fmt(S.duplicate_occurrences_all)} occurrence${S.duplicate_occurrences_all === 1 ? " repeats" : "s repeat"} an existing chain`)),
    h("div", { class: `hero-card ${std === "provisional" ? "prov" : "accent"}` },
      h("div", { class: "k" }, "Unique core transmission routes", infoButton(D.unique_core)),
      h("div", { class: "v" }, fmt(S.unique_core)),
      h("div", { class: "sub" }, `${fmt(O.unique_core)} under the ${otherLabel} standard · documented for ${fmt(S.occurrences_with_core)} of ${fmt(S.occurrences)} occurrences`))));

  // ------------------------------------------------------------ headline cards
  const go = (view, params) => () => navigate(view, params);
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Headline figures"),
    h("div", { class: "cards" },
      statCard(D.narrations, fmt(S.narrations), { onClick: go("narrations") }),
      statCard(D.duplicate_occurrences, fmt(S.duplicate_occurrences), { alt: fmt(O.duplicate_occurrences), sub: `classified occurrences only; ${fmt(S.duplicate_occurrences_all)} counting all`, onClick: go("chains", { filter: "repeated" }) }),
      statCard(D.cross_source_chains, fmt(S.cross_source_chains), { alt: fmt(O.cross_source_chains), onClick: go("chains", { filter: "cross" }) }),
      statCard(D.source_exclusive_chains, fmt(S.source_exclusive_chains), { alt: fmt(O.source_exclusive_chains), sub: "exclusive within this collection only", onClick: go("chains", { filter: "exclusive" }) }),
      statCard(D.narrators_identified, fmt(S.narrators_identified), { alt: fmt(O.narrators_identified), sub: `${fmt(S.narrators_unresolved_references)} unresolved name references`, onClick: go("narrators") }),
      statCard(D.sources, fmt(manifest.counts.sources), { label: "Hadith books / sources", onClick: go("sources") }),
      statCard(D.occurrences_classified, fmt(S.occurrences_classified), { alt: fmt(O.occurrences_classified), sub: `${fmt(S.occurrences_unresolved)} unresolved`, onClick: go("chains", { filter: "unresolved" }) }),
      statCard({ label: "Potential duplicate isnāds", description: "Groups of distinct confirmed isnāds that become identical if the pending potential identity matches are accepted. They require scholarly review." },
        fmt(potentialGroups), { onClick: go("chains", { filter: "potential" }) }))));

  // ------------------------------------------------------------ additional statistics
  const lengthExample = (occId) => async () => {
    const idx = await getIndex();
    const o = idx.occurrences.get(occId);
    if (o) openChain(o[state.standard === "confirmed" ? "c" : "p"].chain);
  };
  const cards = [
    [D.distinct_once, S.distinct_once, O.distinct_once, go("chains", { occ: "1" })],
    [D.distinct_repeated, S.distinct_repeated, O.distinct_repeated, go("chains", { filter: "repeated" })],
    [D.distinct_sources_2, S.distinct_sources_2, O.distinct_sources_2, go("chains", { src: "2" })],
    [D.distinct_sources_3, S.distinct_sources_3, O.distinct_sources_3, go("chains", { src: "3" })],
    [D.distinct_sources_4plus, S.distinct_sources_4plus, O.distinct_sources_4plus, go("chains", { src: "4" })],
    [D.repeated_within_source_chains, S.repeated_within_source_chains, O.repeated_within_source_chains, go("chains", { filter: "within" })],
    [D.repeated_across_sources_chains, S.repeated_across_sources_chains, O.repeated_across_sources_chains, go("chains", { filter: "cross" })],
    [D.occurrences_incomplete, S.occurrences_incomplete, null, go("chains", { filter: "incomplete" })],
    [D.occurrences_identity_unresolved, S.occurrences_identity_unresolved, O.occurrences_identity_unresolved, go("audit", { tab: "identity" })],
    [D.occurrences_unresolved_reference, S.occurrences_unresolved_reference, null, go("chains", { filter: "unresolved" })],
    [D.occurrences_abbreviated, S.occurrences_abbreviated, null, go("chains", { filter: "abbreviated" })],
    [D.narrations_single_isnad, S.narrations_single_isnad, null, go("narrations", { filter: "single" })],
    [D.narrations_multiple_isnad, S.narrations_multiple_isnad, null, go("narrations", { filter: "multi" })],
    [D.narrations_without_isnad, S.narrations_without_isnad, null, go("narrations", { filter: "none" })],
    [D.relationships_total, S.relationships_total, null, go("statistics")],
    [D.relationships_distinct, S.relationships_distinct, O.relationships_distinct, go("statistics")],
    [D.length_mean, fmt(S.length_mean, 2), null, go("statistics")],
    [D.length_median, fmt(S.length_median, 1), null, go("statistics")],
    [D.length_min, S.length_min, null, lengthExample(S.length_min_example), `e.g. ${S.length_min_example}`],
    [D.length_max, S.length_max, null, lengthExample(S.length_max_example), `e.g. ${S.length_max_example}`],
    [D.occurrences_per_narration, fmt(S.occurrences_per_narration, 2), null, go("narrations")],
    [D.unique_per_narration, fmt(S.unique_per_narration, 2), fmt(O.unique_per_narration, 2), go("narrations")],
    [D.occurrences_per_unique, fmt(S.occurrences_per_unique, 3), fmt(O.occurrences_per_unique, 3), go("chains")],
    [D.duplication_rate, pct(S.duplication_rate), pct(O.duplication_rate), go("unique")],
    [D.unique_chain_ratio, pct(S.unique_chain_ratio), pct(O.unique_chain_ratio), go("unique")],
    [D.additional_source_attestations, S.additional_source_attestations, O.additional_source_attestations, go("chains", { filter: "cross" })],
    [D.chains_differing_only_compiler_side, S.chains_differing_only_compiler_side, O.chains_differing_only_compiler_side, go("unique")],
    [D.occurrences_core_undetermined, S.occurrences_core_undetermined, null, go("audit", { tab: "issues" })],
    [D.occurrences_excluded, S.occurrences_excluded, null, go("audit", { tab: "excluded" })],
    [D.records_with_issues, summary.quality.records_with_issues, null, go("audit", { tab: "issues" }), `${fmt(summary.quality.issues)} notes and issues in total`],
  ];
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "Additional statistics"),
    h("p", { class: "small muted" }, "Smaller figures in amber show the other identity standard. Select a card to open the matching records."),
    h("div", { class: "cards" }, cards.map(([def, v, alt, onClick, sub]) =>
      statCard(def, typeof v === "number" ? fmt(v) : v, { alt: alt === null || alt === undefined ? null : (typeof alt === "number" ? fmt(alt) : alt), onClick, sub })))));

  // ------------------------------------------------------------ how to read
  el.appendChild(h("section", { class: "panel" }, h("h3", {}, "How to read these numbers"),
    h("ul", {},
      h("li", {}, h("strong", {}, "Occurrences vs. unique isnāds. "), "If one chain is recorded in five books it is five occurrences but one unique isnād. A chain is identified by the ordered narrator identities only — never by book, file, folder or citation format."),
      h("li", {}, h("strong", {}, "Complete isnāds vs. core routes. "), "A complete isnād includes the collector who records it. The core route removes only the compiler-side segment that each record's own numbered chain of transmission excludes, so two books transmitting the same route through different collectors share one core route. Chains whose compiler-side boundary is not documented receive no core route."),
      h("li", {}, h("strong", {}, "Coupled narrators. "), "“A / B”, “A and B” or bracketed parallel branches in a flow are explicitly attested parallel routes; each is counted as its own occurrence. No route is created by combining branches that a record does not state."),
      h("li", {}, h("strong", {}, "Incomplete chains "), "(omitted links, unnamed narrators) are never merged with complete chains; they are reported separately."),
      h("li", {}, h("strong", {}, "Source-exclusive "), "means exclusive within this collection, not across all hadith literature.")),
    h("p", { class: "small" }, "Full methodology: see dashboard/README.md in the repository, or the Data Quality & Audit section.")));
}
