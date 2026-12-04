// Review view: everything that still needs a researcher's eye, in queues.  Incomplete research is
// shown here and never blocks publication; only integrity errors (the first queue) do.
import { h, fmt } from "../../../js/util.js";
import { db, reviewItemMatches, nameOf, fileUrl } from "../data.js";
import { update, linkTo } from "../state.js";
import { put, mixed, fileLink, extLink, plural, narratorButton, exportButtons, emptyBox } from "../ui.js";

const GUIDE = "dashboard/docs/TABAQAT.md";

const QUEUE_NOTES = {
  blocking: "Integrity errors in the narrator register, the classification file or the list of collections: an ID used twice, a reference to an ID that does not exist, two accepted mappings that contradict each other. The build stops on them and nothing is published until they are fixed.",
  unresolved: "Names in the chains that no entry of the register covers. They stay mentions and are not counted as people. Nothing is matched on similarity alone.",
  duplicates: "Pairs of register entries whose names are close, and pairs that a researcher has noted as possibly one person. Nothing is merged automatically.",
  identity: "Identifications that rest on an editorial judgement, and identities still proposed. Each states its reasoning.",
  conflicts: "Mappings or classifications that disagree with each other. Both sides are kept until one is confirmed.",
  classification: "Narrators without an assigned ṭabaqa, with the reason: a proposed entry to confirm, a disputed reading, an undecided choice between namesakes, an entry without a generation, or no entry found.",
  generations: "Neighbouring narrators of a route whose assigned generations run against the direction of transmission, or lie five or more generations apart. A prompt to re-read the chain and the two entries — not a ruling on the route.",
  routes: "Routes without exact levels throughout: not ending at ʿĀʾisha, interrupted by omitted transmitters or by a break marked in a supplementary list, reproduced from another record, or naming one narrator twice.",
  annotations: "Rows of the supplementary lists that could not be tied to one edge of one route, and rows whose narration ID is unknown.",
  files: "Files that were not read as data, and folders that the list of collections does not know.",
  profiles: "Narrator profiles that are empty, are named irregularly or have no occurrence in the chains.",
  notes: "Editorial notes kept in the register, and discrepancies between names that were found while the register was built.",
};
const SEVERITY = { error: ["danger", "error"], warning: ["warn", "warning"], info: ["", "note"] };

const ITEM_COLUMNS = [
  { key: "queue", label: "Queue" }, { key: "severity", label: "Severity" }, { key: "title", label: "Item" },
  { key: "detail", label: "Detail" }, { key: "action", label: "What to do" },
  { key: "ids", label: "Narrator IDs" }, { key: "narrators", label: "Narrators", csv: (it) => it.ids.map(nameOf) },
  { key: "records", label: "Records" }, { key: "routes", label: "Routes" }, { key: "path", label: "File" }, { key: "line", label: "Line" },
];

function itemCard(it) {
  const [kind, word] = SEVERITY[it.severity] || ["", it.severity];
  return h("article", { class: `review-item sev-${it.severity}`, "data-queue": it.queue },
    h("div", { class: "review-item-head" }, h("span", { class: `chip ${kind}`.trim() }, word), h("strong", {}, mixed(it.title))),
    it.detail ? h("p", {}, mixed(it.detail)) : null,
    it.action ? h("p", { class: "small action" }, h("strong", {}, "What to do: "), mixed(it.action)) : null,
    h("div", { class: "review-links small" },
      it.ids.length ? h("span", {}, "Narrators: ", it.ids.map((id, i) => [i ? ", " : "", narratorButton(id, `${nameOf(id)} (${id})`)])) : null,
      it.records.length ? h("span", {}, "Records: ", it.records.slice(0, 12).map((id, i) => [i ? ", " : "", h("a", { href: linkTo("routes", { rec: id }) }, id)]),
        it.records.length > 12 ? ` and ${it.records.length - 12} more` : "") : null,
      it.path ? h("span", {}, "File: ", fileLink(it.path, it.line)) : null));
}

function inventory() {
  const r = db.review;
  const statusWords = (files) => Object.entries(files).map(([k, v]) => `${fmt(v)} ${k.replace(/-/g, " ")}`).join(" · ") || "—";
  return h("section", { class: "panel" },
    h("h3", {}, "What was read"),
    h("p", { class: "small muted" }, "Every folder of the repository is inventoried on each build. A folder that is not in this list is reported in the queue above instead of being ignored."),
    h("div", { class: "table-wrap" }, h("table", {},
      h("caption", { class: "sr-only" }, "Collections of the repository and how they are read"),
      h("thead", {}, h("tr", {}, ["Collection", "Folder", "Read as", "Files", "Note"].map((x) => h("th", { scope: "col" }, x)))),
      h("tbody", {}, r.collections.map((c) => h("tr", {},
        h("td", {}, c.label), h("td", {}, h("code", {}, `${c.path}/`)),
        h("td", {}, c.adapter.replace(/-/g, " "), c.annotation_type ? ` (${c.annotation_type})` : "", c.configured ? "" : " — not configured"),
        h("td", {}, statusWords(c.files)), h("td", { class: "small" }, c.note || "")))))),
    r.tables.length ? [h("h4", {}, "Supplementary lists"),
      h("div", { class: "table-wrap" }, h("table", {},
        h("caption", { class: "sr-only" }, "Supplementary lists and the rows read from them"),
        h("thead", {}, h("tr", {}, ["File", "Type", "Rows the file declares", "Rows read"].map((x, i) => h("th", { scope: "col", class: i > 1 ? "num" : null }, x)))),
        h("tbody", {}, r.tables.map((x) => h("tr", {}, h("td", {}, fileLink(x.path)), h("td", {}, x.type),
          h("td", { class: "num" }, x.declared === null || x.declared === undefined ? "—" : fmt(x.declared)), h("td", { class: "num" }, fmt(x.rows)))))))] : null,
    h("details", {}, h("summary", {}, `All ${fmt(r.files.length)} files of the inventory`),
      h("div", { class: "table-wrap" }, h("table", {},
        h("caption", { class: "sr-only" }, "Inventory of files"),
        h("thead", {}, h("tr", {}, ["File", "Collection", "Status", "Detail"].map((x) => h("th", { scope: "col" }, x)))),
        h("tbody", {}, r.files.map((x) => h("tr", {}, h("td", {}, h("code", { class: "small" }, x.path)), h("td", {}, x.collection || "—"), h("td", {}, x.status), h("td", { class: "small" }, x.detail || ""))))))));
}

export function render(root, { params, f }) {
  const r = db.review;
  const filtered = f.active.length > 0;
  const matching = filtered ? r.items.filter((it) => reviewItemMatches(it, f, params)) : r.items;
  const counts = new Map();
  for (const it of matching) counts.set(it.queue, (counts.get(it.queue) || 0) + 1);
  const firstWithItems = r.queues.find((q) => (counts.get(q.id) || 0) > 0);
  const queue = r.queues.some((q) => q.id === params.queue) ? params.queue : (firstWithItems ? firstWithItems.id : r.queues[0].id);
  const items = matching.filter((it) => it.queue === queue);
  const meta = r.queues.find((q) => q.id === queue);
  const describe = () => ({ view: "review", queue, filters: Object.fromEntries(f.active.map((k) => [k, f[k]])) });

  put(root,
    h("div", { class: "view-head" }, h("div", {},
      h("h2", {}, "Review queues"),
      h("p", {}, "What a researcher still has to look at. Unfinished research is listed here and is never hidden and never blocks publication; only integrity errors do."),
      h("p", { class: "small", id: "guide-link" }, "How to settle each kind of item (add a name, confirm a classification, place a list entry) is described in the ",
        fileUrl(GUIDE) ? extLink(fileUrl(GUIDE), "contributor guide") : h("code", {}, GUIDE), "."))),
    r.blocking.length
      ? h("div", { class: "error-box", role: "alert", id: "blocking-banner" }, h("strong", {}, `${plural(r.blocking.length, "blocking error")}. `),
        "This dataset would not be published: the build stops until the errors in the first queue are fixed.")
      : h("div", { class: "note", id: "blocking-banner" }, h("strong", {}, "No blocking errors. "),
        "The narrator register, the classification file and the list of collections passed every integrity check of this build."),
    h("div", { class: "review-layout" },
      h("nav", { class: "queue-nav", "aria-label": "Review queues" }, h("ul", { class: "queue-list" }, r.queues.map((q) => {
        const n = counts.get(q.id) || 0;
        return h("li", {}, h("button", { type: "button", class: `queue-btn${q.id === "blocking" && q.count ? " danger" : ""}`, "aria-current": q.id === queue ? "true" : null, "data-queue": q.id,
          "data-focus-key": `queue:${q.id}`, onclick: () => update({ queue: q.id }) },
          h("span", {}, q.label), h("span", { class: "queue-n" }, filtered ? `${fmt(n)} of ${fmt(q.count)}` : fmt(q.count))));
      }))),
      h("div", { class: "queue-body" },
        h("div", { class: "toolbar" },
          h("h3", { class: "grow" }, meta.label),
          h("span", { class: "muted small", id: "review-count", "data-count": String(items.length), role: "status" },
            filtered ? `${fmt(items.length)} of ${fmt(meta.count)} items match the filters` : plural(items.length, "item")),
          exportButtons(`review-${queue}`, () => items, ITEM_COLUMNS, describe)),
        h("p", { class: "small muted" }, QUEUE_NOTES[queue] || ""),
        filtered ? h("p", { class: "small" }, "With filters active, an item is listed when it concerns a narrator, a record or a route that matches them.") : null,
        items.length ? h("div", { class: "review-items" }, items.map(itemCard))
          : emptyBox(meta.count && filtered ? "No item of this queue matches the current filters." : "Nothing in this queue.",
            meta.count && filtered ? h("button", { type: "button", class: "btn", onclick: () => document.getElementById("f-clear").click() }, "Clear filters") : null),
        queue === "files" ? inventory() : null)));
}
