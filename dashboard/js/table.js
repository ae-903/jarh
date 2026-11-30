// Reusable sortable, paginated table with expandable rows and CSV export.
import { h, clear, downloadCSV, emptyState, fmt } from "./util.js";

export class DataTable {
  constructor({ columns, rows = [], pageSize = 25, rowKey = (r) => r.id, expand = null, initialSort = null,
                exportName = "table", emptyText = "No records match the current filters.", caption = null }) {
    this.columns = columns;
    this.pageSize = pageSize;
    this.rowKey = rowKey;
    this.expand = expand;
    this.exportName = exportName;
    this.emptyText = emptyText;
    this.sort = initialSort;
    this.page = 0;
    this.expanded = new Set();
    this.el = h("div", { class: "datatable" });
    this.countEl = h("span", { class: "muted small" });
    this.head = h("div", { class: "toolbar" }, this.countEl, h("span", { class: "grow" }),
      h("button", { type: "button", class: "btn small", onclick: () => this.exportCSV() }, "Export CSV"));
    this.table = h("table", {}, caption ? h("caption", { class: "sr-only" }, caption) : null);
    this.thead = h("thead");
    this.tbody = h("tbody");
    this.table.append(this.thead, this.tbody);
    this.pager = h("div", { class: "pager" });
    this.el.append(this.head, h("div", { class: "table-wrap" }, this.table), this.pager);
    this.renderHead();
    this.setRows(rows);
  }

  setRows(rows) {
    this.rows = rows;
    this.page = 0;
    this.applySort();
    this.render();
  }

  applySort() {
    if (!this.sort) { this.sorted = this.rows.slice(); return; }
    const col = this.columns.find((c) => c.key === this.sort.key);
    if (!col) { this.sorted = this.rows.slice(); return; }
    const val = col.sort || ((r) => r[col.key]);
    const dir = this.sort.dir === "desc" ? -1 : 1;
    this.sorted = this.rows.slice().sort((a, b) => {
      const x = val(a), y = val(b);
      if (x === y) return 0;
      if (x === null || x === undefined) return 1;
      if (y === null || y === undefined) return -1;
      if (typeof x === "number" && typeof y === "number") return (x - y) * dir;
      return String(x).localeCompare(String(y), undefined, { numeric: true }) * dir;
    });
  }

  renderHead() {
    clear(this.thead);
    const tr = h("tr");
    if (this.expand) tr.appendChild(h("th", { "aria-label": "Expand" }, ""));
    for (const c of this.columns) {
      const sortable = c.sortable !== false;
      const th = h("th", { class: `${c.num ? "num " : ""}${sortable ? "sortable" : ""}`, scope: "col", title: c.title || null,
        tabindex: sortable ? "0" : null }, c.label);
      if (this.sort && this.sort.key === c.key) th.setAttribute("aria-sort", this.sort.dir === "desc" ? "descending" : "ascending");
      if (sortable) {
        const go = () => {
          const dir = this.sort && this.sort.key === c.key && this.sort.dir === "desc" ? "asc"
            : this.sort && this.sort.key === c.key ? "desc" : (c.num ? "desc" : "asc");
          this.sort = { key: c.key, dir };
          this.applySort();
          this.page = 0;
          this.renderHead();
          this.render();
        };
        th.addEventListener("click", go);
        th.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
      }
      tr.appendChild(th);
    }
    this.thead.appendChild(tr);
  }

  render() {
    clear(this.tbody);
    const total = this.sorted.length;
    const pages = Math.max(1, Math.ceil(total / this.pageSize));
    this.page = Math.min(this.page, pages - 1);
    this.countEl.textContent = `${fmt(total)} ${total === 1 ? "row" : "rows"}`;
    if (!total) {
      this.tbody.appendChild(h("tr", {}, h("td", { colspan: this.columns.length + (this.expand ? 1 : 0) }, emptyState(this.emptyText))));
    }
    const start = this.page * this.pageSize;
    for (const row of this.sorted.slice(start, start + this.pageSize)) {
      const key = this.rowKey(row);
      const tr = h("tr");
      if (this.expand) {
        const open = this.expanded.has(key);
        const btn = h("button", { type: "button", class: "btn small ghost", "aria-expanded": String(open),
          "aria-label": open ? "Collapse row" : "Expand row" }, open ? "▾" : "▸");
        btn.addEventListener("click", () => { open ? this.expanded.delete(key) : this.expanded.add(key); this.render(); });
        tr.appendChild(h("td", {}, btn));
        if (open) tr.classList.add("expanded");
      }
      for (const c of this.columns) {
        const v = c.render ? c.render(row) : row[c.key];
        tr.appendChild(h("td", { class: c.num ? "num" : null }, v instanceof Node ? v : (v === null || v === undefined ? "—" : String(v))));
      }
      this.tbody.appendChild(tr);
      if (this.expand && this.expanded.has(key)) {
        this.tbody.appendChild(h("tr", { class: "detail-row" }, h("td", { colspan: this.columns.length + 1 }, this.expand(row))));
      }
    }
    clear(this.pager);
    if (total > this.pageSize || this.pageSize !== 25) {
      const sizeSel = h("select", { "aria-label": "Rows per page" }, [25, 50, 100, 250].map((n) => h("option", { value: n, selected: n === this.pageSize }, `${n} per page`)));
      sizeSel.addEventListener("change", () => { this.pageSize = Number(sizeSel.value); this.page = 0; this.render(); });
      this.pager.append(
        h("span", {}, `Page ${this.page + 1} of ${pages}`),
        h("span", { class: "toolbar", style: { margin: "0" } },
          h("button", { type: "button", class: "btn small", disabled: this.page === 0, onclick: () => { this.page = 0; this.render(); } }, "« First"),
          h("button", { type: "button", class: "btn small", disabled: this.page === 0, onclick: () => { this.page -= 1; this.render(); } }, "‹ Prev"),
          h("button", { type: "button", class: "btn small", disabled: this.page >= pages - 1, onclick: () => { this.page += 1; this.render(); } }, "Next ›"),
          h("button", { type: "button", class: "btn small", disabled: this.page >= pages - 1, onclick: () => { this.page = pages - 1; this.render(); } }, "Last »"),
          sizeSel));
    }
  }

  expandRow(key) {
    this.expanded.add(key);
    const idx = this.sorted.findIndex((r) => this.rowKey(r) === key);
    if (idx >= 0) this.page = Math.floor(idx / this.pageSize);
    this.render();
  }

  exportCSV() {
    const cols = this.columns.filter((c) => c.csv !== false).map((c) => ({ ...c, csv: c.csv || ((r) => r[c.key]) }));
    downloadCSV(`${this.exportName}.csv`, this.sorted, cols);
  }
}
