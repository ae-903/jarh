// Routes view: one recorded route at a time, read as a ladder of positions.  Each position shows
// two separate things: its Level (steps from ʿĀʾisha in this route) and the narrator's Ṭabaqa.
import { h, fmt, normalise, toast, segmented } from "../../../js/util.js";
import { db, findRoute, positionsOf, exactLevel, nameOf, sourceTitle, listWords, byName, label } from "../data.js";
import { update, linkTo, openNarrator } from "../state.js";
import { put, mixed, fileLink, plural, tabaqaBadge, levelBadge, positionLevelBadge, positionLevelText, narratorButton, annChip, chainText,
         exportButtons, ROUTE_COLUMNS, copyButton, emptyBox } from "../ui.js";

const PAGE = 20;
const MAX_COMPARE = 3;
const paging = { key: null, shown: PAGE };
const STATUS_TEXT = {
  exact: ["ok", "exact levels"],
  partial: ["prov", "levels exact only up to a break or gap"],
  unanchored: ["warn", "no levels: the route does not end at ʿĀʾisha"],
};

const routeSort = (a, b) => a.nid.localeCompare(b.nid, undefined, { numeric: true }) || a.id.localeCompare(b.id, undefined, { numeric: true });
const routeName = (r) => `${r.nid}${r.route && (db.routesByRecord.get(r.nid) || []).length > 1 ? ` · route ${r.route}` : ""}`;

function annotationNote(a) {
  const row = db.annotations.get(a.a);
  return h("span", { class: "ann-note" }, annChip(a.t), row && row.locator ? h("span", { class: "small" }, " ", mixed(row.locator)) : null,
    row ? [" ", fileLink(row.path, row.line, "list entry")] : null);
}

// ------------------------------------------------------------------ ladder
function ladder(r, { order, focusId, shared }) {
  const idx = r.m.map((_, i) => i);
  if (order === "source") idx.reverse();
  const edgeNotes = new Map(), posNotes = new Map();
  const add = (map, k, v) => { if (!map.has(k)) map.set(k, []); map.get(k).push(v); };
  for (const a of r.ann) {
    if (a.scope === "edge" && a.from !== null && a.to !== null) {
      for (let i = Math.min(a.from, a.to); i < Math.max(a.from, a.to); i += 1) add(edgeNotes, i, a);
    } else if (a.to !== null) add(posNotes, a.to, a);
  }
  const items = [];
  idx.forEach((i, step) => {
    if (step > 0) {
      const edge = order === "source" ? i : i - 1;
      const notes = edgeNotes.get(edge) || [];
      const breaking = notes.filter((a) => db.tab.annotation_types[a.t] && db.tab.annotation_types[a.t].effect === "break");
      // The link between positions `edge` and `edge + 1`; the record itself may give it as a citation.
      const cited = r.links[edge] === "~";
      const where = { "data-edge": String(edge), "data-cited": cited ? "true" : null };
      if (breaking.length) {
        items.push(h("li", { class: "link break", ...where }, h("span", { class: "link-mark", "aria-hidden": "true" }, "✕"),
          h("span", {}, h("strong", {}, "A break is marked here. "), "No transmission is asserted between these two names",
            r.anchored ? "; levels beyond this point are lower bounds. " : ". ",
            cited ? "The record itself gives this link as a citation, not as a transmission. " : null,
            notes.map(annotationNote))));
      } else if (cited) {
        items.push(h("li", { class: "link cite", ...where }, h("span", { class: "link-mark", "aria-hidden": "true" }, "⇣"),
          h("span", {}, order === "source" ? "cited by" : "cites", " — a citation, not a recorded transmission ", notes.map(annotationNote))));
      } else {
        items.push(h("li", { class: "link", ...where }, h("span", { class: "link-mark", "aria-hidden": "true" }, "↓"),
          h("span", {}, order === "source" ? "transmitted to" : "from", " ", notes.map(annotationNote))));
      }
    }
    items.push(rung(r, r.m[i], i, { focusId, shared, notes: posNotes.get(i) || [] }));
  });
  return h("ol", { class: "ladder", "aria-label": `Chain of ${routeName(r)}, ${order === "source" ? "source side first" : "compiler first"}` }, items);
}

function rung(r, m, pos, { focusId, shared, notes }) {
  const n = m.id ? db.narrators.get(m.id) : null;
  const cls = ["rung"];
  if (m.ls === "anchor") cls.push("anchor");
  if (m.k !== "narrator") cls.push("placeholder");
  if (m.k === "narrator" && !n) cls.push("unresolved");
  if (n && focusId === n.id) cls.push("focus");
  if (n && shared && shared.has(n.id)) cls.push("shared");
  let name, sub = [];
  if (n) {
    name = narratorButton(n.id, n.name);
    if (normalise(m.n) !== normalise(n.name)) sub.push(`recorded as “${m.n}”`);
  } else if (m.k === "gap") {
    name = h("span", {}, "Omitted transmitters — number unknown");
    sub.push(m.n);
  } else if (m.k === "anonymous") {
    name = h("span", {}, m.n);
    sub.push("one unnamed transmitter (counts as one step)");
  } else if (m.k === "descriptor") {
    name = h("span", {}, m.n);
    sub.push("a description in place of a name; not a transmitter");
  } else {
    name = h("span", {}, m.n);
    sub.push("unresolved mention: not matched to a person of the register");
  }
  if (m.role === "compiler-side" && pos === 0) sub.push("compiler's end of the route");
  if (r.repeated && n && r.repeated[n.id]) sub.push(`named ${r.repeated[n.id].length} times in this route; every occurrence is kept`);
  if (m.ls === "beyond-citation") sub.push(label("levels", m.ls));
  return h("li", { class: cls.join(" "), "data-pos": String(pos), "data-level": positionLevelText(m), "data-narrator": n ? n.id : null },
    h("span", { class: "rung-level" }, positionLevelBadge(m)),
    h("span", { class: "rung-name" }, h("span", { class: "rung-main" }, name, m.ar ? h("span", { class: "ar", lang: "ar", dir: "rtl" }, m.ar) : null),
      sub.length ? h("span", { class: "small muted" }, sub.join(" · ")) : null,
      notes.length ? h("span", { class: "rung-notes" }, notes.map(annotationNote)) : null),
    h("span", { class: "rung-tabaqa" }, n ? tabaqaBadge(n) : h("span", { class: "badge tabaqa open" }, h("span", { class: "lab" }, "Ṭabaqa"), " —")));
}

// ------------------------------------------------------------------ route card
function routeCard(r, { order, focusId, cmpKeys, showLadder, setCompare }) {
  const [kind, text] = STATUS_TEXT[r.status] || ["", r.status];
  const inCmp = cmpKeys.includes(r.key);
  const routeAnn = r.ann.filter((a) => a.scope === "route");
  const head = h("header", {},
    h("div", {}, h("a", { class: "route-id", href: linkTo("routes", { rec: r.nid }) }, r.nid), h("span", { class: "muted" }, ` · ${sourceTitle(r.src)}`),
      h("div", { class: "small muted" }, [r.route ? `route ${r.route}` : null, ...(r.branch || [])].filter(Boolean).join(" · "), " ", fileLink(r.path, r.line, "open the record"))),
    h("div", { class: "chips" },
      h("span", { class: `chip ${kind}` }, text),
      r.borrowed ? h("span", { class: "chip warn" }, `reproduced from ${r.borrowed_from.join(", ") || "another record"} — not independent evidence`) : null,
      !r.independent && !r.borrowed ? h("span", { class: "chip warn" }, "not counted as independent") : null,
      [...new Set(r.ann.map((a) => a.t))].map((t) => annChip(t)),
      h("button", { type: "button", class: "btn small", "aria-pressed": String(inCmp), "data-compare": r.key, "data-focus-key": `cmp:${r.key}`,
        onclick: () => setCompare(r, !inCmp) }, inCmp ? "In comparison ✓" : "Compare")));
  const textLine = chainText(r, { order });
  const body = showLadder ? ladder(r, { order, focusId })
    : h("details", { class: "ladder-details" }, h("summary", {}, "Show the chain as a ladder"), ladder(r, { order, focusId }));
  return h("article", { class: `route-card${inCmp ? " selected" : ""}`, "data-route": r.key, "data-occurrence": r.id },
    head,
    r.note ? h("p", { class: "small note warn" }, r.note.replace(/^./, (c) => c.toUpperCase()), ".") : null,
    r.excluded && !r.borrowed ? h("p", { class: "small note warn" }, r.excluded) : null,
    routeAnn.length ? h("p", { class: "small" }, "On the whole route: ", routeAnn.map(annotationNote)) : null,
    body,
    h("p", { class: "chain-text small" }, h("span", { class: "muted" }, "As text: "), h("span", { class: "chain-line" }, textLine), " ", copyButton(textLine, "Copy")),
    r.notes && r.notes.length ? h("p", { class: "small muted" }, r.notes.join(" ")) : null,
    r.flags.length ? h("p", { class: "small muted" }, "Marked in the record as: ", r.flags.map((x) => x.replace(/-/g, " ")).join(", "), ".") : null);
}

// ------------------------------------------------------------------ comparison
function comparison(routes, setCompare) {
  const cols = routes.map((r) => {
    const exact = new Map(), rest = [];
    for (let i = r.m.length - 1; i >= 0; i -= 1) {
      const lv = exactLevel(r.m[i]);
      if (lv !== null && !exact.has(lv)) exact.set(lv, r.m[i]); else rest.push(r.m[i]);
    }
    return { r, exact, rest };
  });
  const seen = new Map();
  cols.forEach((c, ci) => c.r.m.forEach((m) => {
    if (!m.id) return;
    if (!seen.has(m.id)) seen.set(m.id, []);
    seen.get(m.id).push({ ci, lv: exactLevel(m) });
  }));
  const shared = new Map([...seen].filter(([, list]) => new Set(list.map((x) => x.ci)).size > 1));
  const lowest = (list) => Math.min(...list.filter((x) => x.lv !== null).map((x) => x.lv));
  // Nearest the source first: the narrator at whom the routes part explains the later differences.
  const differing = [...shared].filter(([, list]) => new Set(list.filter((x) => x.lv !== null).map((x) => x.lv)).size > 1)
    .sort((a, b) => lowest(a[1]) - lowest(b[1]));
  const same = [...shared].filter(([id]) => !differing.some(([d]) => d === id));
  const maxLv = Math.max(-1, ...cols.flatMap((c) => [...c.exact.keys()]));
  const maxRest = Math.max(0, ...cols.map((c) => c.rest.length));
  const allCount = cols.length;

  const cell = (m) => {
    if (!m) return h("td", { class: "empty-cell" }, h("span", { class: "muted" }, "—"));
    const n = m.id ? db.narrators.get(m.id) : null;
    const where = n && shared.has(n.id) ? new Set(shared.get(n.id).map((x) => x.ci)).size : 0;
    const differs = n && differing.some(([d]) => d === n.id);
    return h("td", { class: where ? `shared${differs ? " differs" : ""}` : null, "data-narrator": n ? n.id : null },
      h("div", { class: "cmp-name" }, n ? narratorButton(n.id, n.name) : m.k === "gap" ? "Omitted transmitters — number unknown" : m.n),
      n && normalise(m.n) !== normalise(n.name) ? h("div", { class: "small muted" }, `recorded as “${m.n}”`) : null,
      h("div", { class: "cmp-badges" }, n ? tabaqaBadge(n) : null, exactLevel(m) === null ? positionLevelBadge(m) : null,
        where ? h("span", { class: "chip accent" }, where === allCount ? (allCount === 2 ? "in both routes" : "in all routes") : `in ${where} routes`) : null,
        differs ? h("span", { class: "chip differs" }, "at a different level") : null));
  };

  const sentences = [];
  for (const [id, list] of differing) {
    const parts = list.filter((x) => x.lv !== null).map((x) => `level ${x.lv} in ${routeName(cols[x.ci].r)}`);
    sentences.push(h("li", { "data-differs": id }, narratorButton(id), ` stands at ${listWords(parts)}.`));
  }
  const rows = [];
  for (let lv = 0; lv <= maxLv; lv += 1) {
    rows.push(h("tr", { "data-level": String(lv) }, h("th", { scope: "row" }, h("span", { class: "badge level" }, h("span", { class: "lab" }, "Level"), " ", String(lv))),
      cols.map((c) => cell(c.exact.get(lv)))));
  }
  for (let k = 0; k < maxRest; k += 1) {
    rows.push(h("tr", { class: "no-level" }, h("th", { scope: "row" }, k === 0 ? h("span", { class: "badge level open" }, h("span", { class: "lab" }, "Level"), " —") : ""),
      cols.map((c) => cell(c.rest[k]))));
  }
  return h("section", { class: "panel comparison", id: "comparison", "aria-label": "Route comparison" },
    h("header", {}, h("h3", {}, `Comparison of ${plural(routes.length, "route")}`),
      h("button", { type: "button", class: "btn small", "data-focus-key": "cmp-clear", onclick: () => update({ cmp: null }) }, "Clear comparison")),
    routes.length < 2 ? h("p", { class: "note" }, "Add a second route with its “Compare” button to set the two side by side.") : [
      h("p", { class: "small muted" }, "The rows are levels: the same row is the same number of steps from ʿĀʾisha. A narrator who stands in more than one of the routes is marked."),
      sentences.length ? h("div", { class: "note cmp-findings" }, h("strong", {}, "Same narrator, different level: "), h("ul", {}, sentences)) : null,
      h("p", { class: "small" }, same.length ? ["At the same level in the routes that name them: ", same.map(([id, list], i) => [i ? ", " : "", narratorButton(id), list[0].lv !== null ? ` (level ${list[0].lv})` : ""]), "."]
        : (shared.size ? null : "These routes have no narrator in common.")),
    ],
    h("div", { class: "table-wrap" }, h("table", { class: "cmp-table" },
      h("caption", { class: "sr-only" }, "Routes side by side, one row per transmission level"),
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Level"), cols.map((c) => h("th", { scope: "col" },
        h("a", { href: linkTo("routes", { rec: c.r.nid }) }, routeName(c.r)), h("div", { class: "small muted" }, sourceTitle(c.r.src)),
        h("div", { class: "small" }, h("span", { class: `chip ${(STATUS_TEXT[c.r.status] || [""])[0]}` }, (STATUS_TEXT[c.r.status] || ["", c.r.status])[1])),
        h("button", { type: "button", class: "btn small ghost", "aria-label": `Remove ${routeName(c.r)} from the comparison`, onclick: () => setCompare(c.r, false) }, "Remove ✕"))))),
      h("tbody", {}, rows))),
    h("details", { class: "small" }, h("summary", {}, "The compared routes as text"),
      h("ul", {}, routes.map((r) => h("li", {}, h("strong", {}, `${routeName(r)}: `), chainText(r))))));
}

// ------------------------------------------------------------------ summaries of the selection
function narratorPanel(n, list, f, setCmp) {
  const groups = new Map();
  for (const r of list) {
    for (const p of positionsOf(r, n.id)) {
      const key = exactLevel(p.m) !== null ? `L${p.m.lv}` : p.m.min !== null && p.m.min !== undefined ? `M${p.m.min}` : "none";
      if (!groups.has(key)) groups.set(key, { routes: [], from: new Map() });
      const g = groups.get(key);
      g.routes.push(r);
      const up = r.m[p.pos + 1];
      if (up && r.links[p.pos] !== "~") {
        const label = up.id ? nameOf(up.id) : up.k === "gap" ? "omitted transmitters" : up.n;
        g.from.set(label, (g.from.get(label) || 0) + 1);
      }
      break;                                   // one line per route: the position nearest the source
    }
  }
  const order = (k) => (k === "none" ? 9999 : (k[0] === "L" ? 0 : 1000) + Number(k.slice(1)));
  const keys = [...groups.keys()].sort((a, b) => order(a) - order(b));
  const exactKeys = keys.filter((k) => k[0] === "L");
  const pick = () => {
    const chosen = exactKeys.map((k) => groups.get(k).routes.filter((r) => r.independent).sort(routeSort)[0] || groups.get(k).routes[0]).slice(0, MAX_COMPARE);
    setCmp(chosen.map((r) => r.key));
  };
  return h("section", { class: "panel selection", "data-selected-narrator": n.id },
    h("header", {}, h("h3", {}, `${n.name} in the routes`),
      h("span", { class: "toolbar", style: { margin: "0" } },
        h("button", { type: "button", class: "btn small", onclick: () => openNarrator(n.id), "data-focus-key": "open-profile" }, "Open profile"),
        exactKeys.length > 1 ? h("button", { type: "button", class: "btn small primary", "data-focus-key": "cmp-levels", id: "compare-levels", onclick: pick }, "Compare one route per level") : null)),
    h("p", {}, tabaqaBadge(n), " ", levelBadge(n), " ",
      n.levels.length > 1 ? `The same person stands at ${listWords(n.levels.map((l) => `level ${l}`))}, depending on the route.` : ""),
    f.lv !== undefined ? h("p", { class: "small note" }, `The level filter is applied to ${n.name}'s own position: only routes in which this narrator stands at level ${f.lv} are listed.`) : null,
    keys.length ? h("div", { class: "table-wrap" }, h("table", { class: "level-table" },
      h("caption", { class: "sr-only" }, `Levels of ${n.name}, route by route`),
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Level in the route"), h("th", { scope: "col", class: "num" }, "Routes"), h("th", { scope: "col" }, "Transmitting from"))),
      h("tbody", {}, keys.map((k) => {
        const g = groups.get(k);
        const label = k === "none" ? "no exact level" : k[0] === "L" ? `Level ${k.slice(1)}` : `at least level ${k.slice(1)} (not exact)`;
        const from = [...g.from.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
        return h("tr", { "data-level-row": k }, h("th", { scope: "row" }, label), h("td", { class: "num" }, fmt(g.routes.length)),
          h("td", {}, from.length ? from.map(([name, c], i) => [i ? "; " : "", name, c > 1 ? ` (${c})` : ""]) : h("span", { class: "muted" }, "—")));
      })))) : null);
}

function recordPanel(rec, list) {
  const anns = rec.ann.map((id) => db.annotations.get(id)).filter(Boolean);
  return h("section", { class: "panel selection", "data-selected-record": rec.id },
    h("header", {}, h("h3", {}, `${rec.id} — ${rec.title}`), fileLink(rec.path, null, "open the record")),
    h("p", { class: "small" }, `${sourceTitle(rec.src)} · ${plural(rec.routes.length, "recorded route")}`, list.length !== rec.routes.length ? ` (${fmt(list.length)} shown with the current filters)` : "",
      ". One documentary record; the supplementary lists below annotate it and add no record."),
    anns.length ? h("ul", { class: "list-plain small" }, anns.map((a) => h("li", {}, annChip(a.type), " ", mixed(a.locator || ""), " ",
      h("span", { class: "muted" }, a.status === "located" ? `attached to ${plural(a.targets.length, "place")} in the routes` : a.status === "record-level" ? "attached to the record as a whole (no single edge named)" : a.status),
      " ", fileLink(a.path, a.line, "list entry")))) : h("p", { class: "small muted" }, "No supplementary annotation is attached to this record."));
}

// ------------------------------------------------------------------ view
export function render(root, { params, f, sl }) {
  const t = db.tab;
  const order = params.order === "recorded" ? "recorded" : "source";
  const rec = params.rec ? db.records.get(params.rec) : null;
  const nar = params.nar ? db.narrators.get(params.nar) : null;
  const cmpTokens = (params.cmp || "").split(",").map((x) => x.trim()).filter(Boolean);
  const cmpRoutes = [];
  for (const token of cmpTokens) { const r = findRoute(token); if (r && !cmpRoutes.includes(r)) cmpRoutes.push(r); }
  const cmpShown = cmpRoutes.slice(0, MAX_COMPARE);
  const cmpKeys = cmpShown.map((r) => r.key);
  const setCmp = (keys) => update({ cmp: keys.length ? keys.join(",") : null });
  const setCompare = (r, on) => {
    if (on && cmpKeys.length >= MAX_COMPARE) { toast(`A comparison holds at most ${MAX_COMPARE} routes. Remove one first.`); return; }
    const next = on ? [...cmpKeys, r.key] : cmpKeys.filter((k) => k !== r.key);
    if (on) toast(next.length < 2 ? "Added. Choose a second route to compare." : `Comparing ${next.length} routes — shown at the top.`);
    setCmp(next);
  };

  let list = sl.routes;
  if (rec) list = list.filter((r) => r.nid === rec.id);
  if (nar) {
    list = list.filter((r) => r.m.some((m) => m.id === nar.id));
    if (f.lv !== undefined) list = list.filter((r) => positionsOf(r, nar.id).some((p) => exactLevel(p.m) === f.lv));
  }
  list = list.slice().sort(routeSort);
  const pageKey = `${f.key}|${params.rec || ""}|${params.nar || ""}`;
  if (paging.key !== pageKey) { paging.key = pageKey; paging.shown = PAGE; }
  const independent = list.filter((r) => r.independent).length;

  // selectors
  const recSel = h("select", { id: "route-rec", "data-focus-key": "route-rec" }, h("option", { value: "" }, "Any record"));
  const bySource = new Map();
  for (const r of t.records) { if (!bySource.has(r.src)) bySource.set(r.src, []); bySource.get(r.src).push(r); }
  for (const s of t.sources.slice().sort((a, b) => a.title.localeCompare(b.title))) {
    recSel.appendChild(h("optgroup", { label: s.title }, (bySource.get(s.id) || []).map((r) => h("option", { value: r.id, selected: rec && rec.id === r.id }, r.id))));
  }
  recSel.addEventListener("change", () => update({ rec: recSel.value }));
  const narSel = h("select", { id: "route-nar", "data-focus-key": "route-nar" }, h("option", { value: "" }, "Any narrator"),
    db.population.slice().sort(byName).map((n) => h("option", { value: n.id, selected: nar && nar.id === n.id }, `${n.name} (${n.id})`)));
  narSel.addEventListener("change", () => update({ nar: narSel.value }));

  const describe = () => ({ view: "routes", filters: Object.fromEntries(f.active.map((k) => [k, f[k]])), record: rec ? rec.id : null, narrator: nar ? nar.id : null });
  const multi = db.population.filter((n) => n.levels.length > 1).sort((a, b) => b.n_routes - a.n_routes || a.id.localeCompare(b.id)).slice(0, 8);
  const showLadders = list.length <= 6;
  const cardsWrap = h("div", { class: "route-list", id: "route-list" });
  const more = h("div", { class: "pager" });
  const drawCards = () => {
    cardsWrap.replaceChildren(...list.slice(0, paging.shown).map((r) => routeCard(r, { order, focusId: nar ? nar.id : null, cmpKeys, showLadder: showLadders, setCompare })));
    more.replaceChildren();
    if (list.length > paging.shown) {
      more.append(h("span", {}, `Showing ${fmt(paging.shown)} of ${fmt(list.length)} routes`),
        h("button", { type: "button", class: "btn", onclick: () => { paging.shown += PAGE; drawCards(); } }, `Show ${Math.min(PAGE, list.length - paging.shown)} more`));
    }
  };
  drawCards();

  put(root,
    h("div", { class: "view-head" }, h("div", {},
      h("h2", {}, "Routes and transmission levels"),
      h("p", {}, "Each recorded route is read position by position. ", h("strong", {}, "Level"), " is the number of steps from ʿĀʾisha in that route and is worked out for every route on its own; ",
        h("strong", {}, "Ṭabaqa"), " is the narrator's generation. Where a route does not record ʿĀʾisha she is not supplied, and where a link is missing nothing is assumed."))),
    params.rec && !rec ? h("div", { class: "note warn" }, `“${params.rec}” is not a record of this dataset.`) : null,
    params.nar && !nar ? h("div", { class: "note warn" }, `“${params.nar}” is not an ID of the narrator register.`) : null,
    cmpRoutes.length > MAX_COMPARE ? h("div", { class: "note warn" }, `Only the first ${MAX_COMPARE} routes of the link are compared.`) : null,
    cmpTokens.length && !cmpShown.length ? h("div", { class: "note warn" }, "None of the routes named in the link exists in this dataset.") : null,
    cmpShown.length ? comparison(cmpShown, setCompare) : null,
    h("div", { class: "toolbar route-controls" },
      h("label", { class: "field" }, h("span", {}, "Narration record"), recSel),
      h("label", { class: "field" }, h("span", {}, "Narrator"), narSel),
      h("div", { class: "field" }, h("span", {}, "Read the chain"),
        segmented([{ value: "source", label: "Source first", title: "In the direction the report was passed on" },
          { value: "recorded", label: "Compiler first", title: "In the order the chain is written" }], order, (v) => update({ order: v === "source" ? null : v }), "Reading direction")),
      rec || nar ? h("button", { type: "button", class: "btn small", "data-focus-key": "clear-selection", onclick: () => update({ rec: null, nar: null }) }, "Clear selection") : null,
      h("span", { class: "grow" }),
      h("a", { class: "btn small ghost", href: "../#/network" }, "Network view (isnād dashboard)")),
    nar ? narratorPanel(nar, list, f, setCmp) : null,
    rec ? recordPanel(rec, list) : null,
    !rec && !nar && multi.length ? h("div", { class: "note" }, h("strong", {}, "Narrators who stand at more than one level: "),
      multi.map((n, i) => [i ? " · " : "", h("a", { href: linkTo("routes", { nar: n.id }), "data-multi": n.id }, n.name), ` (${n.levels.join(", ")})`]),
      ". Choose one to see the routes behind each level.") : null,
    h("div", { class: "toolbar" },
      h("span", { class: "grow", id: "routes-count", "data-count": String(list.length), role: "status" },
        h("strong", {}, plural(list.length, "route")), ` · ${fmt(independent)} independent`, list.length - independent ? ` · ${fmt(list.length - independent)} reproduced from another record (labelled, not counted)` : "",
        f.active.length || rec || nar ? ` · of ${fmt(t.metrics.routes)} recorded` : ""),
      exportButtons("routes", () => list, ROUTE_COLUMNS, describe)),
    list.length ? cardsWrap : emptyBox(rec || nar || f.active.length ? "No route matches this selection and the current filters." : "No routes are recorded.",
      f.active.length ? h("button", { type: "button", class: "btn", onclick: () => document.getElementById("f-clear").click() }, "Clear filters") : null),
    more,
    h("p", { class: "small muted legend-line" }, "Supplementary lists: ", Object.entries(t.annotation_types).map(([k, v], i) => [i ? " · " : "", annChip(k), ` ${v.description}`])));
}
