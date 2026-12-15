// The whole monorail line: homes as a density picture, the track, and what the same money does at each scanned station.
import { COLOR } from "./map.js?v=5";

const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);

export class LineMap {
  constructor(canvas, tip, data, pick) {
    Object.assign(this, { canvas, tip, data, pick });
    this.ctx = canvas.getContext("2d");
    this.img = new Image(); this.img.onload = () => { this.dirty = true; }; this.img.src = data.density.src;
    this.max = Math.max(...data.stations.map((s) => s.riders));
    this.view = { x: 0, y: 0, s: 0.03 }; this.born = 0;
    canvas.addEventListener("pointermove", (e) => this.point(e));
    canvas.addEventListener("pointerleave", () => { this.tip.hidden = true; this.over = null; });
    canvas.addEventListener("click", () => { if (this.over) this.pick(this.over.slug); });
    new ResizeObserver(() => this.resize()).observe(canvas);
    requestAnimationFrame((t) => this.frame(t));
  }
  resize() {
    const r = Math.min(devicePixelRatio || 1, 2), w = this.canvas.clientWidth, h = this.canvas.clientHeight;
    if (!w || !h) return;
    this.canvas.width = w * r; this.canvas.height = h * r;
    this.dirty = true;
    const first = !this.w; Object.assign(this, { r, w, h });
    if (first || !this.focused) this.view = this.home(true);
  }
  fit([x0, y0, x1, y1], b = 60, below = 0) {
    const s = Math.min((this.w - 2 * b) / (x1 - x0), (this.h - 2 * b - below) / (y1 - y0));
    return { s, x: (x0 + x1) / 2, y: (y0 + y1) / 2 - below / 2 / s };
  }
  home(only) {
    const st = this.data.stations, x = st.map((s) => s.x), y = st.map((s) => s.y);
    const v = this.fit([Math.min(...x) - 1100, Math.min(...y) - 1500, Math.max(...x) + 1100, Math.max(...y) + 1900], 40,
      document.body.classList.contains("telling") ? 150 : 0);
    if (only) return v;
    this.focused = null; this.born = performance.now(); this.go(v);
  }
  focus(slug) {
    const s = this.data.stations.find((q) => q.slug === slug); this.focused = slug;
    this.go(this.fit([s.x - 1700, s.y - 1500, s.x + 1700, s.y + 1500]));
  }
  go(v) { if (REDUCED) this.view = v; else this.fly = { a: { ...this.view }, b: v, t0: performance.now() }; }
  px(x, y) { const v = this.view; return [(x - v.x) * v.s + this.w / 2, (v.y - y) * v.s + this.h / 2]; }
  radius(s) { return Math.max(7, 44 * Math.sqrt(s.riders / this.max)) * Math.min(1.15, Math.max(0.55, this.w / 1250)); }

  frame(t) {
    requestAnimationFrame((u) => this.frame(u));
    if (!this.w || this.canvas.offsetParent === null) return;
    if (!this.dirty && !this.fly && this.lastHover === this.over && this.settled) return;
    this.settled = REDUCED || t >= this.born + this.data.stations.length * 120 + 500;
    this.dirty = false;
    this.lastHover = this.over;
    const c = this.ctx;
    if (this.fly) {
      const k = Math.min(1, (t - this.fly.t0) / 1100), e = ease(k), { a, b } = this.fly;
      this.view = { s: a.s * (b.s / a.s) ** e, x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e };
      if (k === 1) this.fly = null;
    }
    c.setTransform(this.r, 0, 0, this.r, 0, 0);
    c.fillStyle = COLOR.ground; c.fillRect(0, 0, this.w, this.h);
    const d = this.data.density, [ix, iy] = this.px(d.x0, d.y1), s = this.view.s;
    if (this.img.complete && this.img.naturalWidth) c.drawImage(this.img, ix, iy, (d.x1 - d.x0) * s, (d.y1 - d.y0) * s);
    c.lineCap = c.lineJoin = "round";
    for (const [w, col] of [[9, "#fff"], [4, COLOR.track]]) {
      c.beginPath(); for (const l of this.data.track) l.forEach((p, i) => { const [x, y] = this.px(p[0], p[1]); i ? c.lineTo(x, y) : c.moveTo(x, y); });
      c.lineWidth = w; c.strokeStyle = col; c.stroke();
    }
    for (const o of this.data.others) { const [x, y] = this.px(o.x, o.y); c.beginPath(); c.arc(x, y, 5, 0, 7); c.fillStyle = "#fff"; c.fill(); c.lineWidth = 2; c.strokeStyle = COLOR.track; c.stroke(); }
    const close = this.view.s > 0.12;
    if (close) for (const q of this.data.stations) this.plan(c, q);
    this.data.stations.forEach((q, i) => {
      const [x, y] = this.px(q.x, q.y), k = REDUCED ? 1 : Math.max(0, Math.min(1, (t - this.born - 120 * i) / 500)), r = close ? 9 : this.radius(q) * (1 - (1 - k) ** 3);
      const mine = q.slug === "narges", on = this.over === q || this.focused === q.slug;
      c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = mine ? "rgba(0,144,158,.86)" : "rgba(84,120,127,.80)"; c.fill();
      c.lineWidth = on ? 4 : 2; c.strokeStyle = on ? COLOR.ink : "#fff"; c.stroke();
      if (!close && r > 19 && k > 0.8) { c.fillStyle = "#fff"; c.font = "700 16px 'Segoe UI', system-ui"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(`+${Math.round(q.riders).toLocaleString("en-US")}`, x, y); }
    });
    this.labels(c, close);
  }
  plan(c, q) {
    for (const [w, col] of [[7, "#fff"], [3.5, COLOR.plan]]) for (const l of q.paths) {
      c.beginPath(); l.forEach((p, i) => { const [x, y] = this.px(p[0], p[1]); i ? c.lineTo(x, y) : c.moveTo(x, y); }); c.lineWidth = w; c.strokeStyle = col; c.stroke();
    }
    for (const p of q.dockPts) { const [x, y] = this.px(p[0], p[1]); c.beginPath(); c.arc(x, y, 6, 0, 7); c.fillStyle = "#fff"; c.fill(); c.beginPath(); c.arc(x, y, 4.5, 0, 7); c.fillStyle = COLOR.scooter; c.fill(); }
  }
  /** Names go above or below their circle, whichever is free; a name that fits nowhere waits for the pointer. */
  labels(c, close) {
    c.font = "600 15px 'Segoe UI', system-ui"; c.textAlign = "center"; c.textBaseline = "middle";
    const taken = this.data.stations.map((q) => { const [x, y] = this.px(q.x, q.y), r = close ? 9 : this.radius(q); return [x - r, y - r, x + r, y + r]; });
    const clash = (a) => taken.some((b) => a[0] < b[2] && a[2] > b[0] && a[1] < b[3] && a[3] > b[1]);
    for (const q of this.data.stations) {
      const [x, y] = this.px(q.x, q.y), r = close ? 9 : this.radius(q), w = c.measureText(q.name).width + 12;
      const side = r + w / 2 + 5;
      for (const [cx, cy] of [[x, y + r + 14], [x, y - r - 14], [x + side, y], [x - side, y], [x + side, y - 18], [x + side, y + 18], [x, y + r + 34], [x, y - r - 34]]) {
        const box = [cx - w / 2, cy - 10, cx + w / 2, cy + 10];
        if (clash(box) || box[0] < 4 || box[2] > this.w - 4) continue;
        taken.push(box);
        c.fillStyle = "rgba(255,253,249,.88)"; c.beginPath(); c.roundRect(box[0], box[1], w, 20, 5); c.fill();
        c.fillStyle = COLOR.ink; c.fillText(q.name, cx, cy + 1);
        break;
      }
    }
  }
  point(e) {
    const b = this.canvas.getBoundingClientRect(), mx = e.clientX - b.left, my = e.clientY - b.top;
    this.over = this.data.stations.find((q) => { const [x, y] = this.px(q.x, q.y); return Math.hypot(x - mx, y - my) < this.radius(q) + 4; }) || null;
    this.canvas.style.cursor = this.over ? "pointer" : "default"; this.tip.hidden = !this.over;
    if (!this.over) return;
    this.tip.innerHTML = `<b>${this.over.name}</b><br>+${Math.round(this.over.riders).toLocaleString("en-US")} riders a day for EGP 5M<br>${this.over.commuters.toLocaleString("en-US")} commuters nearby`;
    this.tip.style.left = `${Math.min(this.w - 270, mx + 14)}px`; this.tip.style.top = `${my + 14}px`;
  }
}
