// Narrators view: the register of the people of the study — searchable, sortable, exportable.
import { h, fmt } from "../../../js/util.js";
import { db, sortName, STATE_SHORT, STATE_ORDER, stateLabel, listWords } from "../data.js";
import { update } from "../state.js";
import { put, narratorButton, tabaqaText, researchChip, relationNames, exportButtons, NARRATOR_COLUMNS, emptyBox } from "../ui.js";


const COLUMNS = [
  { key: "name", label: "Narrator", sort: (n) => sortName(n.name) },
  { key: "id", label: "ID", sort: (n) => n.id },
  { key: "tabaqa", label: "Ṭabaqa", title: "Generation in the scheme (a property of the person)",
    sort: (n) => (n.tabaqa !== null ? n.tabaqa : 100 + STATE_ORDER().indexOf(n.state)) },
  { key: "level", label: "Transmission level", title: "Steps from ʿĀʾisha, route by route (exact levels in independent routes)",
    sort: (n) => (n.levels.length ? n.levels[0] * 100 + n.levels[n.levels.length - 1] : null) },
  { key: "teachers", label: "Teachers in this study", sort: (n) => n.teachers.length, desc: true },
  { key: "students", label: "Named students", sort: (n) => n.students.length, desc: true },
  { key: "records", label: "Records", num: true, desc: true, sort: (n) => n.n_records },
  { key: "research", label: "Research", sort: (n) => ["researched", "profile-empty", "no-profile"].indexOf(n.research) },
];

function cells(n, i) {
  const note = !n.occurs ? "no occurrence in the routes" : n.identity.status !== "accepted" ? `identity ${n.identity.status}` : null;
  return [
    h("td", { class: "num muted" }, String(i + 1)),
    h("td", {}, narratorButton(n.id, n.name, { focusKey: `row:${n.id}` }),
      n.arabic ? h("div", { class: "ar small", lang: "ar", dir: "rtl" }, n.arabic) : null,
      note ? h("div", {}, h("span", { class: "chip warn" }, note)) : null),
    h("td", {}, h("code", { class: "small" }, n.id)),
    h("td", {}, n.tabaqa !== null ? [h("strong", {}, String(n.tabaqa)), n.sub_rank ? h("span", { class: "small muted" }, ` ${n.sub_rank}`) : null]
      : h("span", { class: "muted" }, tabaqaText(n))),
    h("td", {}, n.levels.length ? `Level ${listWords(n.levels)}` : h("span", { class: "muted" }, "no exact level")),
    h("td", {}, n.teachers.length ? relationNames(n.teachers) : h("span", { class: "muted" }, "—")),
    h("td", {}, n.students.length ? relationNames(n.students) : h("span", { class: "muted" }, "—")),
    h("td", { class: "num" }, fmt(n.n_records)),
    h("td", {}, researchChip(n)),
  ];
}

export function render(root, { params, f, sl }) {
  const m = db.tab.metrics;
  const includeExtras = params.all === "1";
  const rows = includeExtras ? [...sl.narrators, ...sl.extras] : sl.narrators.slice();
  const col = COLUMNS.find((c) => c.key === params.sort) || COLUMNS[0];
  const dir = params.dir === "desc" ? -1 : 1;
  rows.sort((a, b) => {
    const x = col.sort(a), y = col.sort(b);
    if (x === y) return sortName(a.name).localeCompare(sortName(b.name)) || a.id.localeCompare(b.id);
    if (x === null || x === undefined) return 1;
    if (y === null || y === undefined) return -1;
    return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })) * dir;
  });

  const sortBy = (c) => {
    const same = col.key === c.key && (params.sort !== undefined || c.key === "name");
    const next = same ? (dir === 1 ? "desc" : "asc") : (c.desc ? "desc" : "asc");
    update({ sort: c.key === "name" && next === "asc" ? null : c.key, dir: next === "desc" ? "desc" : null });
  };
  const head = h("tr", {}, h("th", { scope: "col", class: "num" }, "#"), COLUMNS.map((c) => {
    const th = h("th", { scope: "col", class: `sortable${c.num ? " num" : ""}`, tabindex: "0", title: c.title || null, "data-sort": c.key,
      "data-focus-key": `sort:${c.key}`, "aria-sort": col.key === c.key ? (dir === 1 ? "ascending" : "descending") : null }, c.label);
    th.addEventListener("click", () => sortBy(c));
    th.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sortBy(c); } });
    return th;
  }));

  const filtered = f.active.length > 0;
  const extrasNote = db.extras.length
    ? h("label", { class: "check" }, h("input", { type: "checkbox", checked: includeExtras, "data-focus-key": "extras",
      onchange: (e) => update({ all: e.target.checked ? "1" : null }) }),
    ` Also list the ${fmt(db.extras.length)} register entries that are not counted (no occurrence in the routes, or identity not accepted)`) : null;
  const describe = () => ({ view: "narrators", filters: Object.fromEntries(f.active.map((k) => [k, f[k]])), includes_uncounted_register_entries: includeExtras });

  put(root,
    h("div", { class: "view-head" }, h("div", {},
      h("h2", {}, "Register of narrators"),
      h("p", {}, "One row per person. Spellings, short forms and aliases of a name are gathered under one permanent ID and never add a row. ",
        "A name opens the profile with the evidence for the ṭabaqa, the identity, the routes and the recorded criticism."))),
    h("div", { class: "toolbar" },
      h("span", { class: "grow", id: "narrators-count", "data-count": String(rows.length), role: "status" },
        h("strong", {}, fmt(rows.length)), ` ${rows.length === 1 ? "row" : "rows"}`,
        filtered ? ` · ${fmt(sl.narrators.length)} of ${fmt(m.narrators)} identified narrators match the filters` : ` · ${fmt(m.narrators)} identified narrators`,
        includeExtras ? ` · ${fmt(sl.extras.length)} uncounted register ${sl.extras.length === 1 ? "entry" : "entries"} included` : ""),
      extrasNote,
      exportButtons("narrators", () => rows, NARRATOR_COLUMNS, describe)),
    rows.length ? h("div", { class: "table-wrap register" }, h("table", { id: "narrators-table" },
      h("caption", { class: "sr-only" }, "Register of narrators; column headers sort the table"),
      h("thead", {}, head),
      h("tbody", {}, rows.map((n, i) => h("tr", { "data-id": n.id, class: n.occurs && n.identity.status === "accepted" ? null : "uncounted" }, cells(n, i))))))
      : emptyBox("No narrator matches the current filters.",
        h("button", { type: "button", class: "btn", onclick: () => document.getElementById("f-clear").click() }, "Clear filters")),
    h("p", { class: "small muted" }, "Ṭabaqa: ", STATE_ORDER().filter((k) => k !== "assigned").map((k, i) => [i ? "; " : "", h("em", {}, STATE_SHORT[k] || k), ` = ${stateLabel(k)}`]), ". ",
      "“Teachers in this study” and “Named students” are the neighbouring names in the recorded routes of this repository, not a narrator's full list of teachers and students."));
}
