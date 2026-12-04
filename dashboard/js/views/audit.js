import { h, clear, fmt, chip, select, segmented, arabic, copyText, downloadJSON, normalise, searchInput } from "../util.js";
import { state, load, getIndex, nodeInfo, sourceTitle, navigate } from "../store.js";
import { DataTable } from "../table.js";
import { chainLink, narrationLink, narratorLink, fileLink, openChain, statusChip, sequenceChain, addToCompare } from "../common.js";

const TABS = [
  { value: "summary", label: "Provenance" },
  { value: "issues", label: "Issues" },
  { value: "identity", label: "Identity review" },
  { value: "matches", label: "Potential matches" },
  { value: "duplicates", label: "Duplicate evidence" },
  { value: "excluded", label: "Not counted separately" },
  { value: "incomplete", label: "Incomplete & unresolved" },
  { value: "method", label: "Methodology" },
];

export async function render(el, params) {
  const [quality, audit, summary, narrators] = await Promise.all([load("quality"), load("audit"), load("summary"), load("narrators")]);
  const idx = await getIndex();
  const m = state.manifest;
  let tab = TABS.some((t) => t.value === params.tab) ? params.tab : "summary";
  const body = h("div");

  el.appendChild(h("div", { class: "view-head" }, h("div", {}, h("h2", {}, "Data Quality & Deduplication Audit"),
    h("p", {}, "Everything needed to check the dashboard against the original files: what was read, what was counted, which occurrences were grouped and on what evidence, and which identifications are still pending scholarly review. Original narration files are never modified."))));
  el.appendChild(h("div", { class: "toolbar" }, segmented(TABS, tab, (v) => { tab = v; draw(); }, "Audit section"),
    h("span", { class: "grow" }),
    h("button", { type: "button", class: "btn small", onclick: () => downloadJSON("deduplication-audit.json", audit) }, "Export audit (JSON)"),
    h("button", { type: "button", class: "btn small", onclick: () => downloadJSON("data-quality.json", quality) }, "Export data quality (JSON)")));
  el.appendChild(body);

  function draw() {
    clear(body);
    ({ summary: drawSummary, issues: drawIssues, identity: drawIdentity, matches: drawMatches, duplicates: drawDuplicates,
       excluded: drawExcluded, incomplete: drawIncomplete, method: drawMethod })[tab]();
  }

  function drawSummary() {
    const c = m.counts, sc = summary.confirmed, sp = summary.provisional;
    body.appendChild(h("div", { class: "grid two" },
      h("section", { class: "panel" }, h("h3", {}, "Dataset provenance"),
        h("dl", { class: "kv" },
          h("dt", {}, "Generated"), h("dd", {}, `${m.generated_at} (UTC)`),
          h("dt", {}, "Commit"), h("dd", {}, m.commit?.url ? h("a", { href: m.commit.url, target: "_blank", rel: "noopener noreferrer" }, m.commit.sha) : (m.commit?.sha || "—"), m.commit?.subject ? h("div", { class: "muted small" }, m.commit.subject) : null),
          h("dt", {}, "Repository"), h("dd", {}, m.repository?.url ? h("a", { href: m.repository.url, target: "_blank", rel: "noopener noreferrer" }, m.repository.slug) : "—"),
          h("dt", {}, "Methodology version"), h("dd", {}, m.methodology_version),
          h("dt", {}, "Dataset version"), h("dd", {}, h("code", {}, m.dataset_version)),
          h("dt", {}, "Directory read"), h("dd", {}, h("code", {}, "narrations/"), " only (plus dashboard/config for scholarly decisions)"))),
      h("section", { class: "panel" }, h("h3", {}, "What was read and counted"),
        h("dl", { class: "kv" },
          h("dt", {}, "Files discovered"), h("dd", {}, `${fmt(c.files_discovered)} (${fmt(c.readme_files)} README metadata files)`),
          h("dt", {}, "Narration records parsed"), h("dd", {}, `${fmt(c.records_parsed)} of ${fmt(c.narration_files)}`),
          h("dt", {}, "Files not parsed"), h("dd", {}, fmt(c.files_not_parsed)),
          h("dt", {}, "Recorded routes"), h("dd", {}, fmt(c.occurrences_recorded)),
          h("dt", {}, "Counted occurrences"), h("dd", {}, fmt(c.occurrences_counted)),
          h("dt", {}, "Classified (confirmed / provisional)"), h("dd", {}, `${fmt(sc.occurrences_classified)} / ${fmt(sp.occurrences_classified)}`),
          h("dt", {}, "Unresolved (confirmed / provisional)"), h("dd", {}, `${fmt(sc.occurrences_unresolved)} / ${fmt(sp.occurrences_unresolved)}`),
          h("dt", {}, "Issues"), h("dd", {}, `${fmt(summary.quality.errors)} errors · ${fmt(summary.quality.warnings)} warnings · ${fmt(c.issues - summary.quality.errors - summary.quality.warnings)} notes`),
          h("dt", {}, "Arrow chains in commentary"), h("dd", {}, `${fmt(quality.commentary_chain_lines)} lines outside Isnad Flow sections (comparisons and notes; not counted)`)))),
      h("section", { class: "panel" }, h("h3", {}, "Issue categories"),
        h("ul", {},
          h("li", {}, h("strong", {}, "Data errors"), " — problems in a file that should be corrected (e.g. unbalanced brackets, missing extension): ", fmt(quality.counts.by_category["data-error"] || 0)),
          h("li", {}, h("strong", {}, "Needs review"), " — the dashboard could not decide automatically (ambiguous identities, chain lists that do not align): ", fmt(quality.counts.by_category["needs-review"] || 0)),
          h("li", {}, h("strong", {}, "Scholarly features"), " — legitimate properties of the sources (incomplete chains, reconstructed routes, chains reproduced from another book). They are reported for transparency, not as errors: ", fmt(quality.counts.by_category["scholarly-feature"] || 0)))));
  }

  function drawIssues() {
    const f = { sev: "", cat: "", code: "", q: "" };
    const codes = Object.keys(quality.counts.by_code).sort();
    const table = new DataTable({
      columns: [
        { key: "severity", label: "Severity", render: (i) => chip(i.severity, i.severity === "error" ? "danger" : i.severity === "warning" ? "warn" : "") },
        { key: "category", label: "Category" },
        { key: "code", label: "Code", render: (i) => h("code", { class: "small" }, i.code) },
        { key: "narration_id", label: "Narration", render: (i) => (i.narration_id && idx.narrations.has(i.narration_id) ? narrationLink(i.narration_id) : (i.narration_id || "—")) },
        { key: "message", label: "Message" },
        { key: "path", label: "File", render: (i) => (i.path ? fileLink(i.path, i.line, i.line ? `line ${i.line}` : "open") : "—") },
      ], rows: [], rowKey: (i) => `${i.code}|${i.path}|${i.line}|${i.message}`, exportName: "data-quality-issues" });
    const refresh = () => {
      const q = normalise(f.q);
      table.setRows(quality.issues.filter((i) => (!f.sev || i.severity === f.sev) && (!f.cat || i.category === f.cat) && (!f.code || i.code === f.code) && (!q || normalise(`${i.message} ${i.path} ${i.narration_id}`).includes(q))));
    };
    body.appendChild(h("section", { class: "panel" }, h("div", { class: "toolbar" },
      select([{ value: "", label: "All severities" }, ...["error", "warning", "info"].map((s) => ({ value: s, label: s }))], "", (v) => { f.sev = v; refresh(); }),
      select([{ value: "", label: "All categories" }, ...["data-error", "needs-review", "scholarly-feature"].map((s) => ({ value: s, label: s }))], "", (v) => { f.cat = v; refresh(); }),
      select([{ value: "", label: "All codes" }, ...codes.map((s) => ({ value: s, label: `${s} (${quality.counts.by_code[s]})` }))], "", (v) => { f.code = v; refresh(); }),
      h("span", { class: "grow" }, searchInput("Search messages…", (v) => { f.q = v; refresh(); }))), table.el));
    refresh();
    if (quality.skipped_files.length) body.appendChild(h("section", { class: "panel" }, h("h3", {}, "Files not parsed as narrations"),
      h("ul", {}, quality.skipped_files.map((s) => h("li", {}, h("code", {}, s.path), ` — ${s.reason}`)))));
  }

  // A ready-to-complete stanza for dashboard/config/narrator_identities.toml.  A short or common
  // form is always scoped to its records; the evidence is left for the researcher to write
  // (an identification without evidence is not applied by the build).
  function tomlFor(row) {
    const q = (v) => `"${String(v).replace(/\\/g, "\\\\").replace(/"/g, '\\"')}"`;
    const scoped = ["  [[identity.scoped]]", `  forms = [${q(row.form)}]`, `  records = [${row.records.map(q).join(", ")}]`,
      '  status = "accepted"', '  basis = "editorial"', '  evidence = "…"'];
    if (/^N\d{6}$/.test(row.suggested_identity || "")) {
      return [`# If this is ${row.suggested_display || row.suggested_full_name} (${row.suggested_identity}): paste under the [[identity]] with that id`,
        ...scoped].join("\n");
    }
    const lines = ["[[identity]]", 'id = "N1…"   # next free ID: python3 dashboard/scripts/suggest_register_entries.py --next-id',
      'name = "…"   # the fuller, unambiguous name'];
    if (row.arabic) lines.push(`arabic = ${q(row.arabic)}`);
    lines.push('status = "accepted"', 'basis = "editorial"', 'evidence = "…"', ...scoped);
    return lines.join("\n");
  }

  function drawIdentity() {
    body.appendChild(h("div", { class: "note prov" },
      "These written name forms are short (one component) or very common two-part names that their records do not expand, so the confirmed standard keeps them separate per record. ",
      "Rows are ranked by the number of isnād occurrences affected. To confirm an identification, copy the suggested entry into ",
      h("code", {}, "dashboard/config/narrator_identities.toml"), ", add your evidence and commit; the next build applies it everywhere. ",
      "Use the records list for forms such as “Ibrāhīm” that denote different people in different chains."));
    const rows = audit.identity_review;
    body.appendChild(h("section", { class: "panel" }, new DataTable({
      columns: [
        { key: "form", label: "Written form", render: (r) => h("div", {}, h("strong", {}, r.form), r.arabic ? h("div", {}, arabic(r.arabic)) : null) },
        { key: "occurrences", label: "Occurrences affected", num: true },
        { key: "classification_gain", label: "Would become classified", num: true, title: "Occurrences for which this is the only unresolved element" },
        { key: "records", label: "Records", sortable: false, render: (r) => h("div", { class: "chips" }, r.records.slice(0, 8).map((x) => narrationLink(x)), r.records.length > 8 ? chip(`+${r.records.length - 8}`) : null), csv: (r) => r.records.join("; ") },
        { key: "suggested_display", label: "Provisional identification", render: (r) => r.suggested_identity
          ? h("div", {}, narratorLink(idx, r.suggested_identity, r.suggested_full_name || r.suggested_display), r.ambiguous_mentions ? h("div", {}, chip(`${r.ambiguous_mentions} ambiguous mention(s)`, "warn")) : null)
          : (r.ambiguous_mentions ? chip("several candidates", "warn") : chip("no identified narrator matches", "")), csv: (r) => r.suggested_full_name || "" },
        { key: "toml", label: "Register entry", sortable: false, csv: (r) => tomlFor(r), render: (r) => h("button", { type: "button", class: "btn small", onclick: () => copyText(tomlFor(r)) }, "Copy TOML") },
      ], rows, rowKey: (r) => r.form, initialSort: { key: "occurrences", dir: "desc" }, exportName: "identity-review-queue",
      expand: (r) => h("pre", { class: "snippet" }, tomlFor(r)) }).el));
  }

  function drawMatches() {
    body.appendChild(h("p", { class: "small muted" }, "Potential identity matches accepted only by the provisional standard, each with its reason. Block a wrong match with a [[distinct]] entry in dashboard/config/narrator_identities.toml."));
    body.appendChild(h("section", { class: "panel" }, h("h3", {}, `Potential identity matches (${fmt(narrators.potential_links.length)})`), new DataTable({
      columns: [
        { key: "a", label: "Name", render: (l) => narratorLink(idx, l.a), csv: (l) => nodeInfo(idx, l.a).label },
        { key: "b", label: "Matched with", render: (l) => narratorLink(idx, l.b), csv: (l) => nodeInfo(idx, l.b).label },
        { key: "reason", label: "Reason" },
        { key: "detail", label: "Detail" },
        { key: "context", label: "Shared transmitters", num: true },
        { key: "scope", label: "Record", sortable: false, render: (l) => { const i = idx.identities.get(l.a); return i?.narration_id ? narrationLink(i.narration_id) : "—"; }, csv: (l) => idx.identities.get(l.a)?.narration_id || "" },
      ], rows: narrators.potential_links, rowKey: (l) => `${l.a}|${l.b}`, initialSort: { key: "reason", dir: "asc" }, exportName: "potential-identity-matches" }).el));
    const amb = narrators.ambiguous.filter((a) => a.candidate_count > 1);
    body.appendChild(h("section", { class: "panel" }, h("h3", {}, `Ambiguous identities (${fmt(amb.length)})`),
      h("p", { class: "small muted" }, "Name forms that agree with several identified narrators where transmitter context does not decide. They are never merged automatically."),
      amb.length ? h("ul", { class: "list-plain" }, amb.map((a) => h("li", {}, h("strong", {}, a.form), " in ", narrationLink(a.record), ": candidates ",
        a.candidates.map((c, i) => [i ? ", " : "", narratorLink(idx, c)])))) : h("p", { class: "muted" }, "None.")));
  }

  function drawDuplicates() {
    body.appendChild(h("p", { class: "small muted" }, "Confirmed duplicate groups (confirmed standard): occurrences that resolve to the same narrator identities in the same order. Each position shows the names exactly as written in every occurrence, so the grouping can be checked against the files."));
    if (!audit.duplicate_groups.length) body.appendChild(h("p", { class: "muted" }, "No confirmed duplicate groups."));
    for (const g of audit.duplicate_groups) {
      body.appendChild(h("section", { class: "panel" },
        h("header", {}, h("h3", {}, chainLink(g.chain)), h("span", { class: "chips" }, Object.entries(g.sources).map(([s, n]) => chip(`${s} ×${n}`)))),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "#"), h("th", {}, "Identity"), h("th", {}, "Status"), ...g.occurrences.map((o) => h("th", {}, o)))),
          h("tbody", {}, g.positions.map((p, i) => h("tr", {}, h("td", {}, i + 1), h("td", {}, narratorLink(idx, p.identity, p.display)), h("td", {}, statusChip(p.status)),
            ...g.occurrences.map((o) => h("td", {}, p.forms[o] || "—"))))))),
        h("div", { class: "toolbar", style: { marginTop: "8px" } }, h("button", { type: "button", class: "btn small", onclick: () => openChain(g.chain) }, "Open occurrences"))));
    }
    body.appendChild(h("section", { class: "panel" }, h("h3", {}, `Potential duplicates (${fmt(audit.potential_duplicates.length)})`),
      audit.potential_duplicates.length ? h("ul", { class: "list-plain" }, audit.potential_duplicates.map((p) => h("li", {},
        p.confirmed_chains.map((c, i) => [i ? " ≟ " : "", chainLink(c)]), " ", p.incomplete ? chip("incomplete", "warn") : chip("identity review", "prov"),
        h("div", { class: "small muted" }, p.differences.map((d) => `position ${d.position + 1}: ${d.displays.join(" / ")}`).join("; ")),
        h("button", { type: "button", class: "btn small", onclick: () => { addToCompare(p.confirmed_chains[0]); addToCompare(p.confirmed_chains[1]); } }, "Compare")))) : h("p", { class: "muted" }, "None.")));
  }

  function drawExcluded() {
    body.appendChild(h("p", { class: "small muted" }, "Routes recorded in a file but not counted as a separate occurrence because they repeat a source occurrence that is already counted (a chain reproduced from another record, or a second file with the same narration ID). They remain fully traceable here."));
    body.appendChild(h("section", { class: "panel" }, new DataTable({
      columns: [
        { key: "occurrence", label: "Route", render: (e) => h("code", {}, e.occurrence) },
        { key: "narration_id", label: "Narration", render: (e) => narrationLink(e.narration_id) },
        { key: "reason", label: "Reason" },
        { key: "path", label: "File", render: (e) => fileLink(e.path) },
      ], rows: audit.excluded_occurrences, rowKey: (e) => e.occurrence, exportName: "not-counted-separately" }).el));
  }

  function drawIncomplete() {
    const std = state.standard, key = std === "confirmed" ? "c" : "p";
    const rows = [...idx.occurrences.values()].filter((o) => o.counted && !o[key].classified).map((o) => ({
      id: o.id, narration: o.narration_id, source: o.source,
      reason: o[key].incomplete ? "incomplete (omitted link or contextual chain)" : o[key].unresolved_reference ? "unnamed narrator / descriptive reference"
        : `identity unresolved: ${o[key].unresolved_positions.map((p) => o.m[p].n).join(", ")}`,
      flags: o.flags.join(", "), o }));
    body.appendChild(h("section", { class: "panel" }, h("h3", {}, `Unresolved occurrences under the ${std} standard (${fmt(rows.length)})`),
      new DataTable({
        columns: [
          { key: "id", label: "Occurrence", render: (r) => h("code", { class: "small" }, r.id) },
          { key: "narration", label: "Narration", render: (r) => narrationLink(r.narration) },
          { key: "source", label: "Book" },
          { key: "reason", label: "Why unresolved" },
          { key: "flags", label: "Flags" },
          { key: "chain", label: "Chain", sortable: false, csv: (r) => r.o.m.map((m) => m.n).join(" > "), render: (r) => h("span", { class: "small" }, r.o.m.map((m) => m.n).join(" → ")) },
        ], rows, exportName: `unresolved-occurrences-${std}` }).el));
  }

  function drawMethod() {
    body.appendChild(h("section", { class: "panel" }, h("h3", {}, "Deduplication methodology (summary)"),
      h("ol", {},
        h("li", {}, "Only narrations/ is read. README files are folder metadata; every other Markdown file is one narration record identified by its Narration ID."),
        h("li", {}, "Each line of an Isnad Flow section is one recorded chain statement. Coupled narrators (“A / B”, “A and B”, bracketed parallel branches) are expanded into the routes the statement explicitly attests; each route is an occurrence."),
        h("li", {}, "Routes that reproduce another record's chain (stated in the flow note) and second files with the same Narration ID are linked to the counted occurrence rather than counted again."),
        h("li", {}, "Narrator identity — confirmed standard: identical specific name forms (orthographic variants such as ʿUrwa/ʿUrwah are the same form); in-record documentation (bracketed expansions, parenthetical names, the record's numbered chain of transmission, the record's Compiler field); full structural agreement of three or more name components with exactly one longer form; and the scholarly register. Short or very common names are kept separate per record."),
        h("li", {}, "Provisional standard: additionally accepts potential matches — diacritic-insensitive spelling, identical name components, identical Arabic, near-identical spelling, a short form agreeing with exactly one identified narrator, or the candidate sharing a teacher or student (direction-aware) — each recorded with its reason."),
        h("li", {}, "A unique complete isnād is a distinct ordered sequence of narrator identities (citation links marked). Its identifier is a hash of that sequence and does not depend on book, file, folder or reference."),
        h("li", {}, "A core route removes only the documented compiler-side segment. Incomplete chains keep gap markers and are never merged with complete chains."),
        h("li", {}, "Duplicate occurrences = classified occurrences − unique classified isnāds; duplication rate = duplicates ÷ classified × 100. Unresolved occurrences are reported separately.")),
      h("p", {}, `Methodology version ${m.methodology_version}. The full documentation with worked examples is in dashboard/README.md.`)));
  }

  draw();
}
