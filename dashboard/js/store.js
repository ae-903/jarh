// Dataset loading, indexes and global UI state.

export const state = {
  manifest: null,
  standard: "confirmed",
  view: "overview",
  params: {},
  listeners: new Set(),
};

const cache = new Map();
const pending = new Map();

try {
  const saved = localStorage.getItem("jarh-dashboard-standard");
  if (saved === "confirmed" || saved === "provisional") state.standard = saved;
} catch { /* storage unavailable */ }

export async function loadManifest() {
  // Always revalidate the manifest so a new deployment is picked up immediately.
  const res = await fetch(`data/manifest.json?t=${Date.now()}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`manifest.json could not be loaded (HTTP ${res.status})`);
  state.manifest = await res.json();
  return state.manifest;
}

export async function load(name) {
  if (cache.has(name)) return cache.get(name);
  if (pending.has(name)) return pending.get(name);
  const meta = state.manifest?.files?.[name];
  if (!meta) throw new Error(`Dataset '${name}' is not listed in the manifest.`);
  const p = fetch(`data/${meta.path}?v=${meta.hash}`).then(async (res) => {
    if (!res.ok) throw new Error(`${meta.path} could not be loaded (HTTP ${res.status})`);
    const json = await res.json();
    cache.set(name, json);
    pending.delete(name);
    return json;
  });
  pending.set(name, p);
  return p;
}

export async function loadAll(names) {
  return Promise.all(names.map(load));
}

export function setStandard(std) {
  state.standard = std;
  try { localStorage.setItem("jarh-dashboard-standard", std); } catch { /* ignore */ }
  for (const fn of state.listeners) fn();
}

export const stdKey = () => (state.standard === "confirmed" ? "c" : "p");
export const isProvisional = () => state.standard === "provisional";

// ------------------------------------------------------------------ indexes
let indexes = null;
export async function getIndex() {
  if (indexes) return indexes;
  const [occ, chains, narrators, sources, narrations] = await loadAll(["occurrences", "chains", "narrators", "sources", "narrations"]);
  const occurrences = new Map(occ.occurrences.map((o) => [o.id, o]));
  const identities = new Map(narrators.identities.map((i) => [i.id, i]));
  const groups = new Map(narrators.provisional_groups.map((g) => [g.id, g]));
  const chainMaps = {};
  for (const std of ["confirmed", "provisional"]) {
    chainMaps[std] = {
      complete: new Map(chains[std].complete.map((c) => [c.id, c])),
      core: new Map(chains[std].core.map((c) => [c.id, c])),
    };
  }
  const sourceMap = new Map(sources.sources.map((s) => [s.source_id, s]));
  const narrationMap = new Map(narrations.narrations.map((n) => [n.id, n]));
  const occByNarration = new Map();
  for (const o of occ.occurrences) {
    if (!occByNarration.has(o.narration_id)) occByNarration.set(o.narration_id, []);
    occByNarration.get(o.narration_id).push(o);
  }
  indexes = { occurrences, identities, groups, chains: chainMaps, sources: sourceMap, narrations: narrationMap,
              occByNarration, raw: { occ, chains, narrators, sources, narrations } };
  return indexes;
}

// Names of identities for the current standard.
export function nodeInfo(idx, id) {
  if (!id) return { label: "?", kind: "unknown" };
  if (id === "GAP") return { label: "omitted link", kind: "gap" };
  if (id.startsWith("P")) {
    const g = idx.groups.get(id);
    if (g) return { label: g.display, kind: g.provisional ? "provisional" : "shared", group: g, arabic: g.arabic };
  }
  const i = idx.identities.get(id);
  if (i) return { label: i.display, kind: i.kind, ident: i, arabic: i.arabic };
  return { label: id, kind: "unknown" };
}

export function sourceTitle(idx, sid) {
  const s = idx.sources.get(sid);
  return s ? (s.display_title || s.title) : sid;
}

export function fileUrl(path, line) {
  const base = state.manifest?.repository?.blob_base;
  if (!base || !path) return null;
  const encoded = path.split("/").map(encodeURIComponent).join("/");
  return `${base}${encoded}${line ? `#L${line}` : ""}`;
}

export function navigate(view, params = {}) {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")).toString();
  const target = `#/${view}${q ? `?${q}` : ""}`;
  if (location.hash === target) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else location.hash = target;
}
