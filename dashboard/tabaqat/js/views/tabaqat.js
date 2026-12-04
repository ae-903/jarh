// Ṭabaqāt view: the narrators of the study, one generation per row.
import { h, fmt, infoButton } from "../../../js/util.js";
import { db, examplePath, STATE_SHORT, STATE_ORDER, stateLabel, listWords } from "../data.js";
import { update, linkTo } from "../state.js";
import { put, mixed, extLink, quote, plural, narratorCard, narratorButton, exportButtons, NARRATOR_COLUMNS, emptyBox,
         fileLink } from "../ui.js";

const STATE_NOTES = {
  proposed: "The entry is quoted and the quotation was checked, but namesakes exist and the choice of entry rests on context in this study. "
    + "A researcher confirms it by changing one word (proposed → accepted) in dashboard/config/tabaqat.toml.",
  disputed: "The source prints more than one reading of the generation, or sources disagree. Every reading is kept and none is chosen until a researcher settles it.",
  ambiguous: "Several entries of the source could be meant and nothing recorded here decides between them. The candidate entries are listed in the profile.",
  "no-statement": "An entry was found and is quoted in the profile, but it states no generation.",
  "no-entry": "No entry was found in the scheme's source under the name forms that were searched. The scheme closes with its twelfth generation, so later narrators stand outside it; "
    + "an earlier narrator may be absent from the source or listed under a form that was not searched. Each profile records the searches that were run.",
  awaiting: "Not yet looked up in the scheme's source.",
};
const AUTO_OPEN_LIMIT = 80;

function tile(label, value, info, sub, cls = "") {
  return h("div", { class: `hero-card ${cls}`.trim() },
    h("div", { class: "k" }, h("span", {}, label), infoButton(info)),
    h("div", { class: "v" }, fmt(value)),
    h("div", { class: "sub" }, sub));
}

function tiles(f) {
  const t = db.tab, m = t.metrics, s = m.states;
  const ann = Object.values(m.annotations).reduce((a, b) => a + b, 0);
  const open = t.state_groups.awaiting.filter((k) => s[k]).map((k, i) => [i ? " · " : "",
    h("a", { href: linkTo("narrators", { st: k }) }, `${fmt(s[k])} ${STATE_SHORT[k]}`)]);
  const silent = t.state_groups.source_silent.filter((k) => s[k]).map((k, i) => [i ? " · " : "",
    h("a", { href: linkTo("narrators", { st: k }) }, `${fmt(s[k])} ${STATE_SHORT[k]}`)]);
  return h("div", { class: "hero tiles", role: "group", "aria-label": `Headline figures${f.active.length ? " for the whole dataset (filters do not change them)" : ""}` },
    tile("Identified narrators", m.narrators,
      { label: "Identified narrators", description: "Distinct people: accepted entries of the narrator register with at least one resolved mention in the recorded routes. Aliases and spellings never add people, and unresolved mentions are not people.", formula: "count(distinct accepted canonical IDs that occur)" },
      [h("div", {}, `${fmt(m.mentions.resolved)} resolved mentions of ${fmt(m.register.identities)} register entries`),
        h("div", {}, `${fmt(m.register.without_occurrence)} entries have no occurrence and are not counted`)], "accent"),
    tile("Assigned ṭabaqa", m.assigned,
      { label: "Assigned ṭabaqa", description: "Narrators whose generation is stated in the scheme's source, with the entry quoted, the quotation checked against the source, and no doubt about which entry is theirs.", formula: "state = assigned" },
      [h("div", {}, `${fmt(m.narrators ? (100 * m.assigned) / m.narrators : 0, 0)}% of the identified narrators`),
        h("div", {}, "each with the quoted entry of the source")]),
    tile("Awaiting classification", m.awaiting_classification,
      { label: "Awaiting classification", description: "Narrators for whom a decision is still owed: a proposed entry to confirm, a disputed reading to settle, an undecided choice between namesakes, or a lookup not yet made. Narrators for whom the source gives no generation are listed apart.", formula: "proposed + disputed + undecided + not looked up" },
      [h("div", {}, open.length ? open : "nothing is awaiting a decision"),
        h("div", {}, `${fmt(m.no_generation_in_source)} more have no generation in the source: `, silent)]),
    tile("Documentary narration records", m.records,
      { label: "Documentary narration records", description: "One record is one narration file. The supplementary lists annotate records and never add to their number; a route reproduced from another record is shown and labelled but is not independent evidence.", formula: "count(narration files)" },
      [h("div", {}, `${fmt(m.routes)} recorded routes: ${fmt(m.routes_independent)} independent, ${fmt(m.routes_borrowed)} reproduced`),
        h("div", {}, `${fmt(ann)} supplementary annotations on ${fmt(m.annotated_records)} records (not counted as records)`)]));
}

function explainer() {
  const t = db.tab;
  const ex = examplePath();
  const anchor = t.anchor ? t.anchor.short : "the anchor";
  let example = null;
  if (ex.ids.length >= 2 && ex.route) {
    const parts = [anchor];
    ex.ids.forEach((id, i) => parts.push(" → ", narratorButton(id), ` (level ${i + 1})`));
    example = h("span", {}, " For example, in ", h("a", { href: linkTo("routes", { rec: ex.route.nid }) }, ex.route.nid),
      ", reading in the direction the report was passed on: ", parts, ".");
  }
  return h("div", { class: "note explainer" },
    h("p", {}, h("strong", {}, "Ṭabaqa"), " is the generation of a narrator in the named scheme. It belongs to the person and comes from a quoted source. ",
      h("strong", {}, "Transmission level"), ` is the number of steps a narrator stands from ${anchor} in one recorded route. It belongs to the route, so the same narrator can stand at different levels in different routes.`,
      example),
    h("p", { class: "small" }, "A generation is a matter of chronology. Nothing here ranks narrators by reliability, and the rows are not coloured by generation."));
}

function schemePanel() {
  const s = db.scheme;
  if (!s) {
    return h("div", { class: "note warn" }, "No ṭabaqa scheme is configured in dashboard/config/tabaqat.toml, so no generation can be shown.");
  }
  return h("details", { class: "panel scheme" },
    h("summary", {}, h("strong", {}, s.title), h("span", { class: "muted" }, " — the scheme, its source and how the classifications were checked")),
    h("dl", { class: "kv" },
      h("dt", {}, "Work"), h("dd", {}, h("span", { class: "ar", lang: "ar", dir: "rtl" }, s.arabic_title), ` — ${s.author}`),
      h("dt", {}, "Text used"), h("dd", {}, `${s.library}. ${s.edition}`),
      h("dt", {}, "State of the text"), h("dd", {}, mixed(s.text_note)),
      h("dt", {}, "Definitions"), h("dd", {}, "Quoted in each row from ", h("span", { class: "ar-inline", lang: "ar", dir: "rtl" }, s.definitions_citation), ` (${s.definitions_library}). `,
        extLink(s.definitions_url, "Open the page")),
      h("dt", {}, "Not the twelve ranks"), h("dd", {}, mixed(s.ranks_note), " ", extLink(s.ranks_url, "Open the page with the ranks")),
      h("dt", {}, "Dates of death"), h("dd", {}, quote(s.death_rule), h("p", { class: "small" }, mixed(s.death_rule_gloss), ` (printed p. ${s.death_rule_page}) `,
        extLink(s.death_rule_url, "Open the page"))),
      h("dt", {}, "Brackets"), h("dd", {}, mixed(s.brackets_note)),
      h("dt", {}, "English wording"), h("dd", {}, mixed(s.gloss_note)),
      h("dt", {}, "Checked"), h("dd", {}, `Every quotation was compared with the library's text on ${s.checked}. `,
        "A classification counts as assigned only when the quoted entry certainly belongs to the narrator; where namesakes exist it stays proposed until a researcher confirms it.")),
    db.tab.other_schemes.length ? h("p", { class: "small muted" }, `Other schemes configured: ${db.tab.other_schemes.map((x) => x.title).join(", ")}.`) : null);
}

function previewNames(list, max = 4) {
  if (!list.length) return "";
  const names = list.slice(0, max).map((n) => n.name);
  return list.length > max ? `${names.join(", ")} and ${list.length - max} more` : listWords(names);
}

// One expandable row.  `total` is the unfiltered number, `list` the narrators that match the filters.
function row({ key, badge, title, kicker, total, list, scale, filtered, open, body, onToggle }) {
  const bodyId = `gen-body-${key}`;
  const content = h("div", { class: "gen-body", id: bodyId, hidden: !open });
  let built = false;
  const build = () => { if (!built) { built = true; put(content, ...body()); } };
  if (open) build();
  const chevron = h("span", { class: "gen-chevron", "aria-hidden": "true" }, "▸");
  const btn = h("button", { type: "button", class: "gen-head", "aria-expanded": String(open), "aria-controls": bodyId, "data-focus-key": `gen:${key}` },
    h("span", { class: "gen-num", "aria-hidden": "true" }, badge),
    h("span", { class: "gen-text" },
      h("span", { class: "gen-title" }, title),
      h("span", { class: "gen-group" }, kicker),
      h("span", { class: "gen-preview" }, list.length ? previewNames(list) : filtered ? "No narrator of this row matches the filters." : "No narrator of this study.")),
    h("span", { class: "gen-count" },
      h("span", { class: "gen-n" }, h("strong", {}, fmt(list.length)), filtered ? ` of ${fmt(total)}` : "", ` ${list.length === 1 && !filtered ? "narrator" : "narrators"}`),
      h("span", { class: "gen-bar", "aria-hidden": "true" }, h("span", { style: { width: `${scale ? (100 * list.length) / scale : 0}%` } }))),
    chevron);
  const el = h("section", { class: `gen${list.length ? "" : " is-empty"}${open ? " is-open" : ""}`, "data-gen": key }, h("h3", { class: "gen-h" }, btn), content);
  btn.addEventListener("click", () => {
    const now = btn.getAttribute("aria-expanded") !== "true";
    if (now) build();
    btn.setAttribute("aria-expanded", String(now));
    content.hidden = !now;
    el.classList.toggle("is-open", now);
    onToggle(key, now);
  });
  return el;
}

function cards(list, filtered) {
  if (!list.length) return h("p", { class: "muted small" }, filtered ? "No narrator of this row matches the current filters." : "No narrator of this study is placed here.");
  return h("div", { class: "ncards" }, list.map(narratorCard));
}

function definition(g) {
  const s = db.scheme;
  return h("div", { class: "gen-def" },
    quote(g.arabic),
    h("p", { class: "gloss" }, g.gloss, h("span", { class: "muted small" }, " (English reading aid; the Arabic is the source)")),
    h("p", { class: "small muted" }, "Definition quoted from ", h("span", { class: "ar-inline", lang: "ar", dir: "rtl" }, s.definitions_citation), " ",
      extLink(s.definitions_url, "open the page")),
    g.footnote ? h("details", { class: "small" }, h("summary", {}, "A footnote stands on this definition"), quote(g.footnote), h("p", {}, g.footnote_by)) : null,
    g.also_in ? h("p", { class: "small muted" }, mixed(g.also_in)) : null);
}

function unresolvedBlock(list, f) {
  const total = db.tab.unresolved.length;
  const hiddenByFilter = f.g !== undefined || f.st !== undefined || f.rs !== undefined;
  return h("section", { class: "panel unresolved", id: "unresolved", tabindex: "-1" },
    h("header", {}, h("h3", {}, `Unresolved mentions (${f.active.length ? `${fmt(list.length)} of ${fmt(total)}` : fmt(total)})`),
      h("a", { class: "btn small", href: linkTo("review", { queue: "unresolved" }) }, "Open in Review")),
    h("p", { class: "small muted" }, "Names in the chains that no entry of the narrator register covers. They are kept exactly as recorded, are never counted as people and have no ṭabaqa. ",
      "A mention becomes a person only when a researcher adds it to the register with its evidence."),
    hiddenByFilter ? h("p", { class: "small" }, "Hidden while a generation, classification or research filter is active: an unresolved mention has none of these.") : null,
    !hiddenByFilter && !list.length ? h("p", { class: "muted small" }, total ? "No unresolved mention matches the current filters." : "Every name in the chains is covered by the register.") : null,
    list.length ? h("div", { class: "table-wrap" }, h("table", { class: "unresolved-table" },
      h("caption", { class: "sr-only" }, "Unresolved mentions"),
      h("thead", {}, h("tr", {}, ["Recorded form", "Arabic", "Record", "Place in the route", "Why it is unresolved"].map((x) => h("th", { scope: "col" }, x)))),
      h("tbody", {}, list.map((u) => h("tr", {},
        h("td", {}, u.form),
        h("td", {}, u.arabic ? h("span", { class: "ar", lang: "ar", dir: "rtl" }, u.arabic) : "—"),
        h("td", {}, h("a", { href: linkTo("routes", { rec: u.nid }) }, u.nid), " ", fileLink(u.path, u.line, "file")),
        h("td", {}, `position ${u.pos + 1}`, u.ls === "exact" ? `, level ${u.lv}` : u.min !== null && u.min !== undefined ? `, at least level ${u.min}` : ", no exact level",
          h("div", { class: "small muted" }, [u.next ? `from ${u.next}` : null, u.prev ? `to ${u.prev}` : null].filter(Boolean).join(" · "))),
        h("td", {}, u.reason, u.candidates.length ? h("div", { class: "small" }, "Could be: ", u.candidates.map((c, i) => [i ? ", " : "", narratorButton(c.id, `${c.name} (${c.id})`)])) : null)))))) : null);
}

export function render(root, { params, f, sl }) {
  const t = db.tab, m = t.metrics;
  const filtered = f.active.length > 0;
  const byGen = new Map();
  const byState = new Map();
  for (const n of sl.narrators) {
    const map = n.tabaqa !== null ? byGen : byState;
    const key = n.tabaqa !== null ? n.tabaqa : n.state;
    if (!map.has(key)) map.set(key, []);
    map.get(key).push(n);
  }
  const gens = db.scheme ? db.scheme.tabaqat : [];
  const states = STATE_ORDER().filter((s) => s !== "assigned" && (m.states[s] || byState.has(s)));
  const allKeys = [...gens.map((g) => String(g.n)), ...states];

  // Which rows are open: the link says so, or (with filters) the rows that hold a match.
  let openSet;
  if (params.open === "all") openSet = new Set(allKeys);
  else if (params.open !== undefined) openSet = new Set(params.open.split(",").filter((k) => allKeys.includes(k)));
  else if (filtered && sl.narrators.length <= AUTO_OPEN_LIMIT) {
    openSet = new Set([...[...byGen.keys()].map(String), ...byState.keys()]);
  } else openSet = new Set();
  const onToggle = (key, now) => {
    if (now) openSet.add(key); else openSet.delete(key);
    const list = allKeys.filter((k) => openSet.has(k));
    update({ open: list.length === allKeys.length ? "all" : list.length ? list.join(",") : (filtered ? "none" : null) }, { silent: true });
  };

  const scale = Math.max(1, ...gens.map((g) => g.narrators), ...states.map((s) => m.states[s] || 0));
  const genRows = gens.map((g) => {
    const list = byGen.get(g.n) || [];
    return row({ key: String(g.n), badge: String(g.n), title: g.label, kicker: `Ṭabaqa ${g.n} · ${g.group}`, total: g.narrators, list, scale, filtered,
      open: openSet.has(String(g.n)), onToggle, body: () => [definition(g), cards(list, filtered)] });
  });
  const stateRows = states.map((s) => {
    const list = byState.get(s) || [];
    return row({ key: s, badge: "–", title: stateLabel(s).replace(/^./, (c) => c.toUpperCase()), kicker: "No ṭabaqa assigned", total: m.states[s] || 0, list, scale, filtered,
      open: openSet.has(s), onToggle, body: () => [h("p", { class: "small gen-def" }, STATE_NOTES[s] || ""), cards(list, filtered)] });
  });

  const assignedShown = [...byGen.values()].reduce((a, l) => a + l.length, 0);
  const describe = () => ({ view: "tabaqat", filters: Object.fromEntries(f.active.map((k) => [k, f[k]])) });

  put(root,
    h("div", { class: "view-head" }, h("div", {},
      h("h2", {}, "Narrators by generation"),
      h("p", {}, "Every narrator of the study, placed in the generation that the scheme's source states for him or her, with the entry quoted. Narrators without a stated generation are listed apart, with the reason."))),
    tiles(f),
    h("p", { class: "small muted equation" }, `${fmt(m.narrators)} identified narrators = ${fmt(m.assigned)} assigned + ${fmt(m.awaiting_classification)} awaiting classification + ${fmt(m.no_generation_in_source)} with no generation in the source. `,
      m.unresolved_mentions ? [h("a", { href: "#unresolved", onclick: (e) => { e.preventDefault(); const el = document.getElementById("unresolved"); if (el) { el.scrollIntoView({ block: "start" }); el.focus({ preventScroll: true }); } } },
        `${plural(m.unresolved_mentions, "unresolved mention")}`), " are kept apart and are not people."] : "Every mention is resolved."),
    explainer(),
    schemePanel(),
    h("div", { class: "toolbar gen-toolbar" },
      h("h3", { class: "grow" }, db.scheme ? `The twelve generations` : "Generations"),
      h("span", { class: "muted small", id: "tabaqat-count", "data-count": String(sl.narrators.length) },
        filtered ? `${fmt(sl.narrators.length)} of ${fmt(m.narrators)} narrators match · ${fmt(assignedShown)} with a ṭabaqa` : `${fmt(m.assigned)} narrators with a ṭabaqa`),
      h("button", { type: "button", class: "btn small", "data-focus-key": "expand-all", onclick: () => update({ open: "all" }) }, "Expand all"),
      h("button", { type: "button", class: "btn small", "data-focus-key": "collapse-all", onclick: () => update({ open: filtered ? "none" : null }) }, "Collapse all"),
      exportButtons("tabaqat-narrators", () => sl.narrators, NARRATOR_COLUMNS, describe)),
    filtered && !sl.narrators.length ? emptyBox("No narrator matches the current filters.",
      h("button", { type: "button", class: "btn", onclick: () => document.getElementById("f-clear").click() }, "Clear filters")) : null,
    h("div", { class: "gen-list", id: "gen-list" }, genRows),
    h("div", { class: "toolbar gen-toolbar" }, h("h3", { class: "grow" }, "Unassigned, disputed and outside the scheme")),
    h("p", { class: "small muted" }, "These narrators are identified people of the study, but no generation is assigned to them. They are grouped by the reason, and nothing is guessed."),
    h("div", { class: "gen-list", id: "state-list" }, stateRows.length ? stateRows : h("p", { class: "muted" }, "Every identified narrator has an assigned ṭabaqa.")),
    unresolvedBlock(sl.unresolved, f));
}
