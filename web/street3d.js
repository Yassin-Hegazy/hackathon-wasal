// WASL street viewer: a small WebGL2 Gaussian-splat renderer (no library), for web/media/street3d/*.splat
// written by colab/street_depth/web_splat.py. World = road frame: x right of travel, y ahead, z up, metres.
"use strict";
(async function () {
  const DIR = "media/street3d/";
  const canvas = document.getElementById("c");
  const gl = canvas.getContext("webgl2", { antialias: false, premultipliedAlpha: true, alpha: true });
  const loadEl = document.getElementById("load");
  if (!gl) { loadEl.textContent = "This browser has no WebGL2."; return; }

  // ---------- data
  const [meta, base, today, concept] = await Promise.all([
    fetch(DIR + "meta.json").then(r => r.json()),
    ...["base", "today", "concept"].map(n => fetch(DIR + n + ".splat").then(r => r.ok ? r.arrayBuffer() : new ArrayBuffer(0))),
  ]);
  const path = meta.path, NP = path.length;
  const uEl = document.getElementById("u");
  uEl.max = NP - 1;

  function decode(buf) {
    const n = buf.byteLength / 32, f = new Float32Array(buf), u8 = new Uint8Array(buf);
    return { n, f, u8 };
  }
  const parts = { base: decode(base), today: decode(today), concept: decode(concept) };

  // pack one mode's splats into a texture (2 texels of RGBA32UI per splat) + a position array for sorting
  function build(names) {
    const n = names.reduce((s, k) => s + parts[k].n, 0);
    const W = 2048, H = Math.ceil((2 * n) / W);
    const tex = new Uint32Array(W * H * 4), texF = new Float32Array(tex.buffer);
    const pos = new Float32Array(3 * n);
    let j = 0;
    for (const k of names) {
      const { n: m, f, u8 } = parts[k];
      for (let i = 0; i < m; i++, j++) {
        const x = f[8 * i], y = f[8 * i + 1], z = f[8 * i + 2];
        pos[3 * j] = x; pos[3 * j + 1] = y; pos[3 * j + 2] = z;
        texF[8 * j] = x; texF[8 * j + 1] = y; texF[8 * j + 2] = z;
        const c = 32 * i + 24;
        tex[8 * j + 3] = u8[c] | (u8[c + 1] << 8) | (u8[c + 2] << 16) | (u8[c + 3] << 24);
        const sx = f[8 * i + 3], sy = f[8 * i + 4], sz = f[8 * i + 5];
        const qw = (u8[c + 4] - 128) / 128, qx = (u8[c + 5] - 128) / 128, qy = (u8[c + 6] - 128) / 128, qz = (u8[c + 7] - 128) / 128;
        const ql = Math.hypot(qw, qx, qy, qz) || 1;
        const w = qw / ql, a = qx / ql, b = qy / ql, d = qz / ql;
        // R (row-major) from w,x,y,z
        const R = [1 - 2 * (b * b + d * d), 2 * (a * b - w * d), 2 * (a * d + w * b),
                   2 * (a * b + w * d), 1 - 2 * (a * a + d * d), 2 * (b * d - w * a),
                   2 * (a * d - w * b), 2 * (b * d + w * a), 1 - 2 * (a * a + b * b)];
        const M = [R[0] * sx, R[1] * sy, R[2] * sz, R[3] * sx, R[4] * sy, R[5] * sz, R[6] * sx, R[7] * sy, R[8] * sz];
        const s = [M[0] * M[0] + M[1] * M[1] + M[2] * M[2], M[0] * M[3] + M[1] * M[4] + M[2] * M[5],
                   M[0] * M[6] + M[1] * M[7] + M[2] * M[8], M[3] * M[3] + M[4] * M[4] + M[5] * M[5],
                   M[3] * M[6] + M[4] * M[7] + M[5] * M[8], M[6] * M[6] + M[7] * M[7] + M[8] * M[8]];
        tex[8 * j + 4] = half2(s[0], s[1]); tex[8 * j + 5] = half2(s[2], s[3]); tex[8 * j + 6] = half2(s[4], s[5]);
      }
    }
    return { n, W, H, tex, pos };
  }
  const _f = new Float32Array(1), _i = new Int32Array(_f.buffer);
  function toHalf(v) {
    _f[0] = v; const x = _i[0];
    const sign = ((x >>> 31) << 15) & 0xffff, exp = ((x >> 23) & 0xff) - 127 + 15, frac = (x >> 13) & 0x3ff;
    if (exp <= 0) return sign; if (exp >= 31) return sign | 0x7bff;
    return sign | (exp << 10) | frac;
  }
  const half2 = (a, b) => ((toHalf(a) & 0xffff) | ((toHalf(b) & 0xffff) << 16)) >>> 0;

  const MODES = { today: build(["base", "today"]), prop: build(["base", "concept"]) };

  // ---------- GL
  const vs = `#version 300 es
precision highp float; precision highp int;
uniform highp usampler2D u_tex; uniform mat4 proj, view; uniform vec2 focal, viewport;
in vec2 position; in int index;
out vec4 vColor; out vec2 vPos;
void main () {
  uvec4 c = texelFetch(u_tex, ivec2((uint(index) & 0x3ffu) << 1, uint(index) >> 10), 0);
  vec4 cam = view * vec4(uintBitsToFloat(c.xyz), 1);
  vec4 p2 = proj * cam;
  float clip = 1.2 * p2.w;
  if (cam.z < 0.05 || p2.x < -clip || p2.x > clip || p2.y < -clip || p2.y > clip) { gl_Position = vec4(0, 0, 2, 1); return; }
  uvec4 cv = texelFetch(u_tex, ivec2(((uint(index) & 0x3ffu) << 1) | 1u, uint(index) >> 10), 0);
  vec2 a = unpackHalf2x16(cv.x), b = unpackHalf2x16(cv.y), d = unpackHalf2x16(cv.z);
  mat3 V = mat3(a.x, a.y, b.x, a.y, b.y, d.x, b.x, d.x, d.y);
  mat3 J = mat3(focal.x / cam.z, 0., -(focal.x * cam.x) / (cam.z * cam.z),
                0., -focal.y / cam.z, (focal.y * cam.y) / (cam.z * cam.z), 0., 0., 0.);
  mat3 T = transpose(mat3(view)) * J;
  mat3 c2 = transpose(T) * V * T;
  c2[0][0] += 0.3; c2[1][1] += 0.3;
  float mid = (c2[0][0] + c2[1][1]) / 2.0, rad = length(vec2((c2[0][0] - c2[1][1]) / 2.0, c2[0][1]));
  float l1 = mid + rad, l2 = mid - rad;
  if (l2 < 0.0) { gl_Position = vec4(0, 0, 2, 1); return; }
  vec2 dg = normalize(vec2(c2[0][1], l1 - c2[0][0]));
  vec2 major = min(3.0 * sqrt(l1), 1024.0) * dg, minor = min(3.0 * sqrt(l2), 1024.0) * vec2(dg.y, -dg.x);
  vColor = vec4(float(c.w & 0xffu), float((c.w >> 8) & 0xffu), float((c.w >> 16) & 0xffu), float((c.w >> 24) & 0xffu)) / 255.0;
  vPos = position * 3.0;
  vec2 ctr = p2.xy / p2.w;
  gl_Position = vec4(ctr + position.x * major / viewport * 2.0 + position.y * minor / viewport * 2.0, p2.z / p2.w, 1);
}`;
  const fs = `#version 300 es
precision highp float;
in vec4 vColor; in vec2 vPos; out vec4 o;
void main () {
  float r = dot(vPos, vPos);
  if (r > 9.0) discard;
  float al = min(0.99, exp(-0.5 * r) * vColor.a);
  if (al < 1.0 / 255.0) discard;
  o = vec4(vColor.rgb * al, al);
}`;
  function sh(type, src) {
    const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  }
  const prog = gl.createProgram();
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
  gl.useProgram(prog);
  gl.disable(gl.DEPTH_TEST);
  gl.enable(gl.BLEND);
  gl.blendFuncSeparate(gl.ONE_MINUS_DST_ALPHA, gl.ONE, gl.ONE_MINUS_DST_ALPHA, gl.ONE);
  gl.blendEquationSeparate(gl.FUNC_ADD, gl.FUNC_ADD);
  const U = n => gl.getUniformLocation(prog, n);
  const vbuf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, vbuf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, 1, 1, -1, 1]), gl.STATIC_DRAW);
  const aPos = gl.getAttribLocation(prog, "position");
  gl.enableVertexAttribArray(aPos); gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);
  const ibuf = gl.createBuffer();
  const aIdx = gl.getAttribLocation(prog, "index");
  gl.bindBuffer(gl.ARRAY_BUFFER, ibuf);
  gl.enableVertexAttribArray(aIdx); gl.vertexAttribIPointer(aIdx, 1, gl.INT, 0, 0); gl.vertexAttribDivisor(aIdx, 1);
  const texs = {};
  for (const [k, m] of Object.entries(MODES)) {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32UI, m.W, m.H, 0, gl.RGBA_INTEGER, gl.UNSIGNED_INT, m.tex);
    texs[k] = t;
  }

  // ---------- camera: position C, yaw (0 = looking +y), pitch (deg, + = up)
  const cam = { C: [0, -30, 1.44], yaw: 0, pitch: 0, fov: 62 };
  function basis() {
    const y = cam.yaw * Math.PI / 180, p = cam.pitch * Math.PI / 180;
    const f = [Math.sin(y) * Math.cos(p), Math.cos(y) * Math.cos(p), Math.sin(p)];
    const r = [Math.cos(y), -Math.sin(y), 0];
    const dn = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]].map(v => v);
    // down = f x r  (so that right = down x forward)
    const d = [f[1] * r[2] - f[2] * r[1], f[2] * r[0] - f[0] * r[2], f[0] * r[1] - f[1] * r[0]];
    return { f, r, d: d || dn };
  }
  let W = 1, H = 1, fx = 1;
  function viewMat() {
    const { f, r, d } = basis(), C = cam.C;
    const t = v => -(v[0] * C[0] + v[1] * C[1] + v[2] * C[2]);
    return [r[0], d[0], f[0], 0, r[1], d[1], f[1], 0, r[2], d[2], f[2], 0, t(r), t(d), t(f), 1];
  }
  function projMat() {
    const zn = 0.1, zf = 400;
    return [2 * fx / W, 0, 0, 0, 0, -2 * fx / H, 0, 0, 0, 0, zf / (zf - zn), 1, 0, 0, -(zf * zn) / (zf - zn), 0];
  }
  function project(p) {
    const v = viewMat();
    const x = v[0] * p[0] + v[4] * p[1] + v[8] * p[2] + v[12], y = v[1] * p[0] + v[5] * p[1] + v[9] * p[2] + v[13],
      z = v[2] * p[0] + v[6] * p[1] + v[10] * p[2] + v[14];
    if (z < 0.2) return null;
    return [W / 2 + fx * x / z, H / 2 + fx * y / z, z];
  }
  function resize() {
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    W = canvas.clientWidth; H = canvas.clientHeight;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    fx = (H / 2) / Math.tan(cam.fov * Math.PI / 360);
    dirty = true;
  }

  // ---------- sorting (front to back, 16-bit counting sort on view depth)
  let mode = "today", order = null, lastSortKey = "", dirty = true;
  function sort() {
    const m = MODES[mode], v = viewMat(), n = m.n, pos = m.pos;
    const depth = new Float32Array(n);
    let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < n; i++) {
      const z = v[2] * pos[3 * i] + v[6] * pos[3 * i + 1] + v[10] * pos[3 * i + 2];
      depth[i] = z; if (z < lo) lo = z; if (z > hi) hi = z;
    }
    const B = 65536, k = (B - 1) / Math.max(1e-6, hi - lo), cnt = new Uint32Array(B), key = new Uint16Array(n);
    for (let i = 0; i < n; i++) { const q = ((depth[i] - lo) * k) | 0; key[i] = q; cnt[q]++; }
    for (let i = 1; i < B; i++) cnt[i] += cnt[i - 1];
    const out = new Int32Array(n);
    for (let i = n - 1; i >= 0; i--) out[--cnt[key[i]]] = i;
    order = out;
    gl.bindBuffer(gl.ARRAY_BUFFER, ibuf); gl.bufferData(gl.ARRAY_BUFFER, out, gl.DYNAMIC_DRAW);
  }

  // ---------- frame
  const labelsEl = document.getElementById("labels"), measEl = document.getElementById("meas");
  function draw() {
    const key = mode + cam.C.map(v => v.toFixed(2)).join() + cam.yaw.toFixed(1) + cam.pitch.toFixed(1);
    if (key !== lastSortKey) { sort(); lastSortKey = key; dirty = true; }
    if (!dirty) return;
    dirty = false;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, texs[mode]);
    gl.uniform1i(U("u_tex"), 0);
    gl.uniformMatrix4fv(U("proj"), false, projMat());
    gl.uniformMatrix4fv(U("view"), false, viewMat());
    gl.uniform2f(U("focal"), fx, fx);
    gl.uniform2f(U("viewport"), W, H);
    gl.drawArraysInstanced(gl.TRIANGLE_FAN, 0, 4, MODES[mode].n);
    // labels
    labelsEl.innerHTML = "";
    if (mode === "prop") for (const L of meta.labels) {
      const s = project(L.p);
      if (!s || s[0] < 0 || s[0] > W || s[1] < 20 || s[1] > H - 60 || s[2] > 80) continue;
      const d = document.createElement("div"); d.className = "lab";
      d.style.left = s[0] + "px"; d.style.top = s[1] + "px";
      d.innerHTML = `${L.t}<small>${L.s}</small>`; labelsEl.appendChild(d);
    }
    drawMeasure();
  }
  function loop() { draw(); requestAnimationFrame(loop); }

  // ---------- path poses
  function pathPose(u, lift = 0, pitch = 0) {
    u = Math.max(0, Math.min(NP - 1, u));
    const i = Math.floor(u), j = Math.min(i + 1, NP - 1), t = u - i, a = path[i], b = path[j];
    const p = a.p.map((v, k) => v * (1 - t) + b.p[k] * t), f = a.f.map((v, k) => v * (1 - t) + b.f[k] * t);
    cam.C = [p[0], p[1], p[2] + lift];
    cam.yaw = Math.atan2(f[0], f[1]) * 180 / Math.PI;
    cam.pitch = Math.asin(Math.max(-1, Math.min(1, f[2] / Math.hypot(...f)))) * 180 / Math.PI - pitch;
    dirty = true;
  }
  const uc = meta.u_cross;
  const CH = {
    today: () => { setMode("today"); pathPose(uc - 16, 0, 0); },
    gap: () => { setMode("today"); pathPose(uc - 10, 3.0, 12); },
    prop: () => { setMode("prop"); pathPose(uc - 9, 2.2, 10); },
    lane: () => { setMode("prop"); cam.C = [2.0, -34, 3.2]; cam.yaw = 4; cam.pitch = -12; dirty = true; },
    top: () => { setMode("prop"); cam.C = [-1, -21, 8]; cam.yaw = 0; cam.pitch = -24; dirty = true; },
  };
  document.querySelectorAll(".ch").forEach(el => el.addEventListener("click", () => {
    document.querySelectorAll(".ch").forEach(e => e.classList.toggle("on", e === el));
    stopDrive(); CH[el.dataset.ch]();
    if (el.dataset.ch === "top") setMeasure(true);
  }));

  // ---------- mode
  const tag = document.getElementById("tag"), bT = document.getElementById("b-today"), bP = document.getElementById("b-prop");
  function setMode(m) {
    mode = m; dirty = true; lastSortKey = "";
    bT.classList.toggle("on", m === "today"); bP.classList.toggle("on", m === "prop");
    tag.className = "tag" + (m === "prop" ? " prop" : "");
    tag.innerHTML = m === "prop" ? "Proposed Civil Concept · 3D mock-up<small>Crossing, refuge, HAWK signals, scooter lane added as Gaussians</small>"
      : "Today<small>Reconstructed from a public dashcam video</small>";
  }
  bT.onclick = () => { stopFlip(); setMode("today"); };
  bP.onclick = () => { stopFlip(); setMode("prop"); };
  let flipT = null; const bF = document.getElementById("b-flip");
  function stopFlip() { clearInterval(flipT); flipT = null; bF.classList.remove("on"); }
  bF.onclick = () => {
    if (flipT) return stopFlip();
    bF.classList.add("on"); flipT = setInterval(() => setMode(mode === "prop" ? "today" : "prop"), 1500);
  };

  // ---------- drive
  let driveT = null; const bD = document.getElementById("b-drive");
  function stopDrive() { cancelAnimationFrame(driveT); driveT = null; bD.classList.remove("on"); }
  bD.onclick = () => {
    if (driveT) return stopDrive();
    bD.classList.add("on");
    let u = +uEl.value; if (u >= NP - 2) u = 0;
    const step = () => { u += 0.06; uEl.value = u; pathPose(u, 0.4, 2); if (u < NP - 1) driveT = requestAnimationFrame(step); else stopDrive(); };
    step();
  };
  uEl.oninput = () => { stopDrive(); pathPose(+uEl.value, 0.4, 2); };

  // ---------- mouse / keys
  let drag = null;
  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("pointerdown", e => {
    if (measuring && e.button === 0) return measureClick(e);
    drag = { x: e.clientX, y: e.clientY, pan: e.button === 2 || e.shiftKey }; canvas.setPointerCapture(e.pointerId); stopDrive();
  });
  canvas.addEventListener("pointermove", e => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY;
    if (drag.pan) {
      const { r } = basis(), s = 0.03 * Math.max(1, cam.C[2] / 2);
      cam.C[0] -= r[0] * dx * s; cam.C[1] -= r[1] * dx * s; cam.C[2] = Math.max(0.3, cam.C[2] + dy * s);
    } else { cam.yaw += dx * 0.2; cam.pitch = Math.max(-89, Math.min(89, cam.pitch - dy * 0.2)); }
    dirty = true;
  });
  canvas.addEventListener("pointerup", () => { drag = null; });
  canvas.addEventListener("wheel", e => {
    e.preventDefault(); stopDrive();
    const { f } = basis(), s = -e.deltaY * 0.01 * Math.max(1, Math.abs(cam.C[2]) / 3);
    cam.C = cam.C.map((v, k) => v + f[k] * s); cam.C[2] = Math.max(0.3, cam.C[2]); dirty = true;
  }, { passive: false });
  const keys = new Set();
  addEventListener("keydown", e => { if (!e.target.closest("input")) keys.add(e.key.toLowerCase()); });
  addEventListener("keyup", e => keys.delete(e.key.toLowerCase()));
  setInterval(() => {
    if (!keys.size) return;
    const y = cam.yaw * Math.PI / 180, f = [Math.sin(y), Math.cos(y)], r = [Math.cos(y), -Math.sin(y)], s = keys.has("shift") ? 0.9 : 0.3;
    if (keys.has("w")) { cam.C[0] += f[0] * s; cam.C[1] += f[1] * s; }
    if (keys.has("s")) { cam.C[0] -= f[0] * s; cam.C[1] -= f[1] * s; }
    if (keys.has("d")) { cam.C[0] += r[0] * s; cam.C[1] += r[1] * s; }
    if (keys.has("a")) { cam.C[0] -= r[0] * s; cam.C[1] -= r[1] * s; }
    if (keys.has("q")) cam.C[2] += s; if (keys.has("e")) cam.C[2] = Math.max(0.3, cam.C[2] - s);
    dirty = true;
  }, 30);

  // ---------- measure on the road plane (z = 0)
  let measuring = false, pts = [];
  const bM = document.getElementById("b-meas"), mOut = document.getElementById("m-out");
  function setMeasure(on) { measuring = on; pts = []; bM.classList.toggle("on", on); mOut.textContent = on ? "click two points on the road" : ""; dirty = true; }
  bM.onclick = () => setMeasure(!measuring);
  function measureClick(e) {
    const rect = canvas.getBoundingClientRect(), px = e.clientX - rect.left, py = e.clientY - rect.top;
    const { f, r, d } = basis();
    const dir = [0, 1, 2].map(k => f[k] + r[k] * (px - W / 2) / fx + d[k] * (py - H / 2) / fx);
    if (dir[2] >= -1e-4) return;
    const t = -cam.C[2] / dir[2];
    const p = [cam.C[0] + dir[0] * t, cam.C[1] + dir[1] * t, 0];
    pts = pts.length >= 2 ? [p] : [...pts, p];
    if (pts.length === 2) mOut.textContent = `${Math.hypot(pts[0][0] - pts[1][0], pts[0][1] - pts[1][1]).toFixed(1)} m on the road (±10%)`;
    else mOut.textContent = "now the second point";
    dirty = true;
  }
  function drawMeasure() {
    measEl.setAttribute("width", W); measEl.setAttribute("height", H);
    const s = pts.map(project).filter(Boolean);
    let h = s.map(q => `<circle cx="${q[0]}" cy="${q[1]}" r="5" fill="#f2b705" stroke="#16202a" stroke-width="1.5"/>`).join("");
    if (s.length === 2) h = `<line x1="${s[0][0]}" y1="${s[0][1]}" x2="${s[1][0]}" y2="${s[1][1]}" stroke="#f2b705" stroke-width="3"/>` + h;
    measEl.innerHTML = h;
  }

  // ---------- go
  addEventListener("resize", resize);
  resize();
  CH.today();
  uEl.value = uc - 16;
  loadEl.remove();
  loop();
  window.__street3d = { cam, setMode, pathPose, meta, counts: { today: MODES.today.n, prop: MODES.prop.n } };
})().catch(e => { document.getElementById("load").textContent = "Could not load the 3D street: " + e.message; console.error(e); });
