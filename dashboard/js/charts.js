// Chart.js helpers: theme-aware defaults, click-through and PNG export.
import { h, palette, cssVar, download } from "./util.js";

const registry = new Set();

export function destroyCharts() {
  for (const c of registry) { try { c.destroy(); } catch { /* ignore */ } }
  registry.clear();
}

function themeDefaults() {
  const Chart = window.Chart;
  if (!Chart) return;
  Chart.defaults.color = cssVar("--ink-2");
  Chart.defaults.borderColor = cssVar("--line");
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.font.size = 12;
  Chart.defaults.plugins.tooltip.backgroundColor = cssVar("--ink");
  Chart.defaults.plugins.tooltip.titleColor = cssVar("--bg");
  Chart.defaults.plugins.tooltip.bodyColor = cssVar("--bg");
  Chart.defaults.plugins.legend.labels.boxWidth = 12;
  Chart.defaults.animation = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 250 };
  Chart.defaults.maintainAspectRatio = false;
}

/**
 * chartPanel({title, def, type, labels, datasets, onClick, horizontal, height, options})
 * Returns a panel element; the chart is created after insertion.
 */
export function chartPanel({ title, description = null, type = "bar", labels, datasets, onClick = null,
                             horizontal = false, height = null, options = {}, stacked = false, filename = "chart",
                             empty = "No data yet." }) {
  const canvas = h("canvas", { role: "img", "aria-label": title });
  const rows = labels.length;
  const autoHeight = horizontal ? Math.max(220, Math.min(rows * 22 + 60, 2400)) : null;
  const box = h("div", { class: "chart-box", style: { height: `${height || autoHeight || 300}px` } }, canvas);
  const scroll = horizontal && autoHeight > 520 ? h("div", { class: "chart-scroll" }, box) : box;
  const btn = h("button", { type: "button", class: "btn small", title: "Download as PNG" }, "PNG");
  const panel = h("section", { class: "panel" },
    h("div", { class: "chart-head" }, h("h3", {}, title), btn),
    description ? h("p", { class: "small muted" }, description) : null,
    labels.length ? scroll : h("div", { class: "empty" }, empty));
  if (!labels.length) { btn.remove(); return panel; }
  requestAnimationFrame(() => {
    if (!window.Chart || !canvas.isConnected) return;
    themeDefaults();
    const colors = palette();
    const ds = datasets.map((d, i) => ({
      borderWidth: type === "line" ? 2 : 0,
      backgroundColor: d.backgroundColor || (type === "doughnut" || type === "pie" ? labels.map((_, k) => colors[k % colors.length]) : colors[i % colors.length]),
      borderColor: d.borderColor || colors[i % colors.length],
      ...d,
    }));
    const scales = type === "doughnut" || type === "pie" ? {} : {
      x: { stacked, ticks: { precision: 0, autoSkip: !horizontal }, grid: { display: horizontal } },
      y: { stacked, ticks: { precision: 0, autoSkip: false }, grid: { display: !horizontal }, beginAtZero: true },
    };
    const chart = new window.Chart(canvas, {
      type,
      data: { labels, datasets: ds },
      options: {
        indexAxis: horizontal ? "y" : "x",
        responsive: true,
        scales,
        plugins: { legend: { display: ds.length > 1 || type === "doughnut" || type === "pie", position: "bottom" } },
        onClick: onClick ? (evt, els) => { if (els.length) onClick(els[0].index, els[0].datasetIndex); } : undefined,
        onHover: onClick ? (evt, els) => { evt.native.target.style.cursor = els.length ? "pointer" : "default"; } : undefined,
        ...options,
      },
    });
    registry.add(chart);
    btn.addEventListener("click", () => {
      const url = chart.toBase64Image("image/png", 1);
      fetch(url).then((r) => r.blob()).then((b) => download(`${filename}.png`, b));
    });
  });
  return panel;
}
