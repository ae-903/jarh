import { h, clear, fmt, chip, select, normalise, cssVar, palette, download, downloadJSON, toast, debounce } from "../util.js";
import { state, load, getIndex, nodeInfo, sourceTitle } from "../store.js";
import { openNarrator, openEdge, chainLink, narrationLink } from "../common.js";

const MODES = [
  { value: "all", label: "1 · All recorded isnād occurrences", weight: "occ" },
  { value: "unique", label: "2 · Unique complete isnāds only", weight: "chains" },
  { value: "core", label: "3 · Unique core transmission routes", weight: "chains" },
  { value: "shared", label: "4 · Isnāds shared by several books", weight: "chains" },
  { value: "exclusive", label: "5 · Source-exclusive isnāds", weight: "chains" },
  { value: "review", label: "6 · Potential duplicate or unresolved isnāds", weight: "chains" },
];

export async function render(el, params) {
  await load("chains");
  const idx = await getIndex();
  const std = state.standard;
  const key = std === "confirmed" ? "c" : "p";
  const opts = { mode: "all", weight: "occ", layout: "cose", color: "status", book: "", folder: "", minLen: 0, maxLen: 0,
    minFreq: 0, labels: true, hops: 1 };
  let cy = null;
  let isolated = null;          // { label, chainIds:Set }

  if (!window.cytoscape) {
    el.appendChild(h("div", { class: "error-box" }, "The graph library could not be loaded."));
    return;
  }
  try { if (window.cytoscapeDagre && !window.__dagreRegistered) { window.cytoscape.use(window.cytoscapeDagre); window.__dagreRegistered = true; } } catch { /* registered */ }

  // ---------------------------------------------------------------- side panel
  const books = [...idx.sources.values()].sort((a, b) => a.display_title.localeCompare(b.display_title));
  const folders = [...new Set([...idx.narrations.values()].map((n) => n.folder || "."))].sort();
  const status = h("div", { class: "net-status", role: "status" }, "Building network…");
  const canvas = h("div", { class: "net-canvas", "aria-label": "Global isnād network graph" });
  const wrap = h("div", { class: "net-canvas-wrap" }, canvas, status);
  const searchBox = h("input", { type: "search", placeholder: "Narrator, narration ID or isnād ID…", "aria-label": "Search the network" });
  const searchResults = h("div", { class: "small" });
  const componentsBox = h("div", { class: "small" });
  const legend = h("div", { class: "legend" });
  const isolateInfo = h("div", { class: "small" });

  const field = (label, control) => h("label", { class: "field" }, label, control);
  const numInput = (prop, ph) => { const i = h("input", { type: "number", min: "0", placeholder: ph, "aria-label": ph }); i.addEventListener("change", () => { opts[prop] = Number(i.value) || 0; rebuild(); }); return i; };
  const modeSel = select(MODES.map((m) => ({ value: m.value, label: m.label })), opts.mode, (v) => { opts.mode = v; opts.weight = MODES.find((m) => m.value === v).weight; weightSel.value = opts.weight; rebuild(); });
  const weightSel = select([{ value: "occ", label: "Total recorded occurrences" }, { value: "chains", label: "Distinct-chain frequency" }], opts.weight, (v) => { opts.weight = v; rebuild(); });
  const side = h("div", { class: "net-side" },
    h("div", { class: "panel" }, h("h4", {}, "What to show"),
      field("Counting mode", modeSel),
      field("Node size and edge width reflect", weightSel),
      field("Hadith book", select([{ value: "", label: "All books" }, ...books.map((b) => ({ value: b.source_id, label: `${b.display_title} (${b.source_id})` }))], "", (v) => { opts.book = v; rebuild(); })),
      field("Folder", select([{ value: "", label: "All folders" }, ...folders.map((f) => ({ value: f, label: f }))], "", (v) => { opts.folder = v; rebuild(); })),
      h("div", { class: "toolbar" }, field("Min. length", numInput("minLen", "min")), field("Max. length", numInput("maxLen", "max")), field("Min. narrator frequency", numInput("minFreq", "min"))),
      field("Layout", select([{ value: "cose", label: "Force-directed network" }, { value: "dagre", label: "Hierarchical transmission layout" }], opts.layout, (v) => { opts.layout = v; runLayout(); })),
      field("Colour nodes by", select([{ value: "status", label: "Identity status" }, { value: "source", label: "Main hadith book" }, { value: "component", label: "Connected network" }], opts.color, (v) => { opts.color = v; recolor(); }))),
    h("div", { class: "panel" }, h("h4", {}, "Find and isolate"), searchBox, searchResults, isolateInfo),
    h("div", { class: "panel" }, h("h4", {}, "Legend"), legend),
    h("div", { class: "panel" }, h("h4", {}, "Independent networks"), componentsBox));
  searchBox.addEventListener("input", debounce(() => doSearch(searchBox.value), 200));

  const overlay = h("div", { class: "net-overlay" },
    h("button", { type: "button", class: "btn small", onclick: () => cy && cy.fit(undefined, 30) }, "Fit"),
    h("button", { type: "button", class: "btn small", onclick: () => { isolated = null; clear(isolateInfo); opts.hops = 1; rebuild(); } }, "Reset"),
    (() => { const b = h("button", { type: "button", class: "btn small", "aria-pressed": "true" }, "Labels"); b.addEventListener("click", () => { opts.labels = !opts.labels; b.setAttribute("aria-pressed", String(opts.labels)); styleLabels(); }); return b; })(),
    (() => { const b = h("button", { type: "button", class: "btn small", "aria-pressed": "false", title: "Highlight neighbours up to two steps away" }, "2-step neighbours"); b.addEventListener("click", () => { opts.hops = opts.hops === 1 ? 2 : 1; b.setAttribute("aria-pressed", String(opts.hops === 2)); }); return b; })(),
    h("button", { type: "button", class: "btn small", onclick: () => toggleFullscreen(wrap) }, "Fullscreen"),
    h("button", { type: "button", class: "btn small", onclick: () => exportPNG() }, "PNG"),
    h("button", { type: "button", class: "btn small", onclick: () => exportJSON() }, "JSON"));
  wrap.appendChild(overlay);

  el.appendChild(h("div", { class: "view-head" }, h("div", {}, h("h2", {}, "Global Isnād Network"),
    h("p", {}, "Each node is a narrator identity (or an unresolved reference, kept separate); each arrow is a documented transmission relationship and points from a narrator to the person they narrated from — the same direction as the Isnad Flow lines in the narration files. In the hierarchical layout the earliest authorities are at the top and collectors at the bottom. Only recorded chains are drawn; paths through the network that no record states are not isnāds."))));
  el.appendChild(h("div", { class: "net-layout" }, side, wrap));

  // ---------------------------------------------------------------- data selection
  function selectedChains() {
    const level = opts.mode === "core" ? "core" : "complete";
    const table = idx.chains[std][level];
    const out = [];
    for (const c of table.values()) {
      if (opts.mode === "shared" && !c.cross_source) continue;
      if (opts.mode === "exclusive" && c.cross_source) continue;
      if (opts.mode === "review" && c.classified && !(c.potential_duplicates?.length || (c.confirmed_members || []).length > 1)) continue;
      let occs = c.occ.map((o) => idx.occurrences.get(o)).filter(Boolean);
      if (opts.book) occs = occs.filter((o) => o.source === opts.book);
      if (opts.folder) occs = occs.filter((o) => (o.folder || ".") === opts.folder);
      if (!occs.length) continue;
      if (opts.minLen && c.length < opts.minLen) continue;
      if (opts.maxLen && c.length > opts.maxLen) continue;
      if (isolated && !isolated.chainIds.has(c.id)) continue;
      out.push({ c, occs });
    }
    return out;
  }

  function buildElements() {
    const nodes = new Map();
    const edges = new Map();
    for (const { c, occs } of selectedChains()) {
      const w = opts.weight === "occ" ? occs.length : 1;
      const seq = c.seq;
      seq.forEach((id, i) => {
        if (id === "GAP" || id.startsWith("G-")) return;
        let n = nodes.get(id);
        if (!n) { n = { id, w: 0, chains: new Set(), sources: new Map(), compiler: 0 }; nodes.set(id, n); }
        n.w += w;
        n.chains.add(c.id);
        for (const o of occs) n.sources.set(o.source, (n.sources.get(o.source) || 0) + 1);
        if (i < seq.length - 1) {
          const t = seq[i + 1];
          if (t === "GAP" || t.startsWith("G-")) return;
          const eid = `${id}>${t}`;
          let e = edges.get(eid);
          if (!e) { e = { id: eid, source: id, target: t, w: 0, chains: new Set(), cite: false }; edges.set(eid, e); }
          e.w += w;
          e.chains.add(c.id);
          if (c.links[i] === "~") e.cite = true;
        }
      });
    }
    if (opts.minFreq) {
      for (const [id, n] of nodes) if (n.w < opts.minFreq) nodes.delete(id);
      for (const [id, e] of edges) if (!nodes.has(e.source) || !nodes.has(e.target)) edges.delete(id);
    }
    const maxW = Math.max(1, ...[...nodes.values()].map((n) => n.w));
    const maxE = Math.max(1, ...[...edges.values()].map((e) => e.w));
    const showAllLabels = nodes.size <= 80;
    return {
      count: { nodes: nodes.size, edges: edges.size },
      elements: [
        ...[...nodes.values()].map((n) => {
          const info = nodeInfo(idx, n.id);
          const top = [...n.sources.entries()].sort((a, b) => b[1] - a[1])[0];
          const important = showAllLabels || n.w >= maxW * 0.12;
          return { data: { id: n.id, label: info.label, w: n.w, size: 14 + 40 * Math.sqrt(n.w / maxW), kind: info.kind,
            src: top ? top[0] : "", chains: n.chains.size, important: important ? 1 : 0, fs: important && !showAllLabels ? 26 : 11 } };
        }),
        ...[...edges.values()].map((e) => ({ data: { id: e.id, source: e.source, target: e.target, w: e.w, width: 1 + 7 * (e.w / maxE), cite: e.cite ? 1 : 0, chains: e.chains.size } })),
      ],
    };
  }

  // ---------------------------------------------------------------- rendering
  function style() {
    const ink = cssVar("--ink"), line = cssVar("--line-strong"), accent = cssVar("--accent");
    return [
      { selector: "node", style: { width: "data(size)", height: "data(size)", "background-color": accent, "border-width": 1, "border-color": cssVar("--surface"),
        label: "data(label)", "font-size": "data(fs)", color: ink, "text-valign": "bottom", "text-margin-y": 3, "text-wrap": "wrap", "text-max-width": 120,
        "min-zoomed-font-size": 8, "text-outline-color": cssVar("--surface"), "text-outline-width": 2 } },
      { selector: "node[important = 0]", style: { "min-zoomed-font-size": 10 } },
      { selector: 'node[kind = "scoped"], node[kind = "provisional"]', style: { "border-style": "dashed", "border-width": 2, "border-color": cssVar("--prov") } },
      { selector: 'node[kind = "anonymous"], node[kind = "descriptor"]', style: { shape: "diamond" } },
      { selector: "edge", style: { width: "data(width)", "curve-style": "bezier", "line-color": line, "target-arrow-color": line, "target-arrow-shape": "triangle", "arrow-scale": 0.7, opacity: 0.85 } },
      { selector: "edge[cite = 1]", style: { "line-style": "dashed" } },
      { selector: ".nolabel", style: { label: "" } },
      { selector: ".dim", style: { opacity: 0.12 } },
      { selector: ".hl", style: { opacity: 1, "line-color": cssVar("--c2"), "target-arrow-color": cssVar("--c2"), "border-color": cssVar("--c2"), "border-width": 3, "z-index": 10 } },
      { selector: "node:selected", style: { "border-color": cssVar("--focus"), "border-width": 4 } },
    ];
  }

  function rebuild() {
    if (!canvas.isConnected) return;
    const { elements, count } = buildElements();
    if (cy) cy.destroy();
    cy = window.cytoscape({ container: canvas, elements, style: style(), wheelSensitivity: 0.25, minZoom: 0.05, maxZoom: 4, boxSelectionEnabled: false });
    cy.on("tap", "node", (e) => { highlightNeighbourhood(e.target); openNarrator(e.target.id()); });
    cy.on("tap", "edge", (e) => { highlightEdge(e.target); openEdge(e.target.data("source"), e.target.data("target")); });
    cy.on("tap", (e) => { if (e.target === cy) cy.elements().removeClass("dim hl"); });
    status.textContent = `${fmt(count.nodes)} narrators · ${fmt(count.edges)} relationships · ${MODES.find((m) => m.value === opts.mode).label.slice(4)}${opts.book ? ` · ${opts.book}` : ""}${isolated ? ` · isolated: ${isolated.label}` : ""}`;
    recolor();
    styleLabels();
    runLayout();
    renderComponents();
    renderLegend();
  }

  function runLayout() {
    if (!cy) return;
    const n = cy.nodes().length;
    const useDagre = (opts.layout === "dagre" || isolated) && window.cytoscapeDagre;
    const layout = useDagre
      ? { name: "dagre", rankDir: "BT", nodeSep: 18, rankSep: 60, edgeSep: 8, animate: false, padding: 20 }
      : { name: "cose", animate: false, randomize: true, nodeRepulsion: () => 9000, idealEdgeLength: () => 70, edgeElasticity: () => 80,
          gravity: 0.25, numIter: n > 800 ? 600 : 1500, padding: 20, componentSpacing: 60, nodeDimensionsIncludeLabels: false };
    cy.layout(layout).run();
    cy.fit(undefined, 30);
  }

  function styleLabels() {
    if (!cy) return;
    cy.nodes().toggleClass("nolabel", !opts.labels);
  }

  function recolor() {
    if (!cy) return;
    const pal = palette();
    if (opts.color === "status") {
      cy.nodes().forEach((n) => {
        const k = n.data("kind");
        n.style("background-color", k === "scoped" || k === "provisional" ? cssVar("--prov") : k === "anonymous" || k === "descriptor" ? cssVar("--danger") : cssVar("--accent"));
      });
    } else if (opts.color === "source") {
      const counts = new Map();
      cy.nodes().forEach((n) => counts.set(n.data("src"), (counts.get(n.data("src")) || 0) + 1));
      const order = [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([s]) => s);
      cy.nodes().forEach((n) => { const i = order.indexOf(n.data("src")); n.style("background-color", i >= 0 && i < pal.length - 1 ? pal[i] : cssVar("--ink-3")); });
      sourceOrder = order;
    } else {
      cy.elements().components().forEach((comp, i) => comp.nodes().style("background-color", pal[i % pal.length]));
    }
    renderLegend();
  }
  let sourceOrder = [];

  function renderLegend() {
    clear(legend);
    const sw = (color, text, shape = "") => h("div", {}, h("span", { class: "sw", style: { background: color, borderRadius: shape === "diamond" ? "2px" : "50%", transform: shape === "diamond" ? "rotate(45deg) scale(.8)" : null } }), text);
    if (opts.color === "status") {
      legend.append(sw(cssVar("--accent"), "Identified narrator"),
        sw(cssVar("--prov"), std === "confirmed" ? "Unresolved short/common name (kept separate per record)" : "Provisional group (includes potential matches)"),
        sw(cssVar("--danger"), "Unnamed narrator or descriptive reference", "diamond"));
    } else if (opts.color === "source") {
      const pal = palette();
      sourceOrder.slice(0, pal.length - 1).forEach((s, i) => legend.append(sw(pal[i], `${s} — ${sourceTitle(idx, s)}`)));
      legend.append(sw(cssVar("--ink-3"), "Other books"));
    } else {
      legend.append(h("div", {}, "Each colour is one connected network."));
    }
    legend.append(h("div", {}, h("span", { class: "ln" }), "narrated from (arrow towards the teacher)"),
      h("div", {}, h("span", { class: "ln dash" }), "citation without a stated hearing"),
      h("div", { class: "muted" }, `Size and width: ${opts.weight === "occ" ? "recorded occurrences" : "number of distinct chains"}.`));
  }

  function renderComponents() {
    clear(componentsBox);
    if (!cy) return;
    const comps = cy.elements().components().map((c) => ({ c, n: c.nodes().length })).sort((a, b) => b.n - a.n);
    componentsBox.append(h("div", { class: "muted" }, `${comps.length} connected network${comps.length === 1 ? "" : "s"}`));
    const list = h("ul", { class: "list-plain" });
    comps.slice(0, 12).forEach(({ c, n }, i) => {
      const top = c.nodes().sort((a, b) => b.data("w") - a.data("w"))[0];
      list.appendChild(h("li", {}, h("button", { type: "button", class: "linkish", onclick: () => focusCollection(c) }, `#${i + 1}: ${n} narrators`),
        top ? h("span", { class: "muted" }, ` (incl. ${top.data("label")})`) : null));
    });
    componentsBox.append(list);
  }

  function focusCollection(col) {
    cy.elements().addClass("dim").removeClass("hl");
    col.removeClass("dim").addClass("hl");
    cy.animate({ fit: { eles: col, padding: 40 } }, { duration: 300 });
  }
  function highlightNeighbourhood(node) {
    let nb = node.closedNeighborhood();
    if (opts.hops === 2) nb = nb.union(nb.nodes().closedNeighborhood());
    cy.elements().addClass("dim").removeClass("hl");
    nb.removeClass("dim").addClass("hl");
  }
  function highlightEdge(edge) {
    const chains = new Set();
    for (const c of selectedChains()) {
      const s = c.c.seq;
      for (let i = 0; i < s.length - 1; i++) if (s[i] === edge.data("source") && s[i + 1] === edge.data("target")) chains.add(c.c);
    }
    highlightChains([...chains]);
  }
  function highlightChains(chainRows) {
    if (!cy) return;
    cy.elements().addClass("dim").removeClass("hl");
    for (const c of chainRows) {
      c.seq.forEach((id, i) => {
        cy.getElementById(id).removeClass("dim").addClass("hl");
        if (i < c.seq.length - 1) cy.getElementById(`${id}>${c.seq[i + 1]}`).removeClass("dim").addClass("hl");
      });
    }
  }

  function isolate(label, chainIds) {
    isolated = { label, chainIds: new Set(chainIds) };
    clear(isolateInfo);
    isolateInfo.append(h("p", {}, chip("isolated", "accent"), ` ${label} (${chainIds.length} chain${chainIds.length === 1 ? "" : "s"}) `,
      h("button", { type: "button", class: "btn small", onclick: () => { isolated = null; clear(isolateInfo); rebuild(); } }, "Show all")));
    rebuild();
  }

  function doSearch(q) {
    clear(searchResults);
    const query = normalise(q).trim();
    if (!query) return;
    const level = opts.mode === "core" ? "core" : "complete";
    const chainHit = idx.chains[std][level].get(q.trim()) || idx.chains[std].complete.get(q.trim());
    if (chainHit) { searchResults.append(h("div", {}, chainLink(chainHit.id), " ", h("button", { type: "button", class: "btn small", onclick: () => isolate(chainHit.id, [chainHit.id]) }, "Isolate"))); }
    const narr = [...idx.narrations.keys()].filter((id) => normalise(id).includes(query)).slice(0, 6);
    for (const nid of narr) {
      const chainIds = (idx.occByNarration.get(nid) || []).filter((o) => o.counted).map((o) => o[key].chain);
      searchResults.append(h("div", {}, narrationLink(nid), " ", chainIds.length ? h("button", { type: "button", class: "btn small", onclick: () => isolate(nid, [...new Set(chainIds)]) }, "Isolate its isnāds") : h("span", { class: "muted" }, "no isnād")));
    }
    if (cy) {
      const nodes = cy.nodes().filter((n) => normalise(`${n.data("label")} ${nodeInfo(idx, n.id()).arabic || ""}`).includes(query)).slice(0, 10);
      nodes.forEach((n) => searchResults.append(h("div", {},
        h("button", { type: "button", class: "linkish", onclick: () => { cy.$(":selected").unselect(); n.select(); highlightNeighbourhood(n); cy.animate({ center: { eles: n }, zoom: 1.4 }, { duration: 300 }); } }, n.data("label")),
        " ", h("button", { type: "button", class: "btn small", onclick: () => {
          const chainIds = [...idx.chains[std][level].values()].filter((c) => c.seq.includes(n.id())).map((c) => c.id);
          isolate(n.data("label"), chainIds);
        } }, "Isolate chains"))));
      if (!nodes.length && !narr.length && !chainHit) searchResults.append(h("div", { class: "muted" }, "No match in the current graph."));
    }
  }

  function exportPNG() {
    if (!cy) return;
    const blob = cy.png({ output: "blob", full: true, scale: 2, bg: cssVar("--surface") });
    download(`isnad-network-${std}-${opts.mode}.png`, blob);
  }
  function exportJSON() {
    if (!cy) return;
    downloadJSON(`isnad-network-${std}-${opts.mode}.json`, {
      generated_from: state.manifest?.commit?.sha, standard: std, mode: opts.mode, weight: opts.weight,
      filters: { book: opts.book, folder: opts.folder, minLen: opts.minLen, maxLen: opts.maxLen, minFreq: opts.minFreq, isolated: isolated?.label || null },
      nodes: cy.nodes().map((n) => ({ id: n.id(), label: n.data("label"), arabic: nodeInfo(idx, n.id()).arabic || null, weight: n.data("w"), chains: n.data("chains"), kind: n.data("kind") })),
      edges: cy.edges().map((e) => ({ narrator: e.data("source"), narrated_from: e.data("target"), weight: e.data("w"), chains: e.data("chains"), citation: !!e.data("cite") })),
    });
    toast("Graph dataset exported");
  }

  // ---------------------------------------------------------------- initial state from URL
  const start = () => {
    if (params.chain) {
      const c = idx.chains[std].complete.get(params.chain) || idx.chains[std].core.get(params.chain);
      if (c) { if (c.id.includes("CR-")) opts.mode = "core", modeSel.value = "core"; isolate(c.id, [c.id]); return; }
      toast(`Isnād ${params.chain} is not part of the ${std} standard`);
    }
    rebuild();
    if (params.focus && cy) {
      const n = cy.getElementById(params.focus);
      if (n && n.length) { n.select(); highlightNeighbourhood(n); cy.animate({ center: { eles: n }, zoom: 1.3 }, { duration: 300 }); }
      else toast("That narrator is not in the current graph");
    }
  };
  requestAnimationFrame(() => requestAnimationFrame(start));
  const onFs = () => { if (cy) { cy.resize(); cy.fit(undefined, 30); } };
  document.addEventListener("fullscreenchange", onFs);
  return () => { document.removeEventListener("fullscreenchange", onFs); if (cy) cy.destroy(); };
}

function toggleFullscreen(elm) {
  if (document.fullscreenElement) document.exitFullscreen();
  else if (elm.requestFullscreen) elm.requestFullscreen().catch(() => toast("Fullscreen is not available in this browser"));
}
