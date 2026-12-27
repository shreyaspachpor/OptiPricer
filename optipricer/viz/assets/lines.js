"use strict";
{
  const D = JSON.parse(document.getElementById("data").textContent);
  const decode = (text) => {
    const bytes = Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
    return new Float32Array(bytes.buffer);
  };
  const offsets = D.xOffsets && decode(D.xOffsets);
  const xAt = offsets ? (i) => D.x0 + offsets[i] : (i) => D.x0 + i * D.dx;
  const series = D.series.map((s, i) => ({ name: s.name, color: "s" + (i + 1), column: new Column(decode(s.y)) }));
  const shown = new Set(series);
  const domain = [xAt(0), xAt(D.n - 1)];
  const xDigits = clamp(Math.ceil(1 - Math.log10(D.dx)), 0, 10);

  const plot = window.plot = new Plot({
    label: D.title, height: 420, xLabel: D.xLabel, xDomain: domain, xLimits: domain, minSpan: 4 * D.dx,
    data: () => ({ n: D.n, xAt, series: series.filter((s) => shown.has(s)) }),
    xFormat: (x) => (D.xLabel ? D.xLabel + " " : "") + num(x, xDigits),
    yFormat: (v) => num(v),
  });
  const toggles = series.length < 2 ? "" : el("div", { className: "row", style: { gap: "6px" } }, ...series.map((s) =>
    el("button", {
      type: "button", "aria-pressed": "true", title: "Show or hide this series",
      onclick(e) {
        if (shown.has(s) && shown.size > 1) shown.delete(s); else shown.add(s);
        e.currentTarget.setAttribute("aria-pressed", String(shown.has(s)));
        plot.redraw();
      },
    }, el("span", { className: "key", style: { borderColor: `var(--${s.color})` } }), s.name)));

  const rows = [], step = Math.max(1, Math.floor((D.n - 1) / 20));
  for (let i = 0; i < D.n; i += step) rows.push([num(xAt(i), xDigits), ...series.map((s) => num(s.column.y[i]))]);
  document.getElementById("app").append(
    el("h1", {}, D.title),
    el("section", { className: "card" },
      el("div", { className: "row head" }, el("h2", {}, D.yLabel || "Value"), toggles, plot.buttons()),
      plot.host, el("div", { className: "sub" }, HINT)),
    el("details", { className: "card" },
      el("summary", {}, step > 1 ? `Data table (every ${num(step, 0)}th of ${num(D.n, 0)} points)` : "Data table"),
      table([D.xLabel || "x", ...series.map((s) => s.name)], rows)));
}
