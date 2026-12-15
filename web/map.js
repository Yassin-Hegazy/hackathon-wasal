// WASL map: draws the area from the project's own data on a canvas. No map library and no tiles, so it works offline.
// World units are metres east / north of the station (EPSG:32636), like the 3D scene.

export const COLOR = {
  ground: "#f3f0ea", road: "#ffffff", roadEdge: "#ddd7cb", busy: "#e6dfd2",
  homes: "#cdc2ae", other: "#e9e4da", today: "#6f949a", gained: "#00909e",
  plan: "#00909e", old: "#cf6a22", scooter: "#6d55b8", ink: "#14202b", track: "#3a4651",
};
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;

// WGS84 -> UTM 36N (metres). Same series as the 3D scene; good to a millimetre here.
export function utm36(lon, lat) {
  const a = 6378137, f = 1 / 298.257223563, k0 = 0.9996, r = Math.PI / 180;
  const e2 = f * (2 - f), ep = e2 / (1 - e2), p = lat * r, l = (lon - 33) * r;
  const N = a / Math.sqrt(1 - e2 * Math.sin(p) ** 2), T = Math.tan(p) ** 2, C = ep * Math.cos(p) ** 2, A = Math.cos(p) * l;
  const M = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * p - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * Math.sin(2 * p)
    + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * Math.sin(4 * p) - (35 * e2 ** 3 / 3072) * Math.sin(6 * p));
  return [500000 + k0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep) * A ** 5 / 120),
    k0 * (M + N * Math.tan(p) * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24 + (61 - 58 * T + T * T + 600 * C - 330 * ep) * A ** 6 / 720))];
}

const mix = (a, b, t) => {
  const h = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const x = h(a), y = h(b);
  return `rgb(${x.map((v, i) => Math.round(v + (y[i] - v) * t)).join(",")})`;
};
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);

export class CityMap {
  constructor(canvas, tip) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.still = document.createElement("canvas");        // buildings + streets, redrawn only when they change
    this.tip = tip;
    this.view = { x: 0, y: 0, s: 0.3 };
    this.lines = []; this.docks = []; this.lanes = []; this.old = []; this.stops = [];
    this.lens = "reach"; this.showOld = false; this.showPlan = true;
    this.pad = { l: 0, r: 0, t: 0, b: 0 };
    this.dirty = true; this.anim = null; this.fly = null;
    this.bind();
    new ResizeObserver(() => this.resize()).observe(canvas);
    this.resize();
    requestAnimationFrame((t) => this.frame(t));
  }

  setCity({ origin, buildings, rows, people, streets, monorail }) {
    const [E0, N0] = origin;
    this.geo = (lon, lat) => { const [x, y] = utm36(lon, lat); return [x - E0, y - N0]; };
    this.b = buildings.map(([h, c], i) => {
      let x = 0, y = 0; const n = c.length / 2;
      for (let k = 0; k < c.length; k += 2) { x += c[k]; y += c[k + 1]; }
      x /= n; y /= n;
      return { h, c, x, y, d: Math.hypot(x, y), row: rows[i], people: people[rows[i]] };
    });
    this.state = new Uint8Array(this.b.length); this.from = new Uint8Array(this.b.length);
    this.streets = streets.map((f) => ({ pts: f.geometry.coordinates.map(([a, b]) => this.geo(a, b)), p: f.properties }))
      .filter((s) => s.p.crossing_type === "");
    this.track = monorail;
    this.roads = [1,2,3,4].map(level => this.streets.filter(s => s.p.lts === level));
    this.heatBins = new Map();
    this.trackLen = monorail.map((l) => l.slice(1).reduce((s, p, i) => s + Math.hypot(p[0] - l[i][0], p[1] - l[i][1]), 0));
    this.dirty = true;
  }

  // ---------------------------------------------------------------- what is on the map
  /** Colour homes: reached today, newly reached, or neither. base/plan are minutes x 10 per building row. */
  setReach(base, plan, limit) {
    const next = new Uint8Array(this.b.length);
    this.b.forEach((b, i) => {
      if (!b.people) { next[i] = 0; return; }
      const a = base && base[b.row] != null && base[b.row] <= limit, p = plan && plan[b.row] != null && plan[b.row] <= limit;
      next[i] = a ? 2 : p ? 3 : 1;
    });
    this.from = this.mixing() > 0 && this.anim ? this.state.slice() : this.state;
    this.state = next;
    this.anim = REDUCED || !next.some((v,i)=>v!==this.from[i]) ? null : { t0: performance.now(), ms: 1300 };
    this.dirty = true;
  }
  mixing() { return this.anim ? 1 : 0; }

  setPlan({ lines = [], docks = [], lanes = [] }) {
    this.lines = lines.map((l, i) => this.makeLine(l, i));
    this.docks = docks.map((d) => ({ ...d, p: this.geo(d.lon, d.lat) }));
    this.lanes = lanes.map((l) => l.map(([a, b]) => this.geo(a, b)));
    this.born = performance.now();
  }
  setOld(lines) { this.old = lines.map((l, i) => this.makeLine(l, i)); }
  makeLine(l, i) {
    const pts = l.path.map(([a, b]) => this.geo(a, b)), at = [0];
    for (let k = 1; k < pts.length; k++) at.push(at[k - 1] + Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]));
    return { ...l, i, pts, at, len: at[at.length - 1], stopPts: l.stops.map(([a, b]) => this.geo(a, b)) };
  }
  along(line, d) {
    d = ((d % line.len) + line.len) % line.len;
    let a = 0, b = line.at.length - 1;
    while (b - a > 1) { const m = (a + b) >> 1; if (line.at[m] <= d) a = m; else b = m; }
    const t = (d - line.at[a]) / Math.max(1e-6, line.at[b] - line.at[a]), p = line.pts[a], q = line.pts[b];
    return [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, Math.atan2(-(q[1] - p[1]), q[0] - p[0])];
  }

  // ---------------------------------------------------------------- camera
  resize() {
    const r = Math.min(devicePixelRatio || 1, 2), w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h || (this.w === w && this.h === h && this.r === r)) return;
    for (const c of [this.canvas, this.still]) { c.width = Math.round(w * r); c.height = Math.round(h * r); }
    this.r = r; this.w = w; this.h = h; this.dirty = true;
    if (this.lastFit && !this.moved) this.jump(this.fitView(this.lastFit));
  }
  fitView([x0, y0, x1, y1]) {
    const w = this.w - this.pad.l - this.pad.r, h = this.h - this.pad.t - this.pad.b;
    const s = Math.min(w / (x1 - x0), h / (y1 - y0));
    return { s, x: (x0 + x1) / 2 + (this.pad.r - this.pad.l) / 2 / s, y: (y0 + y1) / 2 + (this.pad.t - this.pad.b) / 2 / s };
  }
  fit(box, ms = 1100) { this.lastFit = box; this.moved = false; this.go(this.fitView(box), ms); }
  jump(v) { this.view = v; this.fly = null; this.dirty = true; }
  go(v, ms) { if (REDUCED || !ms) this.jump(v); else this.fly = { a: { ...this.view }, b: v, t0: performance.now(), ms }; }
  px(x, y) { const v = this.view; return [(x - v.x) * v.s + this.w / 2, (v.y - y) * v.s + this.h / 2]; }
  world(px, py) { const v = this.view; return [(px - this.w / 2) / v.s + v.x, v.y - (py - this.h / 2) / v.s]; }

  // ---------------------------------------------------------------- drawing
  frame(t) {
    requestAnimationFrame((u) => this.frame(u));
    if (!this.b || !this.w || this.canvas.offsetParent === null) return;
    if (this.fly) {
      const k = Math.min(1, (t - this.fly.t0) / this.fly.ms), e = ease(k), { a, b } = this.fly;
      const s = a.s * (b.s / a.s) ** e;
      this.view = { s, x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e };
      this.dirty = true;
      if (k === 1) this.fly = null;
    }
    if (this.anim) { this.dirty = true; if (t - this.anim.t0 > this.anim.ms + 200) this.anim = null; }
    if (this.dirty) { this.drawStill(t); this.dirty = false; }
    const c = this.ctx;
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.drawImage(this.still, 0, 0);
    c.setTransform(this.r, 0, 0, this.r, 0, 0);
    this.drawLive(c, t);
  }

  path(c, pts) {
    const v = this.view, cx = this.w/2, cy = this.h/2;
    for(let i=0; i<pts.length; ++i) {
      const x=(pts[i][0]-v.x)*v.s+cx, y=(v.y-pts[i][1])*v.s+cy;
      if(i) c.lineTo(x,y); else c.moveTo(x,y);
    }
  }

  drawStill(t) {
    const c = this.still.getContext("2d"), v = this.view, heat = this.lens === "heat";
    c.setTransform(this.r, 0, 0, this.r, 0, 0);
    c.fillStyle = heat ? "#f6ead9" : COLOR.ground; c.fillRect(0, 0, this.w, this.h);
    c.lineCap = c.lineJoin = "round";
    if (heat && this.shade) {                                // the real building shadows at this hour
      const shadows = new Path2D();
      for (const ring of this.shade) { this.path(shadows, ring); }
      c.fillStyle = "rgba(60,86,122,.20)"; c.fill(shadows);
    }
    const width = (s) => Math.max(s.p.lts >= 4 ? 2.2 : s.p.lts === 3 ? 1.6 : 0.9,
      (s.p.lts >= 4 ? 13 : s.p.lts === 3 ? 10 : s.p.lts === 2 ? 7 : 2.5) * v.s);
    if (heat) {
      if (!this.heatBins.has(this.shadeKey)) {
        const groups = new Map();
        for (const s of this.streets) {
          const shade = s.p[this.shadeKey] ?? 0, k = `${Math.round(shade * 5)}|${s.p.lts}`;
          if (!groups.has(k)) groups.set(k, []);
          groups.get(k).push(s);
        }
        this.heatBins.set(this.shadeKey,groups);
      }
      const bins = this.heatBins.get(this.shadeKey);
      for (const [k, list] of bins) {
        c.beginPath(); list.forEach((s) => this.path(c, s.pts));
        c.strokeStyle = mix("#e58a3c", "#3f6ea3", +k.split("|")[0] / 5); c.lineWidth = width(list[0]) * 0.8; c.stroke();
      }
    } else {
      for (const pass of [0, 1]) for (const lts of [1, 2, 3, 4]) {
        const list = this.roads[lts-1];
        if (lts === 1 && v.s < 0.5) continue;
        c.beginPath(); list.forEach((s) => this.path(c, s.pts));
        c.strokeStyle = pass ? (lts >= 3 ? "#fffdf8" : COLOR.road) : COLOR.roadEdge;
        c.lineWidth = list.length ? width(list[0]) + (pass ? 0 : 1.4) : 1;
        c.stroke();
      }
    }
    // buildings, grouped by colour so 5,000 of them cost a few fills
    const kinds = heat ? [COLOR.other, "#e2d3bd", "#e2d3bd", "#e2d3bd"] : [COLOR.other, COLOR.homes, COLOR.today, COLOR.gained];
    const groups = new Map(), L = 8;
    this.b.forEach((b, i) => {
      const [x, y] = this.px(b.x, b.y);
      if (x < -60 || y < -60 || x > this.w + 60 || y > this.h + 60) return;
      let k = 1;
      if (this.anim) k = Math.max(0, Math.min(1, (t - this.anim.t0 - b.d * 0.55) / 420));
      const key = this.from[i] === this.state[i] || k >= 1 ? this.state[i] * 100 + 99
        : k <= 0 ? this.from[i] * 100 + 99 : this.from[i] * 1000 + this.state[i] * 10 + 10000 + Math.round(k * L) / L * 9;
      if (!groups.has(key)) groups.set(key, { list: [], a: this.from[i], b: this.state[i], k: this.from[i] === this.state[i] || k >= 1 ? 1 : k <= 0 ? 0 : Math.round(k * L) / L });
      groups.get(key).list.push(b);
    });
    const poly = (path, b, dx, dy) => {
      const p = b.c;
      for (let i = 0; i < p.length; i += 2) {
        const x = (p[i] - v.x) * v.s + this.w / 2 + dx, y = (v.y - p[i + 1]) * v.s + this.h / 2 + dy;
        i ? path.lineTo(x, y) : path.moveTo(x, y);
      }
      // fill() implicitly closes each subpath. No stroke is applied here.
    };
    if (v.s > 0.28 && !heat) {                               // a soft drop so blocks read as buildings
      const drops = new Path2D();
      for (const { list } of groups.values()) for (const b of list) poly(drops, b, b.h * v.s * 0.22, b.h * v.s * 0.3);
      c.fillStyle = "rgba(60,50,35,.10)"; c.fill(drops);
    }
    for (const g of groups.values()) {
      const homes = new Path2D(); for (const b of g.list) poly(homes, b, 0, 0);
      c.fillStyle = g.k === 1 ? kinds[g.b] : g.k === 0 ? kinds[g.a] : mix(kinds[g.a], kinds[g.b], g.k);
      c.fill(homes);
    }
    // the monorail
    c.beginPath(); for (const l of this.track) this.path(c, l);
    c.strokeStyle = "#fff"; c.lineWidth = Math.max(5, 7 * v.s); c.stroke();
    c.strokeStyle = COLOR.track; c.lineWidth = Math.max(2, 3 * v.s); c.stroke();
  }

  drawLive(c, t) {
    const v = this.view;
    c.lineCap = c.lineJoin = "round";
    this.train(c, t);
    if (this.showPlan) {
      if (this.lanes.length) {
        c.beginPath(); for (const l of this.lanes) this.path(c, l);
        c.strokeStyle = "#fff"; c.lineWidth = 7; c.stroke(); c.strokeStyle = COLOR.scooter; c.lineWidth = 3.5; c.stroke();
      }
      const grow = REDUCED ? 1 : Math.min(1, (t - (this.born || 0)) / 1400);
      for (const line of this.lines) this.loop(c, line, COLOR.plan, grow, t);
      for (const d of this.docks) this.dot(c, d.p, 6, COLOR.scooter);
      for (const line of this.lines) {
        line.stopPts.forEach((p) => this.dot(c, p, 5.5, "#fff", COLOR.plan));
        if (grow === 1) for (let k = 0; k < line.vans; k++) this.van(c, line, t, k, COLOR.plan);
      }
    }
    if (this.showOld) for (const line of this.old) {
      const grow = REDUCED ? 1 : Math.min(1, (t - this.oldBorn) / 5200);
      this.loop(c, line, COLOR.old, grow, t);
      line.stopPts.forEach((p) => this.dot(c, p, 4.5, "#fff", COLOR.old));
      if (grow < 1) { const [x, y, a] = this.along(line, line.len * grow * 0.9999); this.vanAt(c, x, y, a, COLOR.old); }
    }
    // the station
    const [sx, sy] = this.px(28, -28);
    c.beginPath(); c.arc(sx, sy, 11, 0, 7); c.fillStyle = "#fff"; c.fill();
    c.beginPath(); c.arc(sx, sy, 8, 0, 7); c.fillStyle = COLOR.ink; c.fill();
    c.font = "600 14px 'Segoe UI', system-ui, sans-serif"; c.textBaseline = "middle";
    const label = "Narges station", w = c.measureText(label).width;
    c.fillStyle = COLOR.ink; c.beginPath(); c.roundRect(sx + 16, sy - 13, w + 18, 26, 6); c.fill();
    c.fillStyle = "#fff"; c.fillText(label, sx + 25, sy + 1);
    if (this.hover) {
      const [x, y] = this.hover.at; c.beginPath(); c.arc(x, y, 12, 0, 7);
      c.strokeStyle = COLOR.ink; c.lineWidth = 2; c.stroke();
    }
  }

  loop(c, line, color, grow, t) {
    const draw = () => {
      c.beginPath();
      if (grow >= 1) this.path(c, line.pts);
      else {
        const end = line.len * ease(grow), part = line.pts.filter((_, i) => line.at[i] <= end);
        const [x, y] = this.along(line, Math.min(end, line.len * 0.9999));
        this.path(c, [...part, [x, y]]);
      }
    };
    draw(); c.strokeStyle = "#fff"; c.lineWidth = 8; c.stroke();
    draw(); c.strokeStyle = color; c.lineWidth = 4; c.stroke();
    if (grow >= 1 && !REDUCED) {                            // direction of travel
      c.setLineDash([2, 22]); c.lineDashOffset = -(t / 45) % 24;
      draw(); c.strokeStyle = "rgba(255,255,255,.9)"; c.lineWidth = 2; c.stroke(); c.setLineDash([]);
    }
  }
  dot(c, p, r, fill, ring) {
    const [x, y] = this.px(p[0], p[1]);
    c.beginPath(); c.arc(x, y, r + 2, 0, 7); c.fillStyle = ring || "#fff"; c.fill();
    c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = fill; c.fill();
  }
  van(c, line, t, k, color) {
    // twenty times real speed: a 16-minute loop takes 48 seconds on screen
    const u = REDUCED ? 0.12 : t / 1000 / (line.cycle_min * 60 / 20);
    const [x, y, a] = this.along(line, ((u + k / line.vans) % 1) * line.len);
    this.vanAt(c, x, y, a, color);
  }
  vanAt(c, wx, wy, a, color) {
    const [x, y] = this.px(wx, wy);
    c.save(); c.translate(x, y); c.rotate(a);
    c.fillStyle = "#fff"; c.beginPath(); c.roundRect(-12, -7, 24, 14, 5); c.fill();
    c.fillStyle = color; c.beginPath(); c.roundRect(-10, -5, 20, 10, 3.5); c.fill();
    c.fillStyle = "rgba(255,255,255,.85)"; c.fillRect(4, -3.4, 3.2, 6.8);
    c.restore();
  }
  train(c, t) {
    const k = this.trackLen?.indexOf(Math.max(...this.trackLen)); if (k == null || k < 0 || REDUCED) return;
    const l = this.track[k], L = this.trackLen[k], head = ((t / 1000 * 42) % (L + 500)) - 60, pts = [];
    let d = 0;
    for (let i = 1; i < l.length; i++) {
      const seg = Math.hypot(l[i][0] - l[i - 1][0], l[i][1] - l[i - 1][1]);
      for (const q of [head - 62, head]) if (q >= d && q < d + seg) pts.push([l[i - 1][0] + (l[i][0] - l[i - 1][0]) * (q - d) / seg, l[i - 1][1] + (l[i][1] - l[i - 1][1]) * (q - d) / seg]);
      if (d + seg > head - 62 && d + seg < head) pts.push(l[i]);
      d += seg;
    }
    if (pts.length < 2) return;
    c.beginPath(); this.path(c, pts); c.lineCap = "butt";
    c.strokeStyle = "#fff"; c.lineWidth = Math.max(9, 11 * this.view.s); c.stroke();
    c.strokeStyle = COLOR.ink; c.lineWidth = Math.max(6, 8 * this.view.s); c.stroke(); c.lineCap = "round";
  }

  // ---------------------------------------------------------------- pointer
  bind() {
    const el = this.canvas; let drag = null;
    el.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, v: { ...this.view } }; el.setPointerCapture(e.pointerId); this.fly = null; });
    el.addEventListener("pointermove", (e) => {
      if (drag) {
        this.view = { ...drag.v, x: drag.v.x - (e.clientX - drag.x) / drag.v.s, y: drag.v.y + (e.clientY - drag.y) / drag.v.s };
        this.moved = this.dirty = true; this.tip.hidden = true; return;
      }
      this.point(e);
    });
    const end = () => { drag = null; };
    el.addEventListener("pointerup", end); el.addEventListener("pointercancel", end);
    el.addEventListener("pointerleave", () => { this.tip.hidden = true; this.hover = null; });
    el.addEventListener("wheel", (e) => {
      e.preventDefault();
      const b = el.getBoundingClientRect(), px = e.clientX - b.left, py = e.clientY - b.top, [x, y] = this.world(px, py);
      const s = Math.max(0.12, Math.min(6, this.view.s * Math.exp(-e.deltaY * 0.0014)));
      this.view = { s, x: x - (px - this.w / 2) / s, y: y + (py - this.h / 2) / s };
      this.fly = null; this.moved = this.dirty = true;
    }, { passive: false });
  }
  point(e) {
    const b = this.canvas.getBoundingClientRect(), mx = e.clientX - b.left, my = e.clientY - b.top, hits = [];
    const near = (p, text, r = 14) => { const [x, y] = this.px(p[0], p[1]), d = Math.hypot(x - mx, y - my); if (d < r) hits.push({ d, at: [x, y], text }); };
    if (this.showPlan) {
      for (const l of this.lines) l.stopPts.forEach((p, i) => near(p, `<b>${l.name}, stop ${i + 1}</b><br>${Math.round(l.stop_minutes[i])} min to the platform, waiting included`));
      for (const d of this.docks) near(d.p, `<b>Scooter dock</b><br>${d.units} scooters, ${(d.ride_m / 1000).toFixed(1)} km ride`);
    }
    if (this.showOld) for (const l of this.old) l.stopPts.forEach((p) => near(p, `<b>${l.name}</b><br>${l.note}`));
    let hit = hits.sort((p, q) => p.d - q.d)[0];
    if (!hit && this.describe && this.b) {
      const [x, y] = this.world(mx, my);
      let best = null;
      for (const q of this.b) { const d = Math.hypot(q.x - x, q.y - y); if (q.people && d < 16 && (!best || d < best.d)) best = { d, q }; }
      if (best) hit = { at: null, text: this.describe(best.q) };
    }
    this.hover = hit && hit.at ? hit : null;
    this.tip.hidden = !hit;
    if (hit) {
      this.tip.innerHTML = hit.text;
      const w = this.tip.offsetWidth;
      this.tip.style.left = `${Math.min(this.w - w - 8, mx + 14)}px`; this.tip.style.top = `${Math.min(this.h - this.tip.offsetHeight - 8, my + 14)}px`;
    }
  }
}
