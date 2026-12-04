// URL state.  Everything that can be shared lives in the hash: #/<view>?<params>.
//
//   filters (every view)   q  g  lv  src  ann  st  rs
//   open narrator profile  n
//   view parameters        open (Ṭabaqāt)  sort dir all (Narrators)  rec nar cmp order (Routes)  queue (Review)

export const VIEWS = ["tabaqat", "narrators", "routes", "review"];
export const DEFAULT_VIEW = "tabaqat";
export const FILTER_KEYS = ["q", "g", "lv", "src", "ann", "st", "rs"];
const VIEW_KEYS = {
  tabaqat: ["open"],
  narrators: ["sort", "dir", "all"],
  routes: ["rec", "nar", "cmp", "order"],
  review: ["queue"],
};
const ORDER = [...FILTER_KEYS, "open", "sort", "dir", "all", "rec", "nar", "cmp", "order", "queue", "n"];

export function parse(hash = location.hash) {
  const raw = String(hash || "").replace(/^#\/?/, "");
  const cut = raw.indexOf("?");
  const name = cut < 0 ? raw : raw.slice(0, cut);
  const params = {};
  for (const [k, v] of new URLSearchParams(cut < 0 ? "" : raw.slice(cut + 1))) if (v !== "") params[k] = v;
  return { view: VIEWS.includes(name) ? name : DEFAULT_VIEW, params, unknown: name !== "" && !VIEWS.includes(name) ? name : null };
}

const enc = (v) => encodeURIComponent(String(v)).replace(/%2C/gi, ",").replace(/%20/g, "+");

export function build(view, params = {}) {
  const keys = Object.keys(params).filter((k) => params[k] !== undefined && params[k] !== null && params[k] !== "");
  keys.sort((a, b) => {
    const x = ORDER.indexOf(a), y = ORDER.indexOf(b);
    return (x < 0 ? 99 : x) - (y < 0 ? 99 : y) || a.localeCompare(b);
  });
  const query = keys.map((k) => `${enc(k)}=${enc(params[k])}`).join("&");
  return `#/${view}${query ? `?${query}` : ""}`;
}

// Only the filters travel from one view to another; a view's own parameters and the open profile do not.
export function carry(params) {
  const out = {};
  for (const k of FILTER_KEYS) if (params[k] !== undefined) out[k] = params[k];
  return out;
}

export function viewParams(view, params) {
  const out = carry(params);
  for (const k of VIEW_KEYS[view] || []) if (params[k] !== undefined) out[k] = params[k];
  if (params.n !== undefined) out.n = params.n;
  return out;
}

const emit = (name) => window.dispatchEvent(new Event(name));

// go(): navigate.  `replace` rewrites the current history entry (typing in the search box);
// `silent` rewrites it without re-rendering (the view has already updated itself).
export function go(view, params = {}, { replace = false, silent = false } = {}) {
  const target = build(view, params);
  if (silent || replace) {
    if (location.hash !== target) history.replaceState(history.state, "", target);
    emit(silent ? "tabaqat:url" : "tabaqat:state");
  } else if (location.hash === target) {
    emit("tabaqat:state");
  } else {
    location.hash = target;
  }
}

export function update(patch, opts) {
  const { view, params } = parse();
  const next = { ...params };
  for (const [k, v] of Object.entries(patch)) {
    if (v === undefined || v === null || v === "") delete next[k]; else next[k] = String(v);
  }
  go(view, next, opts);
}

export function hrefFor(view, params = {}) {
  return build(view, params);
}

// Link to a view that keeps the current filters.
export function linkTo(view, extra = {}) {
  return build(view, { ...carry(parse().params), ...extra });
}

export function openNarrator(id) {
  update({ n: id });
}
