// The narrator profile drawer, shared by every view.  It is opened by the `n` parameter of the URL,
// so a profile can be linked to, and the browser's Back button closes it.
import { h, clear, fmt, loading } from "../../js/util.js";
import { db, loadProfiles, stateLabel, listWords, label } from "./data.js";
import { update, linkTo } from "./state.js";
import { mixed, extLink, fileLink, quote, plural, tabaqaBadge, levelBadge, researchChip, narratorButton, annChip,
         emphasis, inShownScheme } from "./ui.js";

let current = null;

// While the profile is open, everything else on the page is inert: the keyboard and assistive
// technology stay in the dialog.  Messages that must still be announced are left alone.
function setPageInert(on, keep = []) {
  for (const el of document.body.children) {
    if (keep.includes(el) || el.matches("script, noscript, .toast, .tooltip")) continue;
    if (on) {
      if (!el.inert) { el.inert = true; el.setAttribute("data-inert-by-profile", ""); }
    } else if (el.hasAttribute("data-inert-by-profile")) {
      el.inert = false;
      el.removeAttribute("data-inert-by-profile");
    }
  }
}

// Can the keyboard reach this element?  The content of a closed <details> is laid out by the
// browser but cannot be focused, so it must not be taken for the last stop of the dialog.
function reachable(el) {
  if (el.offsetParent === null && getComputedStyle(el).position !== "fixed") return false;
  for (let d = el.parentElement && el.parentElement.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) {
    if (!d.open && !(el.tagName === "SUMMARY" && el.parentElement === d)) return false;
  }
  return true;
}

export function syncDrawer(id) {
  if (!id) { if (current) destroy(true); return; }
  if (current && current.id === id) return;
  const opener = current ? current.opener : document.activeElement;
  if (current) destroy(false);
  create(id, opener);
}

export function closeDrawer() {
  update({ n: null });
}

function destroy(restoreFocus) {
  const { el, backdrop, onKey, opener } = current;
  document.removeEventListener("keydown", onKey, true);
  el.remove();
  backdrop.remove();
  current = null;
  setPageInert(false);
  document.documentElement.classList.remove("drawer-open");
  if (restoreFocus) {
    const target = opener && opener.isConnected && opener !== document.body ? opener : document.getElementById("main");
    if (target) target.focus({ preventScroll: true });
  }
}

function create(id, opener) {
  const n = db.narrators.get(id);
  const title = h("h3", { id: "drawer-title" }, n ? n.name : "Narrator not found");
  const close = h("button", { type: "button", class: "btn small", "aria-label": "Close profile", onclick: closeDrawer }, "Close ✕");
  const body = h("div", { class: "drawer-body" });
  const el = h("aside", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-labelledby": "drawer-title", tabindex: "-1",
    "data-drawer": id }, h("div", { class: "drawer-head" }, title, close), body);
  const backdrop = h("div", { class: "drawer-backdrop", onclick: closeDrawer });
  const onKey = (e) => {
    if (e.key === "Escape") { e.preventDefault(); closeDrawer(); return; }
    if (e.key !== "Tab") return;
    // Keep the keyboard inside the dialog (the page behind it is inert as well).
    const focusable = [...el.querySelectorAll('a[href], button:not([disabled]), summary, [tabindex]:not([tabindex="-1"])')].filter(reachable);
    if (!focusable.length) { e.preventDefault(); el.focus(); return; }
    const first = focusable[0], last = focusable[focusable.length - 1];
    const active = document.activeElement;
    if (!el.contains(active)) { e.preventDefault(); (e.shiftKey ? last : first).focus(); }
    else if (e.shiftKey && (active === first || active === el)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus(); }
  };
  if (n) {
    try { fill(body, n); } catch (err) {
      console.error(err);
      clear(body).appendChild(h("div", { class: "error-box", role: "alert" }, "This profile could not be displayed. ", String(err && err.message ? err.message : err)));
    }
  } else {
    body.appendChild(h("div", { class: "empty" }, h("p", {}, `“${id}” is not an ID of the narrator register.`),
      h("p", { class: "small" }, "The link may be out of date: an ID that was merged into another one is listed under the surviving narrator as a former ID.")));
  }
  document.body.append(backdrop, el);
  setPageInert(true, [backdrop, el]);
  document.documentElement.classList.add("drawer-open");
  document.addEventListener("keydown", onKey, true);
  current = { id, el, backdrop, onKey, opener };
  el.focus({ preventScroll: true });
}

// ------------------------------------------------------------------ content
const section = (title, ...children) => h("section", { class: "drawer-section" }, h("h4", {}, title), ...children);
const kv = (rows) => h("dl", { class: "kv" }, rows.filter((r) => r && r[1] !== null && r[1] !== undefined && r[1] !== "" && !(Array.isArray(r[1]) && !r[1].length))
  .flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));

function recordLinks(ids, max = 8) {
  const shown = ids.slice(0, max).map((id, i) => [i ? ", " : "", h("a", { href: linkTo("routes", { rec: id }) }, id)]);
  return h("span", { class: "small" }, shown, ids.length > max ? ` and ${ids.length - max} more` : "");
}

function fill(body, n) {
  body.append(summary(n), tabaqaSection(n), levelSection(n), relationSection(n), identitySection(n));
  const prof = h("div", {}, loading("Loading the narrator profile…"));
  body.appendChild(section("Biography and criticism (narrator profile)", prof));
  body.appendChild(appearanceSection(n));
  if (n.profile) {
    loadProfiles().then((profiles) => { clear(prof).appendChild(profileBody(n, profiles[n.id])); })
      .catch((err) => { clear(prof).appendChild(h("div", { class: "error-box", role: "alert" }, `The profile could not be loaded. ${err.message || err}`)); });
  } else {
    clear(prof).appendChild(h("p", { class: "muted" }, "No profile has been opened for this narrator in ", h("code", {}, "narrators/"),
      ". Biography and criticism are awaiting research; nothing is implied by the absence."));
  }
}

function summary(n) {
  return h("div", { class: "drawer-summary" },
    n.arabic ? h("div", { class: "ar drawer-ar", lang: "ar", dir: "rtl" }, n.arabic) : null,
    n.full_name && n.full_name !== n.name ? h("div", { class: "muted" }, n.full_name) : null,
    h("div", { class: "chips drawer-chips" },
      h("span", { class: "chip mono" }, n.id), tabaqaBadge(n), levelBadge(n), researchChip(n),
      n.is_anchor ? h("span", { class: "chip accent" }, "anchor: level 0 in every route that reaches her") : null,
      n.identity.status !== "accepted" ? h("span", { class: "chip prov" }, `identity ${n.identity.status}`) : null),
    n.death ? h("div", { class: "small muted" }, `Death date recorded in the repository: ${n.death}`) : null,
    !n.occurs ? h("p", { class: "note warn" }, "This register entry has no resolved mention in the recorded routes. It is not counted among the identified narrators.") : null,
    n.occurs && n.identity.status !== "accepted" ? h("p", { class: "note warn" }, "This identity is not accepted yet, so it is not counted among the identified narrators.") : null);
}

function highlighted(text, phrase) {
  // The quotation with the generation wording marked.
  const q = quote("");
  const at = phrase ? text.indexOf(phrase) : -1;
  if (at < 0) { q.textContent = text; return q; }
  q.append(text.slice(0, at), h("mark", {}, phrase), text.slice(at + phrase.length));
  return q;
}

// The definition of a generation in the scheme the statement belongs to.  A number of another
// scheme is never given the wording of the scheme the dashboard shows.
function generationOf(a) {
  if (!db.scheme || a.scheme === db.scheme.id) return db.generations.get(a.tabaqa) || null;
  const other = db.tab.other_schemes.find((x) => x.id === a.scheme);
  return (other && (other.tabaqat || []).find((t) => t.n === a.tabaqa)) || null;
}

function assertionCard(a) {
  const gen = generationOf(a);
  const kind = a.status === "accepted" ? "ok" : a.status === "disputed" ? "danger" : a.status === "rejected" ? "" : "prov";
  return h("div", { class: `evidence status-${a.status}`, "data-scheme": a.scheme, "data-tabaqa": String(a.tabaqa) },
    h("div", { class: "evidence-head" },
      h("strong", {}, `Ṭabaqa ${a.tabaqa}`), gen ? h("span", { class: "muted" }, ` — ${gen.label}`) : null,
      h("span", { class: `chip ${kind}`.trim(), title: label("assertion_status", a.status) }, a.status)),
    a.quote ? highlighted(a.quote, a.phrase) : h("p", { class: "muted" }, "No quotation is recorded for this assertion."),
    kv([
      ["Entry", a.entry ? `no. ${a.entry}` : null],
      ["Printed page", a.page],
      ["Wording", a.phrase ? h("span", { class: "ar-inline", lang: "ar", dir: "rtl" }, a.phrase) : null],
      ["Within the generation", a.sub_rank],
      ["Basis", label("assertion_basis", a.basis)],
      ["Which entry", a.identification ? label("identification", a.identification) : null],
      ["Other reading printed", a.variants && a.variants.length ? `ṭabaqa ${listWords(a.variants, "or")} (in brackets in the library's text)` : null],
      ["Status", label("assertion_status", a.status)],
      ["Quotation checked", a.verified ? `${a.verified}, against the library's text` : "not yet checked"],
      ["Source", a.url ? extLink(a.url, "Open the page in the library") : null],
    ]),
    a.note ? h("p", { class: "small evidence-note" }, mixed(a.note)) : null);
}

function lookupCard(l) {
  return h("div", { class: "evidence lookup", "data-scheme": l.scheme },
    h("div", { class: "evidence-head" }, h("strong", {}, label("lookup_results", l.result))),
    l.quote ? quote(l.quote) : null,
    kv([
      ["Entry", l.entry ? `no. ${l.entry}` : null],
      ["Printed page", l.page],
      ["Searched", l.searched],
      ["Searches run", l.queries && l.queries.length ? h("span", { class: "ar-inline", lang: "ar", dir: "rtl" }, l.queries.join(" ، ")) : null],
      ["Source", l.url ? extLink(l.url, "Open the page in the library") : null],
    ]),
    l.note ? h("p", { class: "small evidence-note" }, mixed(l.note)) : null,
    l.candidates && l.candidates.length ? h("details", { class: "candidates" },
      h("summary", {}, `${plural(l.candidates.length, "entry", "entries")} that could be meant (none chosen)`),
      l.candidates.map((c) => h("div", { class: "candidate" }, quote(c.quote),
        h("div", { class: "small muted" }, c.entry ? `Entry no. ${c.entry}` : "", c.page ? ` · printed p. ${c.page}` : "",
          c.url ? [" · ", extLink(c.url, "open")] : null)))) : null);
}

function tabaqaSection(n) {
  const scheme = db.scheme;
  const gen = n.tabaqa !== null ? db.generations.get(n.tabaqa) : null;
  const lead = n.tabaqa !== null
    ? h("p", {}, h("strong", {}, `Ṭabaqa ${n.tabaqa}`), gen ? ` — ${gen.label}` : "", n.sub_rank ? `; ${n.sub_rank}` : "", ".")
    : h("p", {}, h("strong", {}, "No ṭabaqa is assigned"), `: ${stateLabel(n.state)}.`);
  const assertions = inShownScheme(n.assertions), lookups = inShownScheme(n.lookups);
  return section("Ṭabaqa (generation)", lead,
    assertions.map(assertionCard), lookups.map(lookupCard),
    !assertions.length && !lookups.length ? h("p", { class: "muted" }, "This narrator has not been looked up in the scheme's source yet.") : null,
    scheme ? h("p", { class: "small muted" }, `Scheme: ${scheme.title}. `, h("span", { class: "ar-inline", lang: "ar", dir: "rtl" }, scheme.citation),
      ` ${scheme.library}. ${scheme.edition}`) : h("p", { class: "small muted" }, "No ṭabaqa scheme is configured."),
    otherSchemes(n));
}

// Statements of the other configured schemes, each under its own name.  They do not decide the
// ṭabaqa shown on the dashboard, which is the one of the scheme named above.
function otherSchemes(n) {
  if (!db.scheme) return null;
  return db.tab.other_schemes.map((other) => {
    const assertions = n.assertions.filter((a) => a.scheme === other.id);
    const lookups = n.lookups.filter((l) => l.scheme === other.id);
    if (!assertions.length && !lookups.length) return null;
    return h("div", { class: "other-scheme", "data-scheme": other.id },
      h("h5", {}, `In another scheme: ${other.title}`),
      h("p", { class: "small muted" }, "A different scheme with its own generations. Its numbers are not those of the scheme above and do not change the ṭabaqa shown on this dashboard."),
      assertions.map(assertionCard), lookups.map(lookupCard),
      other.citation || other.library || other.edition ? h("p", { class: "small muted" },
        other.citation ? h("span", { class: "ar-inline", lang: "ar", dir: "rtl" }, other.citation) : null,
        [other.library, other.edition].filter(Boolean).map((text) => ` ${text}`)) : null);
  });
}

function levelSection(n) {
  const anchor = db.tab.anchor ? db.tab.anchor.short : "the anchor";
  const rows = [];
  for (const [lv, count] of Object.entries(n.lv)) {
    rows.push(h("li", {}, h("span", { class: "badge level" }, h("span", { class: "lab" }, "Level"), " ", lv), " ",
      h("a", { href: linkTo("routes", { nar: n.id, lv }) }, plural(count, "route")), lv === "0" ? " (the anchor of the route)" : ""));
  }
  for (const [lv, count] of Object.entries(n.lv_min)) {
    rows.push(h("li", {}, h("span", { class: "badge level open" }, h("span", { class: "lab" }, "Level"), " ≥ ", lv), " ",
      `${plural(count, "route")}: at least this level; not exact, because a gap or a marked break lies between this position and ${anchor}`));
  }
  for (const [why, count] of Object.entries(n.lv_none)) {
    rows.push(h("li", {}, h("span", { class: "badge level open" }, h("span", { class: "lab" }, "Level"), " —"), " ",
      `${plural(count, "route")}: ${label("levels", why)}`));
  }
  for (const [lv, count] of Object.entries(n.lv_borrowed)) {
    rows.push(h("li", { class: "muted" }, `Level ${lv} in ${plural(count, "route")} reproduced from another record (shown and labelled, not counted)`));
  }
  return section("Transmission level in this study",
    h("p", { class: "small muted" }, `A level is the number of steps from ${anchor} in one recorded route. It belongs to the route, not to the person, so one narrator can stand at different levels in different routes.`),
    n.levels.length ? h("p", {}, h("strong", {}, `Transmission ${listWords(n.levels.map((l) => `level ${l}`))}`), n.levels.length > 1 ? " (in different routes)." : ".") : h("p", {}, "No exact level: see the reasons below."),
    rows.length ? h("ul", { class: "list-plain level-list" }, rows) : null,
    n.compiler_of ? h("p", { class: "small muted" }, `Stands at the compiler's end of ${plural(n.compiler_of, "route")}.`) : null);
}

function relationList(list, empty) {
  if (!list.length) return h("p", { class: "muted small" }, empty);
  return h("ul", { class: "list-plain" }, list.map((x) => h("li", {}, narratorButton(x.id), " ",
    h("span", { class: "muted small" }, `· ${plural(x.n, "route")} · `), recordLinks(x.records, 5))));
}

function relationSection(n) {
  const anything = n.teachers.length || n.students.length || n.broken_links.length || n.cites.length || n.cited_by.length;
  return section("Teachers and students in this study",
    h("p", { class: "small muted" }, "Only what the recorded routes of this repository show: the name next to this narrator on the side of the source is a teacher here, the name on the other side a student. ",
      "Teachers and students known from the biographical literature are a separate matter and are listed only where a profile records them."),
    !anything && !n.occurs ? h("p", { class: "muted small" }, "No recorded route names this narrator.") : null,
    h("h5", {}, `Teachers in this study (${n.teachers.length})`), relationList(n.teachers, "None recorded."),
    h("h5", {}, `Named students (${n.students.length})`), relationList(n.students, "None recorded."),
    n.broken_links.length ? [h("h5", {}, "Next to each other where a break is marked"),
      h("p", { class: "small muted" }, "A supplementary list marks a break between these two names, so no transmission is counted."),
      h("ul", { class: "list-plain" }, n.broken_links.map((x) => h("li", {}, narratorButton(x.id), " ",
        h("span", { class: "chips inline" }, x.ann.map((a) => annChip(a.split(":")[0], a))), " ", recordLinks(x.records, 5))))] : null,
    n.cites.length ? [h("h5", {}, "Cites (a citation, not a transmission)"), relationList(n.cites.map((x) => ({ ...x, n: x.records.length })), "")] : null,
    n.cited_by.length ? [h("h5", {}, "Cited by (a citation, not a transmission)"), relationList(n.cited_by.map((x) => ({ ...x, n: x.records.length })), "")] : null);
}

function identitySection(n) {
  const basisText = { "global-alias": "alias valid in every record", "scoped-alias": "alias valid only in the records named", mapping: "reviewed mapping of this one mention", "explicit-id": "ID written in the record" };
  return section("Identity (one person, one ID)",
    kv([
      ["Canonical ID", h("code", {}, n.id)],
      ["Preferred name", n.name],
      ["Full name", n.full_name && n.full_name !== n.name ? n.full_name : null],
      ["Arabic", n.arabic ? h("span", { class: "ar", lang: "ar", dir: "rtl" }, n.arabic) : null],
      ["Aliases", n.aliases.length ? n.aliases.join(" · ") : null],
      ["Arabic aliases", n.arabic_aliases.length ? h("span", { class: "ar", lang: "ar", dir: "rtl" }, n.arabic_aliases.join(" · ")) : null],
      ["Former IDs", n.identity.former_ids.length ? n.identity.former_ids.join(", ") : null],
      ["Status", n.identity.status],
      ["Basis", n.identity.basis_label || label("basis", n.identity.basis)],
      ["Evidence", n.identity.evidence ? h("span", {}, mixed(n.identity.evidence)) : null],
      ["Note", n.identity.note ? h("span", {}, mixed(n.identity.note)) : null],
    ]),
    n.forms.length ? h("details", { open: n.forms.length <= 6 },
      h("summary", {}, `Forms of the name in the chains (${n.forms.length}), kept as recorded`),
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Recorded form"), h("th", { scope: "col", class: "num" }, "Mentions"), h("th", { scope: "col" }, "Resolved by"))),
        h("tbody", {}, n.forms.map((f) => h("tr", {}, h("td", {}, f.form), h("td", { class: "num" }, fmt(f.n)), h("td", {}, basisText[f.basis] || f.basis || "—")))))),
      n.arabic_forms.length ? h("p", { class: "small" }, "Arabic forms: ", h("span", { class: "ar", lang: "ar", dir: "rtl" }, n.arabic_forms.join(" · "))) : null) : null,
    n.scoped.length ? h("details", {},
      h("summary", {}, `Record-scoped aliases (${n.scoped.length}): short forms that mean this narrator only in the records named`),
      n.scoped.map((s) => h("div", { class: "evidence" },
        kv([
          ["Forms", s.forms.join(" · ")],
          ["Records", recordLinks(s.records, 12)],
          ["Status", s.status],
          ["Basis", label("basis", s.basis)],
          ["Evidence", s.evidence ? h("span", {}, mixed(s.evidence)) : null],
        ])))) : null);
}

function profileBody(n, p) {
  if (!p) return h("p", { class: "muted" }, "The profile is listed for this narrator but is missing from the dataset.");
  const head = h("p", { class: "small" }, "Profile file: ", fileLink(p.path), p.death ? ` · death date in the profile: ${p.death}` : "");
  if (p.state !== "content" || !p.entries.length) {
    return h("div", {}, head, h("p", { class: "note" }, "The profile file has been opened, but no research has been written in it yet. ",
      "Biography and criticism are awaiting research; nothing is implied by the absence."));
  }
  const groups = new Map();
  for (const e of p.entries) { const k = e.section || "Entries"; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(e); }
  return h("div", {}, head,
    h("p", { class: "small muted" }, `${plural(p.entries.length, "entry", "entries")} read from the profile. Each is the repository's own research summary with its citation; `,
      "quotations are marked as such. The dashboard reports them and passes no judgement on the narrator."),
    [...groups.entries()].map(([name, entries], i) => h("details", { class: "profile-group", open: i === 0 },
      h("summary", {}, `${name} (${entries.length})`),
      entries.map((e) => h("article", { class: "profile-entry" },
        h("div", { class: "profile-entry-head" }, e.critic ? h("strong", {}, e.critic) : h("strong", { class: "muted" }, "No critic named"),
          h("span", { class: "chip" }, e.kind), e.topic ? h("span", { class: "chip" }, e.topic) : null,
          fileLink(p.path, e.line, `line ${e.line}`)),
        h("p", {}, emphasis(e.text)),
        e.quotations.map((q) => h("blockquote", { class: "quote-en" }, q)),
        e.quoted_phrases.length ? h("p", { class: "small" }, "Phrases quoted in the summary: ", e.quoted_phrases.map((q, j) => [j ? " · " : "", `“${q}”`])) : null,
        e.qualifications.map((q) => h("p", { class: "small note" }, q)),
        e.sources.length ? h("ul", { class: "small sources" }, e.sources.map((s) => h("li", {}, emphasis(s)))) : null)))));
}

function appearanceSection(n) {
  const src = n.sources;
  return section("Route appearances",
    n.n_routes ? h("p", {}, `${plural(n.n_mentions, "mention")} in ${plural(n.n_routes, "route")} of ${plural(n.n_records, "record")}`,
      src.length ? ` (${plural(src.length, "source collection")})` : "", ". ",
      h("a", { href: linkTo("routes", { nar: n.id }), class: "btn small" }, "Show these routes")) : h("p", { class: "muted" }, "No resolved mention in the recorded routes."),
    n.records.length ? h("details", {}, h("summary", {}, `Linked records (${n.records.length})`), h("p", {}, recordLinks(n.records, 400))) : null,
    n.borrowed_records.length ? h("p", { class: "small muted" }, "Also named in routes reproduced from another record (not counted): ", recordLinks(n.borrowed_records, 20)) : null);
}
