"use strict";
{
  const D = JSON.parse(document.getElementById("data").textContent);
  const nK = D.strikes.length, nT = D.days.length;
  const known = D.iv.flat().filter((v) => v !== null);
  const zLo = Math.min(...known), zHi = Math.max(...known), zSpan = zHi - zLo || 0.01;
  const kLo = D.strikes[0], kSpan = D.strikes[nK - 1] - kLo || 1, tLo = D.days[0], tSpan = D.days[nT - 1] - tLo || 1;
  const pct = (v) => num(v * 100, 2) + "%", dayText = (d) => num(d, 1) + " days";
  const START = { yaw: -0.65, pitch: 0.5, zoom: 1 };
  const cam = { ...START };
  let selected = 0;

  const host = el("div", {
    className: "plot", tabIndex: 0, role: "group", style: { height: "460px", cursor: "grab" },
    "aria-label": "3D implied volatility surface. Arrow keys rotate, plus and minus zoom, 0 resets. The data table below has the values.",
  });
  const base = layer(host), over = layer(host), tip = tooltip(host);
  const points = D.iv.map((row) => row.map(() => [0, 0, 0]));

  // Unit cube to screen, orthographic: returns [x, y, depth]
  function project(u, v, h) {
    const x = u - 0.5, y = v - 0.5, z = (h - 0.5) * 0.6;
    const c = Math.cos(cam.yaw), s = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
    const x1 = x * c - y * s, y1 = x * s + y * c;
    const k = Math.min(host.clientWidth * 0.55, host.clientHeight * 0.74) * cam.zoom;
    return [host.clientWidth / 2 + x1 * k, host.clientHeight * 0.47 - (y1 * sp + z * cp) * k, y1 * cp - z * sp];
  }
  const parse = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

  const draw = frame(() => {
    const g = base.begin();
    if (host.clientWidth < 20) return;
    const line = (a, b) => { g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); };
    const kt = ticks(kLo, kLo + kSpan, 5), tt = ticks(tLo, tLo + tSpan, 5), zt = ticks(zLo * 100, (zLo + zSpan) * 100, 4);
    const ku = kt.values.map((k) => (k - kLo) / kSpan), tv = tt.values.map((t) => (t - tLo) / tSpan), zh = zt.values.map((z) => (z / 100 - zLo) / zSpan);
    // Walls sit on the far sides, axis labels on the near ones
    const farU = project(0, 0.5, 0)[2] > project(1, 0.5, 0)[2] ? 0 : 1, farV = project(0.5, 0, 0)[2] > project(0.5, 1, 0)[2] ? 0 : 1;
    g.lineWidth = 1;
    g.strokeStyle = css("grid");
    for (const u of ku) { line(project(u, 0, 0), project(u, 1, 0)); line(project(u, farV, 0), project(u, farV, 1)); }
    for (const v of tv) { line(project(0, v, 0), project(1, v, 0)); line(project(farU, v, 0), project(farU, v, 1)); }
    for (const h of zh) { line(project(0, farV, h), project(1, farV, h)); line(project(farU, 0, h), project(farU, 1, h)); }

    const faces = [];
    for (let j = 0; j < nT; j++) {
      for (let i = 0; i < nK; i++) {
        const z = D.iv[j][i];
        points[j][i] = z === null ? null : project((D.strikes[i] - kLo) / kSpan, (D.days[j] - tLo) / tSpan, (z - zLo) / zSpan);
      }
    }
    for (let j = 0; j + 1 < nT; j++) {
      for (let i = 0; i + 1 < nK; i++) {
        const p = [points[j][i], points[j][i + 1], points[j + 1][i + 1], points[j + 1][i]];
        if (p.includes(null)) continue;
        const mean = (D.iv[j][i] + D.iv[j][i + 1] + D.iv[j + 1][i + 1] + D.iv[j + 1][i]) / 4;
        faces.push([p[0][2] + p[1][2] + p[2][2] + p[3][2], (mean - zLo) / zSpan, p]);
      }
    }
    faces.sort((a, b) => b[0] - a[0]);
    const lo = parse(css("seq-lo")), hi = parse(css("seq-hi"));
    g.lineJoin = "round";
    g.strokeStyle = css("surface");
    g.lineWidth = faces.length > 1500 ? 0.3 : 0.8;
    for (const [, a, p] of faces) {
      g.fillStyle = `rgb(${lo.map((c, k) => Math.round(c + (hi[k] - c) * a)).join()})`;
      g.beginPath();
      p.forEach((q, k) => (k ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1])));
      g.closePath(); g.fill(); g.stroke();
    }

    // Quotes of the selected expiry
    g.strokeStyle = css("s2");
    g.lineWidth = 2;
    g.beginPath();
    let pen = false;
    for (const p of points[selected]) {
      if (p) { if (pen) g.lineTo(p[0], p[1]); else g.moveTo(p[0], p[1]); }
      pen = p !== null;
    }
    g.stroke();

    g.fillStyle = css("ink-2");
    g.textBaseline = "middle";
    const centre = project(0.5, 0.5, 0);
    const label = (text, p, gap) => { // pushed away from the centre of the floor
      const dx = p[0] - centre[0], dy = p[1] - centre[1], n = Math.hypot(dx, dy) || 1;
      g.textAlign = Math.abs(dx) < 20 ? "center" : dx < 0 ? "right" : "left";
      g.fillText(text, p[0] + dx / n * gap, p[1] + dy / n * gap + 4);
    };
    tickText(kt).forEach((s, i) => label(s, project(ku[i], 1 - farV, 0), 10));
    tickText(tt).forEach((s, i) => label(s, project(1 - farU, tv[i], 0), 10));
    label("Strike", project(0.5, 1 - farV, 0), 44);
    label("Days to expiry", project(1 - farU, 0.5, 0), 40);
    const corners = [[farU, 1 - farV], [1 - farU, farV]].sort((a, b) => project(...a, 0)[0] - project(...b, 0)[0]);
    g.textAlign = "right";
    tickText(zt).forEach((s, i) => { const p = project(...corners[0], zh[i]); g.fillText(s + "%", p[0] - 8, p[1]); });
  });
  onRestyle(host, draw);

  let drag = null;
  const rotate = (dx, dy) => { cam.yaw += dx; cam.pitch = clamp(cam.pitch + dy, 0.05, Math.PI / 2); over.begin(); tip.hide(); draw(); };
  const zoom = (f) => { cam.zoom = clamp(cam.zoom * f, 0.5, 4); draw(); };
  const reset = () => { Object.assign(cam, START); draw(); };
  host.addEventListener("pointerdown", (e) => { drag = [e.clientX, e.clientY, 0]; host.setPointerCapture(e.pointerId); });
  host.addEventListener("pointermove", (e) => {
    if (drag) {
      const dx = e.clientX - drag[0], dy = e.clientY - drag[1];
      drag = [e.clientX, e.clientY, drag[2] + Math.abs(dx) + Math.abs(dy)];
      rotate(-dx * 0.008, dy * 0.008);
      return;
    }
    const hit = nearest(e), g = over.begin();
    if (!hit) return tip.hide();
    const p = points[hit.j][hit.i];
    g.beginPath(); g.arc(p[0], p[1], 6, 0, 7); g.fillStyle = css("surface"); g.fill();
    g.beginPath(); g.arc(p[0], p[1], 4, 0, 7); g.fillStyle = css("s2"); g.fill();
    tip.show(p[0], p[1], `Strike ${num(D.strikes[hit.i], 2)}, ${dayText(D.days[hit.j])}`, [[pct(D.iv[hit.j][hit.i]), "implied volatility"]]);
  });
  host.addEventListener("pointerup", (e) => {
    const hit = drag && drag[2] < 4 && nearest(e);
    drag = null;
    if (hit) select(hit.j);
  });
  host.addEventListener("pointercancel", () => { drag = null; });
  host.addEventListener("pointerleave", () => { over.begin(); tip.hide(); });
  host.addEventListener("dblclick", reset);
  host.addEventListener("wheel", (e) => {
    if (!(e.ctrlKey || e.metaKey || document.activeElement === host)) return;
    e.preventDefault();
    zoom(Math.exp(-clamp(e.deltaY, -100, 100) * 0.003));
  }, { passive: false });
  host.addEventListener("keydown", (e) => {
    const action = {
      ArrowLeft: () => rotate(0.1, 0), ArrowRight: () => rotate(-0.1, 0), ArrowUp: () => rotate(0, -0.1), ArrowDown: () => rotate(0, 0.1),
      "+": () => zoom(1.2), "=": () => zoom(1.2), "-": () => zoom(1 / 1.2), 0: reset,
    }[e.key];
    if (action) { e.preventDefault(); action(); }
  });
  // Closest quote within 24px; the one in front wins a near tie
  function nearest(e) {
    const box = host.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
    let best = null, score = Infinity;
    points.forEach((row, j) => row.forEach((p, i) => {
      if (!p) return;
      const d = Math.hypot(p[0] - x, p[1] - y), s = d + p[2] * 12;
      if (d <= 24 && s < score) { score = s; best = { i, j }; }
    }));
    return best;
  }

  // --- Smiles: the selected expiry over the others in grey ---
  const smiles = D.iv.map((row) => new Column(Float64Array.from(row, (v) => (v === null ? NaN : v * 100))));
  const lonely = nK < 2;
  const smile = new Plot({
    label: "Volatility smile", height: 280, xLabel: "Strike",
    xDomain: lonely ? [kLo * 0.9, kLo * 1.1] : [kLo, kLo + kSpan], xLimits: lonely ? [kLo * 0.9, kLo * 1.1] : [kLo, kLo + kSpan],
    minSpan: kSpan / 50,
    data: () => ({
      n: nK, xAt: (i) => D.strikes[i],
      series: [...smiles.map((column) => ({ name: "", color: "muted-line", width: 1.25, column, quiet: true })),
        { name: dayText(D.days[selected]), color: "s2", column: smiles[selected] }],
    }),
    xFormat: (x) => "Strike " + num(x, 2), yFormat: (v) => num(v, 2) + "%",
  });
  const picked = el("output"), pick = el("input", { type: "range", min: 0, max: nT - 1, step: 1, value: 0, oninput: () => select(Number(pick.value)) });
  function select(j) {
    selected = j;
    pick.value = j;
    pick.setAttribute("aria-valuetext", dayText(D.days[j]));
    picked.textContent = dayText(D.days[j]);
    draw();
    smile.redraw();
  }

  document.getElementById("app").append(
    el("h1", {}, D.title),
    el("section", { className: "card" },
      el("div", { className: "row head" }, el("h2", {}, "Surface"),
        el("div", { className: "row legend", style: { gap: "6px" } }, pct(zLo),
          el("div", { className: "scale", style: { background: "linear-gradient(90deg, var(--seq-lo), var(--seq-hi))" } }), pct(zHi)),
        el("button", { type: "button", onclick: reset }, "Reset view")),
      host, el("div", { className: "sub" }, "Drag to rotate. Click a point to select its expiry. Click, then scroll to zoom.")),
    el("section", { className: "card" },
      el("div", { className: "row head" }, el("h2", {}, "Smile, implied volatility (%)"), legend([["Selected expiry", "s2"], ["Other expiries", "muted-line"]]), smile.buttons()),
      nT > 1 ? el("div", { className: "sliders" }, el("label", {}, el("span", {}, "Expiry", picked), pick)) : "",
      smile.host),
    el("details", { className: "card" }, el("summary", {}, "Data table"),
      table(["Strike", ...D.days.map(dayText)], D.strikes.map((k, i) => [num(k, 2), ...D.iv.map((row) => (row[i] === null ? "–" : pct(row[i])))]))));
  window.surface = { cam, select, draw };
  select(0);
}
