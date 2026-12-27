"use strict";
{
  const D = JSON.parse(document.getElementById("data").textContent);
  const amounts = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = (v) => {
    if (v === null) return "Unlimited";
    const a = Math.abs(v), text = a >= 1000 ? num(a, 0) : a >= 0.1 || a < 1e-9 ? amounts.format(a) : num(a);
    return (v <= -1e-9 ? "−" : "") + D.currency + text;
  };
  const strikes = [...new Set(D.legs.filter((l) => l.strike !== null).map((l) => l.strike))].sort((a, b) => a - b);
  const state = { spot: D.S, days: 0, shift: 0, greek: 0 };
  const GREEKS = [["Delta", "per 1 move in spot"], ["Gamma", "change in delta per 1 move in spot"],
    ["Vega", "per 1 point of volatility"], ["Theta", "per day"]];
  const out = new Float64Array(5);
  const at = (S, days, shift) => Model.position(D.legs, D.r, D.q, S, days, shift, out);
  const expiryName = D.mixedExpiries ? "At nearest expiry" : "At expiry";

  // Curves are recomputed for the visible range, so zooming in adds detail
  const POINTS = 401;
  function sample(x0, x1) {
    const xs = new Set(strikes.filter((k) => k > x0 && k < x1)); // keep the kinks sharp
    for (let i = 0; i < POINTS; i++) xs.add(x0 + (x1 - x0) * i / (POINTS - 1));
    return Float64Array.from(xs).sort();
  }
  const curve = (xs, days, shift, k) => new Column(Float64Array.from(xs, (x) => at(x, days, shift)[k]));

  const [lo, hi] = D.range;
  const shared = { xDomain: D.range, xLimits: [0, Math.max(hi * 2, D.S * 2)], minSpan: (hi - lo) / 200, zero: true, xFormat: (x) => "Spot " + num(x, 2) };
  const spotLines = () => [
    { x: D.S, text: "Spot " + num(D.S, 2) },
    ...(state.spot === D.S ? [] : [{ x: state.spot, dash: true, text: "Scenario " + num(state.spot, 2) }])];

  const pnl = new Plot({
    ...shared, label: "Profit and loss by spot price", height: 340, xLabel: "Spot price", yFormat: money,
    data(x0, x1) {
      const xs = sample(x0, x1);
      return {
        n: xs.length, xAt: (i) => xs[i], wash: 0,
        series: [
          { name: expiryName, color: "s2", column: curve(xs, D.horizonDays, state.shift, 0) },
          { name: "Scenario", color: "s1", column: curve(xs, state.days, state.shift, 0) }],
      };
    },
    marks: () => ({
      lines: spotLines(),
      dots: [{ x: state.spot, y: at(state.spot, state.days, state.shift)[0], color: "s1" }],
    }),
  });
  const greek = new Plot({
    ...shared, label: "Greek by spot price", height: 280, xLabel: "Spot price", yFormat: (v) => num(v),
    data(x0, x1) {
      const xs = sample(x0, x1);
      return { n: xs.length, xAt: (i) => xs[i], series: [{ name: GREEKS[state.greek][0], color: "s1", column: curve(xs, state.days, state.shift, state.greek + 1) }] };
    },
    marks: () => ({ lines: spotLines() }),
  });

  // --- P&L map: one small image scaled up ---
  const COLS = 120, ROWS = 60, pad = { l: 62, r: 14, t: 8, b: 40 };
  const map = el("div", { className: "plot", style: { height: "280px" }, role: "img", "aria-label": "Profit and loss by spot price and days from now. The scenario table below has the values." });
  const base = layer(map), over = layer(map), tip = tooltip(map);
  const tile = el("canvas", { width: COLS, height: ROWS });
  const field = new Float64Array(COLS * ROWS);
  const scaleLo = el("span"), scaleHi = el("span");
  const colours = (names) => {
    const g = el("canvas", { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true });
    return names.map((n) => { g.fillStyle = css(n); g.fillRect(0, 0, 1, 1); return g.getImageData(0, 0, 1, 1).data; });
  };
  const size = () => [map.clientWidth - pad.l - pad.r, map.clientHeight - pad.t - pad.b];
  const drawMap = frame(() => {
    const [w, h] = size();
    if (w < 20) return;
    let peak = 1e-12;
    for (let j = 0; j < ROWS; j++) {
      for (let i = 0; i < COLS; i++) {
        const v = at(lo + (hi - lo) * (i + 0.5) / COLS, D.horizonDays * (j + 0.5) / ROWS, state.shift)[0];
        field[j * COLS + i] = v;
        peak = Math.max(peak, Math.abs(v));
      }
    }
    const [neg, mid, pos] = colours(["div-neg", "div-mid", "div-pos"]);
    const t = tile.getContext("2d"), image = t.createImageData(COLS, ROWS);
    field.forEach((v, k) => {
      const a = Math.abs(v) / peak, end = v < 0 ? neg : pos;
      for (let c = 0; c < 3; c++) image.data[4 * k + c] = mid[c] + (end[c] - mid[c]) * a;
      image.data[4 * k + 3] = 255;
    });
    t.putImageData(image, 0, 0);
    const g = base.begin();
    g.imageSmoothingEnabled = false;
    g.drawImage(tile, pad.l, pad.t, w, h);
    g.fillStyle = css("ink-2");
    g.textAlign = "right"; g.textBaseline = "middle";
    const yt = ticks(0, D.horizonDays, 5), xt = ticks(lo, hi, w / 90);
    tickText(yt).forEach((s, i) => g.fillText(s, pad.l - 8, pad.t + yt.values[i] / D.horizonDays * h));
    g.textAlign = "center"; g.textBaseline = "top";
    tickText(xt).forEach((s, i) => g.fillText(s, pad.l + (xt.values[i] - lo) / (hi - lo) * w, pad.t + h + 7));
    g.fillText("Spot price", pad.l + w / 2, pad.t + h + 24);
    g.save();
    g.translate(12, pad.t + h / 2); g.rotate(-Math.PI / 2);
    g.textBaseline = "middle"; g.fillText("Days from now", 0, 0);
    g.restore();
    // Scenario marker
    g.save();
    g.beginPath(); g.rect(pad.l - 7, pad.t - 7, w + 14, h + 14); g.clip();
    const mx = pad.l + (state.spot - lo) / (hi - lo) * w, my = pad.t + state.days / D.horizonDays * h;
    g.beginPath(); g.arc(mx, my, 6, 0, 7); g.fillStyle = css("surface"); g.fill();
    g.beginPath(); g.arc(mx, my, 4, 0, 7); g.fillStyle = css("ink"); g.fill();
    g.restore();
    scaleLo.textContent = money(-peak);
    scaleHi.textContent = money(peak);
  });
  onRestyle(map, drawMap);
  const locate = (e) => {
    const box = map.getBoundingClientRect(), [w, h] = size();
    const fx = (e.clientX - box.left - pad.l) / w, fy = (e.clientY - box.top - pad.t) / h;
    return fx < 0 || fx > 1 || fy < 0 || fy > 1 ? null : { fx, fy, spot: lo + fx * (hi - lo), days: fy * D.horizonDays };
  };
  map.addEventListener("pointermove", (e) => {
    const p = locate(e), g = over.begin(), [w, h] = size();
    if (!p) return tip.hide();
    const i = Math.min(COLS - 1, Math.floor(p.fx * COLS)), j = Math.min(ROWS - 1, Math.floor(p.fy * ROWS));
    g.strokeStyle = css("ink");
    g.strokeRect(pad.l + i * w / COLS, pad.t + j * h / ROWS, w / COLS, h / ROWS);
    tip.show(pad.l + p.fx * w, pad.t + p.fy * h, `Spot ${num(p.spot, 0)}, day ${num(p.days, 1)}`,
      [[money(at(p.spot, p.days, state.shift)[0]), "P&L"]]);
  });
  map.addEventListener("pointerleave", () => { over.begin(); tip.hide(); });
  map.addEventListener("click", (e) => {
    const p = locate(e);
    if (p) set({ spot: p.spot, days: p.days });
  });

  // --- Controls ---
  function slider(name, min, max, step, key, show) {
    const value = el("output"), input = el("input", { type: "range", className: "range range-primary range-xs", min, max, step, oninput: () => { stop(); set({ [key]: Number(input.value) }); } });
    return {
      node: el("label", {}, el("span", {}, name, value), input),
      sync() { input.value = state[key]; value.textContent = show(state[key]); },
    };
  }
  const signed = (v, d) => (v > 0 ? "+" : "") + num(v, d);
  const sliders = [
    slider("Spot", lo, hi, "any", "spot", (v) => `${num(v, 2)} (${signed((v / D.S - 1) * 100, 1)}%)`),
    slider("Days from now", 0, D.horizonDays, "any", "days", (v) => `${num(v, 1)} of ${num(D.horizonDays, 1)}`),
    slider("Volatility shift", -0.2, 0.3, 0.005, "shift", (v) => signed(v * 100, 1) + " pts")];

  let playing = 0;
  const play = button({ onclick: () => (playing ? stop() : start()) });
  const playLabel = (name, text) => play.replaceChildren(icon(name), text);
  playLabel("play", "Play time decay");
  function stop() {
    cancelAnimationFrame(playing);
    playing = 0;
    playLabel("play", "Play time decay");
  }
  function start() {
    const from = state.days >= D.horizonDays ? 0 : state.days, t0 = performance.now();
    playLabel("pause", "Pause");
    const tick = (t) => {
      const days = Math.min(D.horizonDays, from + Math.max(0, t - t0) / 5000 * D.horizonDays);
      playing = requestAnimationFrame(tick);
      set({ days });
      if (days >= D.horizonDays) stop();
    };
    playing = requestAnimationFrame(tick);
  }

  const sign = (v) => (v > 1e-9 ? "up" : v < -1e-9 ? "down" : "");
  const figure = (name, tone, label, value) => {
    const node = el("div", { className: "figure" }, chip(name, tone),
      el("div", {}, el("span", { className: "label" }, label), el("div", { className: "value" }, value)));
    node.style.setProperty("--tone", `var(--${tone})`);
    return node;
  };
  const live = ["Scenario P&L", "Delta", "Gamma", "Vega", "Theta per day"].map((label) => {
    const value = el("div", { className: "value" });
    return { value, node: el("div", { className: "reading" }, el("span", { className: "label" }, label), value) };
  });
  const colored = (v) => el("span", { className: sign(v) }, money(v));
  const greekNote = el("span");
  const greekButtons = GREEKS.map(([name], i) => button({ className: "btn btn-sm join-item", onclick: () => set({ greek: i }) }, name));

  const MOVES = [-0.1, -0.05, -0.03, -0.01, 0, 0.01, 0.03, 0.05, 0.1];
  const stress = el("div");
  const drawTable = () => stress.replaceChildren(table(
    ["Spot move", "Spot", "Scenario P&L", expiryName, "Delta", "Gamma", "Vega", "Theta per day"],
    MOVES.map((m) => {
      const S = D.S * (1 + m), end = at(S, D.horizonDays, state.shift)[0], v = at(S, state.days, state.shift);
      return [signed(m * 100, 0) + "%", num(S, 2), colored(v[0]), colored(end), num(v[1]), num(v[2]), num(v[3]), money(v[4])];
    }), MOVES.indexOf(0)));

  const update = frame(() => {
    sliders.forEach((s) => s.sync());
    const v = at(state.spot, state.days, state.shift);
    [money(v[0]), num(v[1]), num(v[2]), money(v[3]), money(v[4])].forEach((s, i) => { live[i].value.textContent = s; });
    live[0].value.className = "value " + sign(v[0]);
    greekButtons.forEach((b, i) => b.setAttribute("aria-pressed", String(i === state.greek)));
    greekNote.textContent = GREEKS[state.greek][1];
    pnl.draw();
    greek.draw();
    drawTable();
  });
  function set(change) {
    Object.assign(state, change);
    update();
    drawMap();
  }

  const be = D.breakevens.length ? D.breakevens.map((b) => num(b, 2)).join(" / ") : "None";
  const loss = D.maxLoss === null || D.maxLoss < 0;
  document.getElementById("app").append(
    header("layers", D.title, [
      badge("Spot " + num(D.S, 2), "activity"),
      badge(`${num(D.horizonDays, 1)} days to ${D.mixedExpiries ? "nearest " : ""}expiry`, "calendar-days"),
      badge(D.legs.length + (D.legs.length === 1 ? " leg" : " legs"), "layers")]),
    el("div", { className: "figures" },
      figure("wallet", "s1", D.netPremium < 0 ? "Net credit" : "Net debit", money(Math.abs(D.netPremium))),
      figure("trending-up", "good", "Max profit", money(D.maxProfit)),
      figure("trending-down", loss ? "bad" : "good", "Max loss", money(D.maxLoss)),
      figure("scale", "s4", D.breakevens.length === 1 ? "Breakeven" : "Breakevens", be),
      figure("circle-percent", "s7", "Probability of profit", D.pop === null ? "–" : num(D.pop * 100, 1) + "%")),
    panel("sliders-horizontal", "Scenario",
      [el("div", { className: "row tight" }, play, button({ onclick: () => { stop(); set({ spot: D.S, days: 0, shift: 0 }); } }, icon("rotate-ccw"), "Reset scenario"))],
      [el("div", { className: "panel-body" }, el("div", { className: "sliders" }, ...sliders.map((s) => s.node)),
        el("div", { className: "readings" }, ...live.map((t) => t.node)))]),
    panel("chart-line", "Profit and loss", [legend([["Scenario", "s1"], [expiryName, "s2"]]), pnl.buttons()],
      [el("div", { className: "panel-body" }, pnl.host)], hint()),
    el("div", { className: "pair" },
      panel("activity", "Greeks", [el("div", { className: "join", role: "group", "aria-label": "Greek" }, ...greekButtons)],
        [el("div", { className: "panel-body" }, greek.host)], greekNote),
      panel("grid-3x3", "P&L by spot and date", [el("div", { className: "row legend tight" }, scaleLo,
        el("div", { className: "scale", style: { background: "linear-gradient(90deg, var(--div-neg), var(--div-mid), var(--div-pos))" } }), scaleHi)],
        [el("div", { className: "panel-body" }, map)], "Click a point to set the scenario.")),
    panel("table-2", "Scenario table", [], [stress]),
    panel("target", "Positions", [], [table(
      ["Leg", "Quantity", "Strike", "Days", "Volatility", "Entry price"],
      D.legs.map((l) => [
        el("span", { className: "row tight" }, el("span", { className: "badge badge-sm " + (l.quantity > 0 ? "long" : "short") }, l.quantity > 0 ? "Long" : "Short"), l.kind),
        num(Math.abs(l.quantity), 2), l.strike === null ? "–" : num(l.strike, 2), l.T === null ? "–" : num(l.T * 365, 1),
        l.vol === null ? "–" : num(l.vol * 100, 2) + "%", D.currency + amounts.format(l.entry)]))]));
  window.explorer = { state, set, pnl, greek };
  set({});
}
