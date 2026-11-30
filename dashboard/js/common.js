// Shared renderers, detail drawers and the chain comparison tool.
import { h, clear, arabic, chip, fmt, toast, downloadJSON } from "./util.js";
import { state, getIndex, nodeInfo, sourceTitle, fileUrl, navigate, stdKey } from "./store.js";

// ------------------------------------------------------------------ drawer
let lastFocus = null;
export function openDrawer(title, body, { subtitle = null } = {}) {
  closeDrawer();
  lastFocus = document.activeElement;
  const backdrop = h("div", { class: "drawer-backdrop", onclick: closeDrawer });
  const closeBtn = h("button", { type: "button", class: "btn small", onclick: closeDrawer, "aria-label": "Close details" }, "Close ✕");
  const panel = h("aside", { class: "drawer", role: "dialog", "aria-modal": "true", "aria-label": title },
    h("div", { class: "drawer-head" }, h("div", {}, h("h3", {}, title), subtitle ? h("div", { class: "muted small" }, subtitle) : null), closeBtn),
    h("div", { class: "drawer-body" }, body));
  document.body.append(backdrop, panel);
  closeBtn.focus();
}
export function closeDrawer() {
  document.querySelectorAll(".drawer, .drawer-backdrop").forEach((e) => e.remove());
  if (lastFocus && document.body.contains(lastFocus)) lastFocus.focus();
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

// ------------------------------------------------------------------ small renderers
export function narratorLink(idx, id, label = null) {
  const info = nodeInfo(idx, id);
  return h("button", { type: "button", class: "linkish", onclick: () => openNarrator(id) }, label || info.label);
}
export function chainLink(id, label = null) {
  return h("button", { type: "button", class: "linkish mono", onclick: () => openChain(id) }, label || id);
}
export function narrationLink(id) {
  return h("button", { type: "button", class: "linkish mono", onclick: () => openNarration(id) }, id);
}
export function fileLink(path, line = null, text = "View file") {
  const url = fileUrl(path, line);
  if (!url) return h("span", { class: "mono small" }, path);
  return h("a", { href: url, target: "_blank", rel: "noopener noreferrer", class: "small" }, text);
}
export function sourceChip(idx, sid) {
  return h("span", { class: "chip", title: sourceTitle(idx, sid) }, sid);
}

export function statusChip(text) {
  const t = String(text || "");
  const kind = /confirmed/.test(t) ? "ok" : /ambiguous|potential|provisional/.test(t) ? "prov" :
    /unresolved|incomplete|omitted/.test(t) ? "warn" : "";
  return chip(t, kind);
}

function nodeClass(kind, mention) {
  if (kind === "gap") return "gap";
  if (kind === "anonymous") return "anon";
  if (kind === "descriptor") return "desc";
  if (kind === "scoped" || kind === "provisional") return "scoped";
  return mention && mention.r === "compiler-side" ? "compiler" : "";
}

// Chain of an occurrence, using the names exactly as recorded.
export function occurrenceChain(idx, occ, { highlight = new Set(), diff = new Set(), arabicNames = false } = {}) {
  const wrap = h("div", { class: `chain${arabicNames ? " ar-chain" : ""}`, lang: arabicNames ? "ar" : null });
  const key = stdKey();
  occ.m.forEach((m, i) => {
    if (i) {
      const cite = occ.links[i - 1] === "~";
      wrap.appendChild(h("span", { class: `arrow${cite ? " cite" : ""}`, title: cite ? "citation (no direct hearing stated)" : "narrated from" }, arabicNames ? "←" : (cite ? "⇢" : "→")));
    }
    const id = key === "c" ? m.c : m.p;
    const ident = idx.identities.get(m.c);
    const kind = m.k === "narrator" ? (key === "c" ? ident?.kind : (idx.groups.get(id)?.provisional ? "provisional" : ident?.kind)) : m.k;
    const label = arabicNames ? (m.ar || "—") : m.n;
    const title = [m.x ? `Expanded: ${m.x}` : null, m.al?.length ? `Also: ${m.al.join(", ")}` : null,
      m.no?.length ? `Note: ${m.no.join("; ")}` : null, ident ? `Identity: ${ident.status}` : null,
      m.r === "compiler-side" ? "Compiler-side segment" : null].filter(Boolean).join("\n");
    const cls = `node ${nodeClass(kind, m)}${highlight.has(id) ? " hl" : ""}${diff.has(i) ? " diff" : ""}`;
    if (m.k === "gap") wrap.appendChild(h("span", { class: cls, title: title || null }, `[${label}]`));
    else wrap.appendChild(h("button", { type: "button", class: cls, title: title || null, lang: arabicNames ? "ar" : null,
      onclick: () => openNarrator(id) }, label));
  });
  return wrap;
}

// Chain of identity IDs (unique chain rows).
export function sequenceChain(idx, seq, links = [], { highlight = new Set(), diff = new Set() } = {}) {
  const wrap = h("div", { class: "chain" });
  seq.forEach((id, i) => {
    if (i) {
      const cite = links[i - 1] === "~";
      wrap.appendChild(h("span", { class: `arrow${cite ? " cite" : ""}` }, cite ? "⇢" : "→"));
    }
    const info = nodeInfo(idx, id);
    const cls = `node ${nodeClass(info.kind)}${highlight.has(id) ? " hl" : ""}${diff.has(i) ? " diff" : ""}`;
    if (info.kind === "gap") wrap.appendChild(h("span", { class: cls }, `[${info.label}]`));
    else wrap.appendChild(h("button", { type: "button", class: cls, title: info.ident?.status || (info.group ? "provisional group" : ""),
      onclick: () => openNarrator(id) }, info.label));
  });
  return wrap;
}

export function arabicSequence(idx, seq) {
  const names = seq.map((id) => nodeInfo(idx, id).arabic).filter(Boolean);
  if (names.length < Math.max(2, seq.length - 1)) return null;
  return h("div", { class: "chain ar-chain", lang: "ar", dir: "rtl" }, names.map((n, i) => [i ? h("span", { class: "arrow" }, "←") : null, h("span", { class: "node" }, n)]));
}

export function referenceText(n) {
  if (!n) return "";
  const f = n.fields || {};
  const parts = [];
  const pick = (...keys) => keys.map((k) => f[k]).find(Boolean);
  const num = pick("hadith number", "narration number", "biographical entry", "entry", "in-book reference");
  const vol = pick("volume and pages", "volume and pages (supplied)", "volume", "location");
  const page = pick("pages", "page");
  if (num) parts.push(`no. ${num}`);
  if (vol) parts.push(vol);
  if (page && !String(vol || "").includes(page)) parts.push(`p. ${page}`);
  return parts.join(" · ");
}

// ------------------------------------------------------------------ narrator detail
export async function openNarrator(id) {
  const idx = await getIndex();
  const info = nodeInfo(idx, id);
  const body = h("div");
  const isGroup = id.startsWith("P");
  const ident = info.ident;
  const group = info.group;
  const stats = isGroup ? group?.stats : ident?.stats;
  const dl = h("dl", { class: "kv" });
  const add = (k, v) => { if (v !== null && v !== undefined && v !== "") dl.append(h("dt", {}, k), h("dd", {}, v)); };
  add("Name", info.label);
  add("Arabic", arabic(info.arabic) || h("span", { class: "muted" }, "not recorded"));
  add("Dashboard ID", h("code", {}, id));
  if (ident?.register_id) add("Register ID", h("code", {}, ident.register_id));
  if (ident) add("Identity status", statusChip(ident.status));
  if (group) add("Identity status", group.provisional ? chip("provisional group (includes potential matches)", "prov") : chip("confirmed identity", "ok"));
  if (ident?.narration_id) add("Scope", h("span", {}, "Unresolved name, kept separate within ", narrationLink(ident.narration_id)));
  if (ident?.provisional && state.standard === "confirmed") add("Provisional group", narratorLink(idx, ident.provisional, idx.groups.get(ident.provisional)?.display));
  if (stats) {
    add("Recorded appearances", fmt(stats.appearances));
    add("Distinct isnāds", fmt(stats.chains));
    add("Narrations", fmt(stats.narrations));
    add("Hadith books", fmt(stats.sources));
    if (stats.compiler_side) add("As collector / compiler-side", fmt(stats.compiler_side));
  }
  body.appendChild(dl);
  body.appendChild(h("div", { class: "toolbar" },
    h("button", { type: "button", class: "btn primary small", onclick: () => { closeDrawer(); navigate("network", { focus: id }); } }, "Highlight in network"),
    h("button", { type: "button", class: "btn small", onclick: () => { closeDrawer(); navigate("chains", { narrator: id }); } }, "Isnāds containing this narrator")));

  if (ident?.forms?.length) {
    body.appendChild(h("h4", {}, "Recorded name forms"));
    body.appendChild(h("ul", { class: "list-plain" }, ident.forms.map((f) => h("li", {}, f.form, " ",
      f.count ? chip(`${f.count}×`) : chip("documented form", "accent")))));
    if (ident.arabic_forms?.length > 1) body.appendChild(h("p", {}, "Arabic forms: ", ident.arabic_forms.map((a, i) => [i ? " · " : "", arabic(a)])));
  }
  if (group) {
    body.appendChild(h("h4", {}, `Members (${group.members.length})`));
    body.appendChild(h("ul", { class: "list-plain" }, group.members.map((m) => {
      const mi = idx.identities.get(m);
      return h("li", {}, narratorLink(idx, m, mi?.display || m), " ", mi ? statusChip(mi.status) : null, mi?.narration_id ? h("span", { class: "muted small" }, ` in ${mi.narration_id}`) : null);
    })));
    if (group.links?.length) {
      body.appendChild(h("h4", {}, "Why these were grouped (potential matches)"));
      body.appendChild(h("ul", { class: "list-plain" }, group.links.map((l) => h("li", { class: "small" },
        nodeInfo(idx, l.a).label, " ↔ ", nodeInfo(idx, l.b).label, ": ", h("em", {}, l.reason), l.detail ? h("span", { class: "muted" }, ` (${l.detail})`) : null))));
    }
  }
  if (ident?.evidence?.length) {
    body.appendChild(h("h4", {}, "Identity evidence"));
    body.appendChild(h("ul", { class: "list-plain" }, ident.evidence.map((e) => h("li", { class: "small" },
      h("strong", {}, e.type), ": ", e.a, " = ", e.b, e.record ? [" — ", narrationLink(e.record)] : null, e.detail ? h("span", { class: "muted" }, ` (${e.detail})`) : null))));
  }
  if (stats) {
    const rel = (title, list, dir) => {
      if (!list?.length) return;
      body.appendChild(h("h4", {}, title));
      body.appendChild(h("ul", { class: "list-plain" }, list.slice(0, 40).map(([oid, n]) => h("li", { class: "small" },
        narratorLink(idx, oid), ` — ${n} occurrence${n === 1 ? "" : "s"} `,
        h("button", { type: "button", class: "btn small ghost", onclick: () => dir === "t" ? openEdge(id, oid) : openEdge(oid, id) }, "relationship")))));
    };
    rel("Narrates from (teachers)", stats.teachers, "t");
    rel("Narrated to (students / collectors)", stats.students, "s");
    rel("Cited without a stated hearing", stats.citations, "t");
    if (stats.narration_ids?.length) {
      body.appendChild(h("h4", {}, "Narrations"));
      body.appendChild(h("div", { class: "chips" }, stats.narration_ids.map((n) => narrationLink(n))));
    }
    if (stats.chain_ids?.length) {
      body.appendChild(h("h4", {}, "Distinct isnāds"));
      body.appendChild(h("div", { class: "chips" }, stats.chain_ids.slice(0, 120).map((c) => chainLink(c))));
    }
  }
  openDrawer(info.label, body, { subtitle: isGroup ? "Provisional narrator group" : "Narrator" });
}

// ------------------------------------------------------------------ relationship detail
export async function openEdge(a, b) {
  const idx = await getIndex();
  const key = stdKey();
  const occs = [];
  for (const o of idx.occurrences.values()) {
    if (!o.counted) continue;
    for (let i = 0; i < o.m.length - 1; i++) {
      const x = key === "c" ? o.m[i].c : o.m[i].p;
      const y = key === "c" ? o.m[i + 1].c : o.m[i + 1].p;
      if (x === a && y === b) { occs.push({ o, i }); break; }
    }
  }
  const chains = new Set(occs.map(({ o }) => o[key].chain));
  const sources = new Set(occs.map(({ o }) => o.source));
  const body = h("div",
    h("p", {}, narratorLink(idx, a), " narrated from ", narratorLink(idx, b), "."),
    h("dl", { class: "kv" },
      h("dt", {}, "Occurrences"), h("dd", {}, fmt(occs.length)),
      h("dt", {}, "Distinct isnāds"), h("dd", {}, fmt(chains.size)),
      h("dt", {}, "Hadith books"), h("dd", {}, [...sources].sort().map((s) => [sourceChip(idx, s), " "])),
      h("dt", {}, "Citation link"), h("dd", {}, occs.some(({ o, i }) => o.links[i] === "~") ? "yes (cited, no hearing stated)" : "no")));
  body.appendChild(h("h4", {}, "Occurrences"));
  body.appendChild(h("ul", { class: "list-plain" }, occs.map(({ o }) => h("li", { class: "small" },
    narrationLink(o.narration_id), ` route ${o.route} · `, sourceTitle(idx, o.source), " · ", chainLink(o[key].chain), " · ", fileLink(o.path, o.line)))));
  openDrawer("Transmission relationship", body, { subtitle: `${nodeInfo(idx, a).label} → ${nodeInfo(idx, b).label}` });
}

// ------------------------------------------------------------------ chain detail
export async function openChain(id, level = null) {
  const idx = await getIndex();
  const std = state.standard;
  const lvl = level || (id.includes("CR-") ? "core" : "complete");
  const c = idx.chains[std][lvl].get(id) || idx.chains.confirmed[lvl].get(id) || idx.chains.provisional[lvl].get(id);
  if (!c) { toast(`Chain ${id} is not part of the ${std} standard.`); return; }
  const body = h("div");
  body.appendChild(h("div", { class: "chips", style: { marginBottom: "10px" } },
    chip(lvl === "core" ? "core route" : "complete isnād", "accent"),
    chip(c.duplicate_class || ""), chip(c.cross_source ? `shared by ${c.n_src} books` : "source-exclusive", c.cross_source ? "ok" : ""),
    chip(c.completeness, c.completeness === "complete" ? "ok" : "warn")));
  body.appendChild(sequenceChain(idx, c.seq, c.links));
  const ar = arabicSequence(idx, c.seq);
  if (ar) body.appendChild(ar);
  body.appendChild(h("dl", { class: "kv" },
    h("dt", {}, "Identifier"), h("dd", {}, h("code", {}, c.id)),
    h("dt", {}, "Length"), h("dd", {}, fmt(c.length)),
    h("dt", {}, "Recorded occurrences"), h("dd", {}, fmt(c.n_occ)),
    h("dt", {}, "Hadith books"), h("dd", {}, Object.entries(c.sources).map(([s, n]) => [sourceChip(idx, s), ` ${n}× `])),
    h("dt", {}, "Narrations"), h("dd", {}, fmt(c.n_nar)),
    c.core ? [h("dt", {}, "Core route"), h("dd", {}, chainLink(c.core))] : null,
    c.complete_variants?.length ? [h("dt", {}, "Complete isnāds with this core"), h("dd", {}, c.complete_variants.map((v) => [chainLink(v), " "]))] : null,
    c.potential_duplicates?.length ? [h("dt", {}, "Potential duplicates"), h("dd", {}, c.potential_duplicates.map((v) => [chainLink(v), " "]), h("div", { class: "muted small" }, "Identical if pending identity matches are confirmed."))] : null,
    c.confirmed_members?.length > 1 ? [h("dt", {}, "Confirmed chains merged here"), h("dd", {}, c.confirmed_members.map((v) => [chainLink(v), " "]))] : null));
  body.appendChild(h("div", { class: "toolbar" },
    h("button", { type: "button", class: "btn primary small", onclick: () => { closeDrawer(); navigate("network", { chain: c.id }); } }, "Visualise in network"),
    h("button", { type: "button", class: "btn small", onclick: () => addToCompare(c.id) }, "Add to comparison"),
    h("button", { type: "button", class: "btn small", onclick: () => downloadJSON(`${c.id}.json`, c) }, "Export JSON")));
  body.appendChild(h("h4", {}, `Why ${c.n_occ} recorded occurrence${c.n_occ === 1 ? " is" : "s are"} one ${lvl === "core" ? "core route" : "unique isnād"}`));
  body.appendChild(h("p", { class: "small muted" }, "Each occurrence below resolves, position by position, to the same narrator identities in the same order. Names are shown exactly as recorded in each file."));
  for (const oid of c.occ) {
    const o = idx.occurrences.get(oid);
    if (!o) continue;
    const n = idx.narrations.get(o.narration_id);
    body.appendChild(h("div", { class: "route-card" },
      h("header", {}, h("span", {}, narrationLink(o.narration_id), ` · route ${o.route} · `, h("strong", {}, sourceTitle(idx, o.source))),
        fileLink(o.path, o.line)),
      referenceText(n) ? h("div", { class: "muted small" }, referenceText(n)) : null,
      occurrenceChain(idx, o),
      o.m.some((m) => m.ar) ? occurrenceChain(idx, o, { arabicNames: true }) : null));
  }
  openDrawer(lvl === "core" ? "Core transmission route" : "Unique isnād", body, { subtitle: c.id });
}

// ------------------------------------------------------------------ narration detail
export async function openNarration(id) {
  const idx = await getIndex();
  const n = idx.narrations.get(id);
  const occs = idx.occByNarration.get(id) || [];
  const key = stdKey();
  const body = h("div");
  if (!n) { toast(`Narration ${id} not found`); return; }
  const counted = occs.filter((o) => o.counted);
  const distinct = new Set(counted.map((o) => o[key].chain));
  const cores = new Set(counted.map((o) => o[key].core).filter(Boolean));
  body.appendChild(h("dl", { class: "kv" },
    h("dt", {}, "Narration ID"), h("dd", {}, h("code", {}, n.id)),
    h("dt", {}, "Hadith book"), h("dd", {}, sourceTitle(idx, n.source), " ", sourceChip(idx, n.source)),
    h("dt", {}, "Folder"), h("dd", {}, h("code", {}, n.folder || ".")),
    h("dt", {}, "File"), h("dd", {}, fileLink(n.path, null, n.path)),
    referenceText(n) ? [h("dt", {}, "Source reference"), h("dd", {}, referenceText(n))] : null,
    n.fields?.compiler ? [h("dt", {}, "Compiler"), h("dd", {}, n.fields.compiler)] : null,
    h("dt", {}, "Isnād occurrences"), h("dd", {}, `${fmt(counted.length)} counted${occs.length > counted.length ? ` (+${occs.length - counted.length} not counted separately)` : ""}`),
    h("dt", {}, "Distinct complete isnāds"), h("dd", {}, fmt(distinct.size)),
    h("dt", {}, "Distinct core routes"), h("dd", {}, fmt(cores.size))));
  if (n.flow_notes?.length) body.appendChild(h("div", { class: "note warn small" }, n.flow_notes.join(" ")));
  if (!occs.length) {
    body.appendChild(h("p", { class: "muted" }, "This record contains no isnād in its Isnad Flow section."));
    openDrawer(n.title || id, body, { subtitle: id });
    return;
  }
  const graphBox = h("div", { class: "mini-graph", role: "img", "aria-label": `Transmission tree of ${id}` });
  body.appendChild(h("h4", {}, "Transmission tree"));
  body.appendChild(h("p", { class: "small muted" }, "Earliest authority at the top, collector at the bottom; arrows point from a narrator to the person they narrated from. Select a route below to highlight it."));
  body.appendChild(graphBox);
  // Group identical chains while keeping every occurrence.
  const groups = new Map();
  for (const o of occs) {
    const k = o.counted ? o[key].chain : `excluded:${o.id}`;
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(o);
  }
  body.appendChild(h("h4", {}, `Recorded isnāds (${occs.length})`));
  let cy = null;
  const cards = [];
  for (const [k, list] of groups) {
    const o0 = list[0];
    const card = h("div", { class: "route-card" },
      h("header", {},
        h("span", {}, h("strong", {}, list.length > 1 ? `Routes ${list.map((o) => o.route).join(", ")}` : `Route ${o0.route}`),
          list.length > 1 ? chip(`${list.length} identical`, "ok") : null, " ",
          o0.counted ? chainLink(o0[key].chain) : chip("not counted separately", "warn")),
        h("span", { class: "chips" }, o0.flags.map((f) => chip(f, /gap|contextual|anonymous|descriptor/.test(f) ? "warn" : "")))),
      o0.label ? h("div", { class: "muted small" }, o0.label) : null,
      o0.branch?.length ? h("div", { class: "muted small" }, `Coupled-narrator branch: ${o0.branch.join("; ")}`) : null,
      occurrenceChain(idx, o0),
      o0.m.some((m) => m.ar) ? occurrenceChain(idx, o0, { arabicNames: true }) : null,
      o0.excluded_reason ? h("div", { class: "note warn small" }, o0.excluded_reason) : null,
      o0.boundary_basis ? h("div", { class: "muted small" }, `Compiler-side boundary: ${o0.boundary_basis}.`) : h("div", { class: "muted small" }, "Compiler-side boundary not documented (no core route)."),
      h("div", { class: "toolbar", style: { marginTop: "6px" } },
        h("button", { type: "button", class: "btn small", onclick: () => select(k) }, "Highlight"),
        fileLink(o0.path, o0.line, "View in file")));
    card.dataset.key = k;
    cards.push(card);
    body.appendChild(card);
  }
  const select = (k) => {
    cards.forEach((c) => c.classList.toggle("selected", c.dataset.key === k));
    if (!cy) return;
    cy.elements().removeClass("dim hl");
    const sel = cy.elements(`[route = "${k}"], [routes *= "|${k}|"]`);
    if (sel.length) { cy.elements().addClass("dim"); sel.removeClass("dim").addClass("hl"); }
  };
  openDrawer(n.title || id, body, { subtitle: id });
  cy = renderTree(graphBox, idx, [...groups.entries()].map(([k, list]) => ({ key: k, occ: list[0] })));
}

// Small dagre graph of a set of routes (narration tree / chain visualisation).
export function renderTree(container, idx, routes) {
  if (!window.cytoscape) { container.appendChild(h("p", { class: "muted small" }, "Graph library unavailable.")); return null; }
  try { if (window.cytoscapeDagre && !window.__dagreRegistered) { window.cytoscape.use(window.cytoscapeDagre); window.__dagreRegistered = true; } } catch { /* already registered */ }
  const key = stdKey();
  const nodes = new Map();
  const edges = new Map();
  for (const { key: rk, occ } of routes) {
    occ.m.forEach((m, i) => {
      const id = m.k === "gap" ? `gap:${occ.id}:${i}` : (key === "c" ? m.c : m.p);
      if (!nodes.has(id)) nodes.set(id, { id, label: m.k === "gap" ? `[${m.n}]` : (nodeInfo(idx, id).label || m.n), kind: m.k, routes: new Set() });
      nodes.get(id).routes.add(rk);
      if (i > 0) {
        const prev = occ.m[i - 1];
        const pid = prev.k === "gap" ? `gap:${occ.id}:${i - 1}` : (key === "c" ? prev.c : prev.p);
        const eid = `${pid}>${id}`;
        if (!edges.has(eid)) edges.set(eid, { id: eid, source: pid, target: id, routes: new Set(), cite: occ.links[i - 1] === "~" });
        edges.get(eid).routes.add(rk);
      }
    });
  }
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const els = [
    ...[...nodes.values()].map((n) => ({ data: { id: n.id, label: n.label, kind: n.kind, routes: `|${[...n.routes].join("|")}|`, route: n.routes.size === 1 ? [...n.routes][0] : "" } })),
    ...[...edges.values()].map((e) => ({ data: { id: e.id, source: e.source, target: e.target, cite: e.cite ? 1 : 0, routes: `|${[...e.routes].join("|")}|`, route: e.routes.size === 1 ? [...e.routes][0] : "" } })),
  ];
  const cy = window.cytoscape({
    container, elements: els, wheelSensitivity: 0.3, boxSelectionEnabled: false,
    style: [
      { selector: "node", style: { label: "data(label)", "font-size": 10, "text-wrap": "wrap", "text-max-width": 90, "background-color": css("--c1"), color: css("--ink"), width: 14, height: 14, "text-valign": "bottom", "text-margin-y": 4 } },
      { selector: 'node[kind = "gap"]', style: { "background-color": css("--surface"), "border-width": 1, "border-style": "dashed", "border-color": css("--ink-3") } },
      { selector: "edge", style: { width: 1.6, "curve-style": "bezier", "target-arrow-shape": "triangle", "arrow-scale": 0.8, "line-color": css("--line-strong"), "target-arrow-color": css("--line-strong") } },
      { selector: "edge[cite = 1]", style: { "line-style": "dashed" } },
      { selector: ".dim", style: { opacity: 0.18 } },
      { selector: ".hl", style: { "background-color": css("--c2"), "line-color": css("--c2"), "target-arrow-color": css("--c2"), width: 3 } },
    ],
    layout: { name: window.cytoscapeDagre ? "dagre" : "breadthfirst", rankDir: "BT", nodeSep: 70, rankSep: 50, directed: true, padding: 12 },
  });
  cy.on("tap", "node", (e) => { const id = e.target.id(); if (!id.startsWith("gap:")) openNarrator(id); });
  return cy;
}

// ------------------------------------------------------------------ comparison
const compareSet = [];
export function addToCompare(id) {
  if (compareSet.includes(id)) { toast("Already selected for comparison"); return; }
  compareSet.push(id);
  if (compareSet.length > 2) compareSet.shift();
  if (compareSet.length === 2) openCompare(compareSet[0], compareSet[1]);
  else toast(`Selected ${id}. Choose a second isnād to compare.`);
}

function alignSequences(a, b) {
  // Longest-common-subsequence alignment of two identity sequences.
  const n = a.length, m = b.length;
  const L = Array.from({ length: n + 1 }, () => new Array(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const rows = [];
  let i = 0, j = 0;
  while (i < n || j < m) {
    if (i < n && j < m && a[i] === b[j]) { rows.push({ a: a[i], b: b[j], type: "same" }); i++; j++; }
    else if (i < n && j < m && L[i + 1][j] === L[i][j + 1] && L[i + 1][j + 1] === L[i][j]) { rows.push({ a: a[i], b: b[j], type: "diff" }); i++; j++; }
    else if (j >= m || (i < n && L[i + 1][j] >= L[i][j + 1])) { rows.push({ a: a[i], b: null, type: "ins" }); i++; }
    else { rows.push({ a: null, b: b[j], type: "ins" }); j++; }
  }
  return rows;
}

export async function openCompare(idA, idB) {
  const idx = await getIndex();
  const find = (id) => idx.chains[state.standard].complete.get(id) || idx.chains[state.standard].core.get(id) ||
    idx.chains.confirmed.complete.get(id) || idx.chains.provisional.complete.get(id);
  const A = find(idA), B = find(idB);
  if (!A || !B) { toast("Both isnāds must belong to the current identity standard."); return; }
  const rows = alignSequences(A.seq, B.seq);
  const same = rows.filter((r) => r.type === "same").length;
  const body = h("div",
    h("p", {}, `Aligned position by position (longest common subsequence). ${same} of ${rows.length} aligned positions agree.`),
    h("div", { class: "compare-grid" },
      h("div", {}, h("h4", {}, chainLink(A.id)), sequenceChain(idx, A.seq, A.links)),
      h("div", {}, h("h4", {}, chainLink(B.id)), sequenceChain(idx, B.seq, B.links))),
    h("div", { class: "table-wrap" }, h("table", { class: "align-table" },
      h("thead", {}, h("tr", {}, h("th", {}, "#"), h("th", {}, A.id), h("th", {}, B.id), h("th", {}, "Comparison"))),
      h("tbody", {}, rows.map((r, k) => {
        const ia = r.a ? nodeInfo(idx, r.a) : null, ib = r.b ? nodeInfo(idx, r.b) : null;
        const verdict = r.type === "same" ? "same narrator identity" : r.type === "diff"
          ? (ia && ib && ia.label === ib.label ? "same written name, different identity (unresolved)" : "different narrator")
          : "present in one chain only";
        return h("tr", { class: r.type }, h("td", {}, k + 1),
          h("td", {}, ia ? [narratorLink(idx, r.a), " ", ia.ident ? statusChip(ia.ident.status) : null] : "—"),
          h("td", {}, ib ? [narratorLink(idx, r.b), " ", ib.ident ? statusChip(ib.ident.status) : null] : "—"),
          h("td", {}, verdict));
      })))));
  compareSet.length = 0;
  openDrawer("Compare isnāds", body, { subtitle: `${A.id} vs ${B.id}` });
}
