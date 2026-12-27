"use strict";
// Small canvas line-chart engine shared by every page.

// All text goes through textContent, so names in the data are never parsed as HTML.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "style") Object.assign(node.style, v);
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k in node) node[k] = v;
    else node.setAttribute(k, v);
  }
  node.append(...children);
  return node;
}

// Icons come from the bundled Lucide set, never from the data
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2,
    "stroke-linecap": "round", "stroke-linejoin": "round", class: "icon", "aria-hidden": "true" })) svg.setAttribute(k, v);
  svg.innerHTML = ICONS[name];
  return svg;
}
const chip = (name, tone) => {
  const node = el("span", { className: "chip" }, icon(name));
  if (tone) node.style.setProperty("--tone", `var(--${tone})`);
  return node;
};
const button = (props, ...children) => el("button", { type: "button", className: "btn btn-sm", ...props }, ...children);
const badge = (text, name) => el("span", { className: "badge" }, ...(name ? [icon(name)] : []), text);

// Card with a header strip. extras go on the right of the header; foot is optional.
function panel(name, title, extras, body, foot) {
  return el("section", { className: "card" },
    el("div", { className: "panel-head" }, el("div", { className: "title" }, chip(name), typeof title === "string" ? el("h2", {}, title) : title), ...extras),
    ...body, ...(foot ? [el("div", { className: "panel-foot" }, foot)] : []));
}
function dataTable(title, content) {
  return el("details", { className: "card" }, el("summary", {}, chip("table-2"), title), content);
}

// Follow the system's light or dark setting until the reader picks one
const root = document.documentElement, darkQuery = matchMedia("(prefers-color-scheme: dark)");
let picked = false;
const themeButton = button({ title: "Switch between light and dark", "aria-label": "Switch between light and dark",
  onclick() { picked = true; setTheme(root.dataset.theme === "dark" ? "light" : "dark"); } });
function setTheme(name) {
  root.dataset.theme = name;
  themeButton.replaceChildren(icon(name === "dark" ? "sun" : "moon"));
  dispatchEvent(new Event("themechange"));
}
setTheme(darkQuery.matches ? "dark" : "light");
darkQuery.addEventListener("change", () => { if (!picked) setTheme(darkQuery.matches ? "dark" : "light"); });

function header(name, title, badges) {
  return el("header", { className: "card hero" }, el("div", { className: "row" },
    el("div", { className: "title" }, chip(name), el("h1", {}, title)),
    el("div", { className: "row tight" }, ...badges, themeButton)));
}

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue("--" + name).trim();
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);

const formats = new Map();
function num(v, digits) {
  if (v === null || !Number.isFinite(v)) return "–";
  if (Math.abs(v) < 1e-9) v = 0; // rounding noise, and no "−0"
  if (digits === undefined) {
    const a = Math.abs(v);
    digits = a >= 1000 || a === 0 ? 0 : a >= 1 ? 2 : clamp(1 - Math.floor(Math.log10(a)), 2, 8);
  }
  if (!formats.has(digits)) formats.set(digits, new Intl.NumberFormat("en-US", { maximumFractionDigits: digits }));
  const text = formats.get(digits).format(v);
  return text.replace("-", "−");
}
const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 });

function ticks(lo, hi, target) {
  const raw = (hi - lo) / Math.max(target, 1), mag = 10 ** Math.floor(Math.log10(raw));
  const step = mag * [1, 2, 2.5, 5, 10].find((m) => m * mag >= raw * 0.999);
  const values = [];
  for (let i = Math.ceil(lo / step - 1e-9); i * step <= hi + step * 1e-9; i++) values.push(i * step + 0); // + 0 turns -0 into 0
  const digits = clamp(Math.ceil(-Math.log10(step) + (mag * 2.5 === step ? 1 : 0) - 1e-9), 0, 10);
  return { values, digits };
}

function tickText(t, short) {
  const big = short && t.values.some((v) => Math.abs(v) >= 10000);
  return t.values.map((v) => (big ? compact.format(v).replace("-", "−") : num(v, t.digits)));
}

// Canvas that matches its host's size and the screen's pixel density
function layer(host) {
  const canvas = el("canvas", { "aria-hidden": "true" });
  host.append(canvas);
  return {
    canvas,
    begin() {
      const w = host.clientWidth, h = host.clientHeight, d = window.devicePixelRatio || 1;
      if (canvas.width !== Math.round(w * d) || canvas.height !== Math.round(h * d)) {
        canvas.width = Math.round(w * d);
        canvas.height = Math.round(h * d);
      }
      const g = canvas.getContext("2d");
      g.setTransform(d, 0, 0, d, 0, 0);
      g.clearRect(0, 0, w, h);
      g.font = '11px system-ui, -apple-system, "Segoe UI", sans-serif';
      return g;
    },
  };
}

// At most one draw per frame, however many events arrive
function frame(draw) {
  let queued = false;
  return () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; draw(); });
  };
}

function onRestyle(host, redraw) {
  new ResizeObserver(redraw).observe(host);
  addEventListener("themechange", redraw);
}

function tooltip(host) {
  const node = el("div", { className: "tip", hidden: true });
  host.append(node);
  return {
    // rows: [value, label, colour?]
    show(px, py, title, rows) {
      node.replaceChildren(el("div", {}, title), ...rows.map(([value, label, color]) => {
        const row = el("div");
        if (color) row.append(el("span", { className: "key", style: { borderColor: color } }));
        row.append(el("b", {}, value), label);
        return row;
      }));
      node.hidden = false;
      const w = node.offsetWidth, h = node.offsetHeight;
      const left = px + 14 + w > host.clientWidth ? px - 14 - w : px + 14;
      node.style.left = clamp(left, 0, Math.max(0, host.clientWidth - w)) + "px";
      node.style.top = clamp(py - h / 2, 0, Math.max(0, host.clientHeight - h)) + "px";
    },
    hide() { node.hidden = true; },
  };
}

// Column of y values with cached per-block extremes, so that drawing a range
// costs about the same for a thousand points as for ten million.
const BLOCK = 256;
class Column {
  constructor(y) {
    this.y = y;
    this.min = this.max = null;
  }
  blocks() {
    const { y } = this, m = Math.ceil(y.length / BLOCK);
    this.min = new Float32Array(m).fill(Infinity);
    this.max = new Float32Array(m).fill(-Infinity);
    for (let i = 0; i < y.length; i++) {
      const b = i >> 8, v = y[i];
      if (v < this.min[b]) this.min[b] = v;
      if (v > this.max[b]) this.max[b] = v;
    }
  }
  // Extremes over [from, to); writes [lo, hi], or [Infinity, -Infinity] if all NaN
  extent(from, to, out) {
    let lo = Infinity, hi = -Infinity, i = from;
    const { y } = this;
    if (to - from >= 2 * BLOCK && !this.min) this.blocks();
    while (i < to) {
      if (this.min && i % BLOCK === 0 && i + BLOCK <= to) {
        const b = i / BLOCK;
        if (this.min[b] < lo) lo = this.min[b];
        if (this.max[b] > hi) hi = this.max[b];
        i += BLOCK;
      } else {
        const v = y[i++];
        if (v < lo) lo = v;
        if (v > hi) hi = v;
      }
    }
    out[0] = lo;
    out[1] = hi;
  }
}

/*
 * opts:
 *   label, height, xLabel, xDomain [lo, hi], xLimits [lo, hi], xFormat, yFormat
 *   data(x0, x1) -> { n, xAt(i), series: [{ name, color, column, dash, width, quiet }], wash }
 *     wash: index of the series shaded green above zero and red below
 *   zero: always include y = 0
 *   marks() -> { lines: [{ x, text, dash }], dots: [{ x, y, color }], ticks: [x] }
 *   onHover(x or null)
 */
class Plot {
  constructor(opts) {
    this.o = opts;
    this.view = [...opts.xDomain];
    this.pad = { l: 62, r: 14, t: 22, b: opts.xLabel ? 40 : 24 };
    this.host = el("div", {
      className: "plot", tabIndex: 0, role: "group", style: { height: opts.height + "px" },
      "aria-label": opts.label + ". Arrow keys read values, plus and minus zoom, 0 resets.",
    });
    this.base = layer(this.host);
    this.over = layer(this.host);
    this.tip = tooltip(this.host);
    this.live = el("div", { "aria-live": "polite", style: { position: "absolute", width: "1px", height: "1px", overflow: "hidden", clipPath: "inset(50%)" } });
    this.host.append(this.live);
    this.hover = null; // data x under the crosshair
    this.redraw = frame(() => this.draw());
    this.drawHover = frame(() => this.crosshair());
    this.events();
    onRestyle(this.host, this.redraw);
  }

  buttons() {
    return el("div", { className: "join" },
      button({ className: "btn btn-sm join-item", "aria-label": "Zoom in", title: "Zoom in", onclick: () => this.zoom(0.6) }, icon("plus")),
      button({ className: "btn btn-sm join-item", "aria-label": "Zoom out", title: "Zoom out", onclick: () => this.zoom(1 / 0.6) }, icon("minus")),
      button({ className: "btn btn-sm join-item", onclick: () => this.reset() }, icon("rotate-ccw"), "Reset"));
  }

  px(x) { return this.pad.l + (x - this.view[0]) / (this.view[1] - this.view[0]) * this.w; }
  py(y) { return this.pad.t + (this.y1 - y) / (this.y1 - this.y0) * this.h; }
  toX(px) { return this.view[0] + (px - this.pad.l) / this.w * (this.view[1] - this.view[0]); }

  setView(lo, hi) {
    const [min, max] = this.o.xLimits, full = max - min;
    const span = clamp(hi - lo, this.o.minSpan || full * 1e-9, full);
    lo = clamp(lo, min, max - span);
    this.view = [lo, lo + span];
    this.redraw();
  }
  zoom(factor, at = (this.view[0] + this.view[1]) / 2) {
    this.setView(at - (at - this.view[0]) * factor, at + (this.view[1] - at) * factor);
  }
  reset() { this.setView(...this.o.xDomain); }

  index(x) { // nearest sample
    const { n, xAt } = this.d;
    let lo = 0, hi = n - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (xAt(mid) <= x) lo = mid; else hi = mid;
    }
    return x - xAt(lo) <= xAt(hi) - x ? lo : hi;
  }

  events() {
    const h = this.host;
    let drag = null;
    const local = (e) => e.clientX - h.getBoundingClientRect().left;
    const setHover = (x) => {
      this.hover = x;
      this.drawHover();
    };
    h.addEventListener("pointerdown", (e) => {
      if (e.button) return;
      drag = { x: local(e), view: [...this.view] };
      h.setPointerCapture(e.pointerId);
    });
    h.addEventListener("pointermove", (e) => {
      const x = local(e);
      if (drag && Math.abs(x - drag.x) > 3) {
        const dx = (drag.x - x) / this.w * (drag.view[1] - drag.view[0]);
        this.setView(drag.view[0] + dx, drag.view[1] + dx);
      }
      setHover(clamp(this.toX(x), ...this.view));
    });
    const end = () => { drag = null; };
    h.addEventListener("pointerup", end);
    h.addEventListener("pointercancel", end);
    h.addEventListener("pointerleave", () => { if (!drag) setHover(null); });
    h.addEventListener("dblclick", () => this.reset());
    // Plain scrolling keeps scrolling the page until the chart has been clicked
    h.addEventListener("wheel", (e) => {
      if (!(e.ctrlKey || e.metaKey || document.activeElement === h)) return;
      e.preventDefault();
      this.zoom(Math.exp(clamp(e.deltaY, -100, 100) * 0.003), this.toX(local(e)));
    }, { passive: false });
    h.addEventListener("blur", () => setHover(null));
    h.addEventListener("keydown", (e) => {
      const span = this.view[1] - this.view[0];
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        const from = this.hover === null ? this.view[0] + span / 2 : this.hover;
        setHover(clamp(from + (e.key === "ArrowLeft" ? -1 : 1) * span / (e.shiftKey ? 10 : 100), ...this.view));
        this.speak = true;
      } else if (e.key === "+" || e.key === "=") this.zoom(0.8);
      else if (e.key === "-") this.zoom(1.25);
      else if (e.key === "0") this.reset();
      else if (e.key === "Escape") setHover(null);
      else return;
      e.preventDefault();
    });
  }

  draw() {
    const { pad, o, host } = this;
    this.w = host.clientWidth - pad.l - pad.r;
    this.h = host.clientHeight - pad.t - pad.b;
    if (this.w < 20) return;
    const d = this.d = o.data(...this.view);
    const g = this.base.begin();

    // Visible samples, plus one on each side so lines reach the edges
    let i0 = this.index(this.view[0]), i1 = this.index(this.view[1]);
    i0 = Math.max(0, i0 - 1);
    i1 = Math.min(d.n, i1 + 2);

    const e = [0, 0];
    let lo = o.zero ? 0 : Infinity, hi = o.zero ? 0 : -Infinity;
    for (const s of d.series) {
      s.column.extent(i0, i1, e);
      lo = Math.min(lo, e[0]);
      hi = Math.max(hi, e[1]);
    }
    if (!(lo <= hi)) [lo, hi] = [0, 1];
    const room = (hi - lo) * 0.07 || Math.abs(hi) * 0.05 || 1;
    this.y0 = lo - room;
    this.y1 = hi + room;

    this.axes(g);
    g.save();
    g.beginPath();
    g.rect(pad.l, pad.t, this.w, this.h);
    g.clip();
    const marks = o.marks ? o.marks() : {};
    if (d.wash !== undefined) this.wash(g, d, d.series[d.wash], i0, i1);
    for (const m of marks.lines || []) {
      const x = this.px(m.x);
      g.strokeStyle = css("ink-2");
      g.lineWidth = m.dash ? 1.5 : 1;
      g.setLineDash(m.dash ? [6, 4] : []);
      g.beginPath(); g.moveTo(x, pad.t); g.lineTo(x, pad.t + this.h); g.stroke();
    }
    for (const s of d.series) this.line(g, d, s, i0, i1);
    for (const m of marks.dots || []) this.dot(g, this.px(m.x), this.py(m.y), css(m.color));
    g.restore();

    g.fillStyle = css("ink-2");
    g.textBaseline = "alphabetic";
    let end = -Infinity;
    for (const m of (marks.lines || []).filter((l) => l.text).sort((a, b) => a.x - b.x)) {
      const x = this.px(m.x), tw = g.measureText(m.text).width;
      if (x < pad.l || x > pad.l + this.w) continue;
      const left = clamp(x - tw / 2, pad.l, pad.l + this.w - tw);
      if (left < end + 8) continue; // would overlap the previous label
      g.textAlign = "left";
      g.fillText(m.text, left, pad.t - 8);
      end = left + tw;
    }
    this.crosshair();
  }

  axes(g) {
    const { pad, o } = this, bottom = pad.t + this.h;
    const yt = ticks(this.y0, this.y1, this.h / 45), yText = tickText(yt, true);
    const xt = ticks(...this.view, this.w / 90), xText = tickText(xt, false);
    g.lineWidth = 1;
    g.fillStyle = css("ink-2");
    g.textAlign = "right";
    g.textBaseline = "middle";
    yt.values.forEach((v, i) => {
      const y = Math.round(this.py(v)) + 0.5;
      g.strokeStyle = css(o.zero && Math.abs(v) < 1e-12 ? "axis" : "grid");
      g.beginPath(); g.moveTo(pad.l, y); g.lineTo(pad.l + this.w, y); g.stroke();
      g.fillText(yText[i], pad.l - 8, y);
    });
    g.textAlign = "center";
    g.textBaseline = "top";
    g.strokeStyle = css("axis");
    g.beginPath(); g.moveTo(pad.l, bottom + 0.5); g.lineTo(pad.l + this.w, bottom + 0.5); g.stroke();
    xt.values.forEach((v, i) => {
      const x = this.px(v);
      if (x > pad.l + this.w - g.measureText(xText[i]).width / 2 + pad.r) return;
      g.fillText(xText[i], x, bottom + 7);
    });
    if (o.xLabel) g.fillText(o.xLabel, pad.l + this.w / 2, bottom + 24);
  }

  line(g, d, s, i0, i1) {
    g.strokeStyle = css(s.color);
    g.lineWidth = s.width || 2;
    g.lineJoin = g.lineCap = "round";
    g.setLineDash(s.dash || []);
    g.beginPath();
    const count = i1 - i0, { y } = s.column;
    let pen = false;
    if (count <= 4 * this.w) {
      for (let i = i0; i < i1; i++) {
        const v = y[i];
        if (v !== v) { pen = false; continue; }
        const x = this.px(d.xAt(i)), py = this.py(v);
        if (pen) g.lineTo(x, py); else g.moveTo(x, py);
        pen = true;
      }
    } else {
      // More samples than pixels: draw the min-max span of each bucket. Buckets
      // start at multiples of a power of two, so panning does not make them flicker.
      const size = 2 ** Math.ceil(Math.log2(count / (1.5 * this.w))), e = [0, 0];
      g.lineWidth = Math.min(g.lineWidth, 1.25);
      for (let i = Math.floor(i0 / size) * size; i < i1; i += size) {
        const to = Math.min(i + size, d.n);
        s.column.extent(i, to, e);
        if (e[0] > e[1]) { pen = false; continue; }
        const x = this.px(d.xAt((i + to - 1) >> 1));
        if (pen) g.lineTo(x, this.py(e[0])); else g.moveTo(x, this.py(e[0]));
        g.lineTo(x, this.py(e[1]));
        pen = true;
      }
    }
    g.stroke();
    g.setLineDash([]);
  }

  // Tint between a (short) series and zero
  wash(g, d, s, i0, i1) {
    const zero = this.py(0), { pad } = this;
    const area = new Path2D();
    area.moveTo(this.px(d.xAt(i0)), zero);
    for (let i = i0; i < i1; i++) area.lineTo(this.px(d.xAt(i)), this.py(s.column.y[i]));
    area.lineTo(this.px(d.xAt(i1 - 1)), zero);
    g.globalAlpha = 0.12;
    for (const [color, top, height] of [["good", pad.t, zero - pad.t], ["bad", zero, pad.t + this.h - zero]]) {
      g.save();
      g.beginPath();
      g.rect(pad.l, top, this.w, Math.max(height, 0));
      g.clip();
      g.fillStyle = css(color);
      g.fill(area);
      g.restore();
    }
    g.globalAlpha = 1;
  }

  dot(g, x, y, color) {
    g.beginPath(); g.arc(x, y, 6, 0, 7); g.fillStyle = css("surface"); g.fill();
    g.beginPath(); g.arc(x, y, 4, 0, 7); g.fillStyle = color; g.fill();
  }

  crosshair() {
    const g = this.over.begin(), { o, d, pad } = this;
    if (this.hover === null || !d) {
      this.tip.hide();
      if (o.onHover) o.onHover(null);
      return;
    }
    const i = this.index(this.hover), x = d.xAt(i), px = this.px(x);
    if (px < pad.l - 1 || px > pad.l + this.w + 1) return this.tip.hide();
    g.strokeStyle = css("ink-2");
    g.lineWidth = 1;
    g.beginPath(); g.moveTo(px, pad.t); g.lineTo(px, pad.t + this.h); g.stroke();
    const rows = [];
    let top = null;
    for (const s of d.series) {
      const v = s.column.y[i];
      if (s.quiet || v !== v) continue;
      const color = css(s.color), y = this.py(v);
      this.dot(g, px, y, color);
      top = top === null ? y : Math.min(top, y);
      rows.push([o.yFormat(v), s.name, color]);
    }
    if (!rows.length) return this.tip.hide();
    this.tip.show(px, top, o.xFormat(x), rows);
    if (this.speak) {
      this.live.textContent = o.xFormat(x) + ": " + rows.map((r) => r[1] + " " + r[0]).join(", ");
      this.speak = false;
    }
    if (o.onHover) o.onHover(x);
  }
}

function legend(items) {
  return el("div", { className: "legend" }, ...items.map(([name, color, dash]) =>
    el("span", {}, el("span", { className: "key", style: { borderColor: `var(--${color})`, borderTopStyle: dash ? "dashed" : "solid" } }), name)));
}

// mark: optional index of a row to highlight
function table(head, rows, mark) {
  return el("div", { className: "scroll round" }, el("table", { className: "table table-sm" },
    el("thead", {}, el("tr", {}, ...head.map((h) => el("th", { scope: "col" }, h)))),
    el("tbody", {}, ...rows.map((r, i) => el("tr", { className: i === mark ? "here" : "" }, ...r.map((c) => el("td", {}, c)))))));
}

const hint = () => el("div", { className: "row tight" }, el("kbd", { className: "kbd kbd-xs" }, "Drag"), "pan",
  el("kbd", { className: "kbd kbd-xs" }, "Click"), "then", el("kbd", { className: "kbd kbd-xs" }, "Scroll"), "zoom",
  el("kbd", { className: "kbd kbd-xs" }, "Double-click"), "reset");
