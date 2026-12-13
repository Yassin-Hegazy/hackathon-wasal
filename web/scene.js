// WASL 3D: Narges catchment (GBA buildings, satellite ground, monorail) + South 90th as a georeferenced Gaussian splat.
// Data: web/media/scene/* from colab/street_depth/street_scene.py; WASL numbers from web/data/*.json.
// World = metres east / north of the station point (UTM 36N); three.js: x = east, y = up, z = -north.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { mergeGeometries, mergeVertices } from "three/addons/utils/BufferGeometryUtils.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { GTAOPass } from "three/addons/postprocessing/GTAOPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

const DIR = "media/scene/";
const QS = new URLSearchParams(location.search);
const EMBED = QS.has("embed");
if (EMBED) document.body.classList.add("embed");
const $ = (id) => document.getElementById(id);
const v3 = (e, n, z = 0) => new THREE.Vector3(e, z, -n);

// ---------- UTM 36N (WGS84) forward, for lon/lat overlays
function utm36(lon, lat) {
  const a = 6378137, f = 1 / 298.257223563, k0 = 0.9996, e2 = f * (2 - f), ep2 = e2 / (1 - e2), D = Math.PI / 180;
  const p = lat * D, l = (lon - 33) * D, s = Math.sin(p), c = Math.cos(p), t = Math.tan(p);
  const N = a / Math.sqrt(1 - e2 * s * s), T = t * t, C = ep2 * c * c, A = c * l;
  const M = a * ((1 - e2 / 4 - 3 * e2 * e2 / 64 - 5 * e2 ** 3 / 256) * p - (3 * e2 / 8 + 3 * e2 * e2 / 32 + 45 * e2 ** 3 / 1024) * Math.sin(2 * p)
    + (15 * e2 * e2 / 256 + 45 * e2 ** 3 / 1024) * Math.sin(4 * p) - (35 * e2 ** 3 / 3072) * Math.sin(6 * p));
  const x = k0 * N * (A + (1 - T + C) * A ** 3 / 6 + (5 - 18 * T + T * T + 72 * C - 58 * ep2) * A ** 5 / 120) + 500000;
  const y = k0 * (M + N * t * (A * A / 2 + (5 - T + 9 * C + 4 * C * C) * A ** 4 / 24 + (61 - 58 * T + T * T + 600 * C - 330 * ep2) * A ** 6 / 720));
  return [x, y];
}

const getJSON = (p) => fetch(p).then((r) => (r.ok ? r.json() : null)).catch(() => null);
const getBin = (p) => fetch(p).then((r) => (r.ok ? r.arrayBuffer() : new ArrayBuffer(0)));
const [S, BLD, MONORAIL, TR, hubData, accessData, streetBuf, conceptBuf, todayBuf] = await Promise.all([
  getJSON(DIR + "scene.json"), getJSON(DIR + "buildings.json"), getJSON("data/wasl_results.json"),
  getJSON("data/transit_scenario.json"), getJSON("data/wasl_hub.json"), getJSON("data/catchment.json"),
  getBin(DIR + "street.splat"), getBin(DIR + "concept.splat"), getBin(DIR + "today.splat"),
]);
if (!S || !BLD) {
  $("load").textContent = "The packaged 3D scene could not be loaded.";
  throw new Error("Missing 3D scene data");
}
const HUB = hubData?.meta.generated_at === MONORAIL?.meta.generated_at ? hubData : null;
const ACCESS = accessData?.generated_at === MONORAIL?.meta.generated_at && accessData?.scene_rows.length === BLD.length
  ? accessData : null;
let scenario = QS.get("scenario") === "hub" && HUB ? "hub" : "monorail";
let R = scenario === "hub" ? HUB : MONORAIL;
const [E0, N0] = S.origin_utm36n;
const geo = (lon, lat) => { const [x, y] = utm36(lon, lat); return [x - E0, y - N0]; };

// ---------- renderer, scene, camera
const canvas = $("c");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, logarithmicDepthBuffer: false });
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const scene = new THREE.Scene();
const SKY = new THREE.Color("#cfdde8");
const SKY_TOP = new THREE.Color("#7fa7d2");
scene.background = SKY;
scene.fog = new THREE.Fog(SKY, 900, 3200);
const camera = new THREE.PerspectiveCamera(50, 1, 0.3, 6000);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true; controls.dampingFactor = 0.08; controls.maxPolarAngle = Math.PI * 0.495;
controls.screenSpacePanning = false;

// sky dome
{
  const g = new THREE.SphereGeometry(5000, 32, 16);
  const m = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { top: { value: SKY_TOP }, bot: { value: SKY } },
    vertexShader: "varying vec3 vp; void main(){ vp = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.); }",
    fragmentShader: `uniform vec3 top, bot; varying vec3 vp;
      void main(){ float h = clamp(normalize(vp).y * 2.2, 0., 1.); gl_FragColor = vec4(mix(bot, top, h), 1.);
      #include <colorspace_fragment>
      }`,
  });
  const sky = new THREE.Mesh(g, m); sky.renderOrder = -10; scene.add(sky);
}
const ambient = new THREE.HemisphereLight("#eaf2fb", "#b8ab95", 1.6);
scene.add(ambient);
const sun = new THREE.DirectionalLight("#fff4e0", 2.4);
sun.castShadow = true;
sun.shadow.mapSize.set(4096, 4096);
Object.assign(sun.shadow.camera, { left: -450, right: 450, top: 450, bottom: -450, near: 10, far: 6500 });
sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.6;
scene.add(sun, sun.target);
const sunTrack = ACCESS?.solar || Object.entries(MONORAIL?.shadows?.times || {}).map(([time, sun]) =>
  [time, sun.azimuth_deg, sun.elevation_deg]);
const swatches = ["#738eaf", "#183651", "#d9e8f3", "#70a7d6", "#e2b49e", "#617090"].map(c => new THREE.Color(c));
const minuteOfDay = (time) => {
  const [hour, minute] = time.split(":").map(Number);
  return hour * 60 + minute;
};
let sunSample = ["13:30", 219.9, 79.1], activeTime = 1, shadowHalfWidth = 450;
function setSun(index) {
  if (!sunTrack[index]) return;
  sunSample = sunTrack[index];
  const [time, , elevation] = sunSample;
  $("scene-sun").value = index;
  $("scene-sun").setAttribute("aria-valuetext", time);
  $("scene-time").value = time;
  const light = THREE.MathUtils.smoothstep(elevation, -6, 24);
  const dusk = THREE.MathUtils.smoothstep(elevation, -6, 3) * (1 - light);
  SKY.copy(swatches[0]).lerp(swatches[2], light).lerp(swatches[4], dusk);
  SKY_TOP.copy(swatches[1]).lerp(swatches[3], light).lerp(swatches[5], dusk);
  scene.fog.color.copy(SKY);
  sun.color.set(elevation > 18 ? "#fff2de" : "#ffc38f");
  sun.intensity = elevation > 0 ? 1.8 + light * 0.7 : 0;
  ambient.intensity = 0.55 + light * 1.05;
  ambient.color.set("#3f5277").lerp(new THREE.Color("#eaf2fb"), light);
  ambient.groundColor.set("#2b2a33").lerp(new THREE.Color("#b8ab95"), light);
  BUILDING_U.uNight.value = 1 - light;
  scene.fog.near = 900 + 1600 * (1 - light); scene.fog.far = 3200 + 3800 * (1 - light);   // clear evening air
  if (ACCESS) {
    const minute = minuteOfDay(time);
    activeTime = ACCESS.times.reduce((closest, sample, i) =>
      Math.abs(minuteOfDay(sample) - minute) < Math.abs(minuteOfDay(ACCESS.times[closest]) - minute) ? i : closest, 0);
  }
}
function placeSun(target, wide) {
  const az = THREE.MathUtils.degToRad(sunSample[1]), el = THREE.MathUtils.degToRad(sunSample[2]), d = 2800;
  const halfWidth = wide ? 1750 : 450;
  if (halfWidth !== shadowHalfWidth) {
    shadowHalfWidth = halfWidth;
    Object.assign(sun.shadow.camera, { left: -halfWidth, right: halfWidth, top: halfWidth, bottom: -halfWidth });
    sun.shadow.camera.updateProjectionMatrix();
  }
  sun.position.set(target.x + d * Math.cos(el) * Math.sin(az), target.y + d * Math.sin(el), target.z - d * Math.cos(el) * Math.cos(az));
  sun.target.position.copy(target);
}

// ---------- ground: wide satellite + near ground (satellite with the road fused from the video)
const texLoader = new THREE.TextureLoader();
function groundPlane(g, y, order) {
  const t = texLoader.load(DIR + g.file + "?v=3"); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy();
  const w = g.east - g.west, h = g.north - g.south;
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshLambertMaterial({ map: t, polygonOffset: true, polygonOffsetFactor: order, polygonOffsetUnits: 4 * order }));
  m.rotation.x = -Math.PI / 2; m.position.set((g.west + g.east) / 2, y, -(g.south + g.north) / 2);
  m.receiveShadow = true; scene.add(m); return t;
}
const TEX_FAR = groundPlane(S.ground_far, -0.12, 2);   // pushed back in depth: whatever is drawn on the ground wins
const TEX_NEAR = groundPlane(S.ground_near, -0.04, 1);
const bounds = (g) => new THREE.Vector4(g.west, g.south, g.east, g.north);

// ---------- road proxy: the splat's road surface smears, so the eastbound carriageway, the median kerb and the footway
// are drawn along the drive at the measured width (concept3d.py: kerb to kerb x -8.6..+6.6 in splat units = 19 m)
function canvasTex(w, h, draw, repeat = true) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy();
  if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
}
function speckle(g, w, h, n, base, spread, size) {
  for (let i = 0; i < n; i++) {
    const v = base + (Math.random() - 0.5) * spread; g.fillStyle = `rgba(${v},${v},${v + 2},${0.25 + Math.random() * 0.35})`;
    g.fillRect(Math.random() * w, Math.random() * h, size * (0.5 + Math.random()), size * (0.5 + Math.random()));
  }
}
const ROAD = (() => {
  const sc = (S.fit && S.fit.scale) || 1.25, xl = -8.6 * sc, xr = 6.6 * sc, W = xr - xl, nL = 5, TILE = 24;
  const tex = canvasTex(1024, 1024, (g, w, h) => {
    g.fillStyle = "#4f5357"; g.fillRect(0, 0, w, h);
    speckle(g, w, h, 26000, 84, 60, 2.2);
    const mx = (m) => (m / W) * w, my = (m) => (m / TILE) * h;
    for (let k = 0; k < nL; k++) {                             // wheel tracks: a little darker and smoother
      const c = (k + 0.5) * W / nL;
      for (const o of [-0.9, 0.9]) { g.fillStyle = "rgba(30,32,35,0.07)"; g.fillRect(mx(c + o - 0.35), 0, mx(0.7), h); }
    }
    g.fillStyle = "rgba(236,236,228,0.92)";
    g.fillRect(mx(0.25), 0, mx(0.18), h); g.fillRect(mx(W - 0.43), 0, mx(0.18), h);   // edge lines
    for (let k = 1; k < nL; k++) {                                                    // lane dashes, 4 m on, 8 m off
      const x = mx(k * W / nL - 0.075);
      for (const y0 of [0, 12]) g.fillRect(x, my(y0), mx(0.15), my(4));
    }
  });
  const pave = canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = "#b9b2a4"; g.fillRect(0, 0, w, h); speckle(g, w, h, 2500, 175, 40, 2);
    g.strokeStyle = "rgba(110,104,95,0.55)"; g.lineWidth = 2;
    for (let i = 0; i <= 4; i++) { g.beginPath(); g.moveTo(0, i * h / 4); g.lineTo(w, i * h / 4); g.stroke(); g.beginPath(); g.moveTo(i * w / 4, 0); g.lineTo(i * w / 4, h); g.stroke(); }
  });
  const kerbTex = canvasTex(32, 256, (g, w, h) => {                // black/white painted kerb, 0.5 m blocks
    for (let i = 0; i < 8; i++) { g.fillStyle = i % 2 ? "#efefe9" : "#2b2d30"; g.fillRect(0, i * h / 8, w, h / 8); }
  });
  // smoothed drive line, extended 40 m at both ends
  const raw = S.path.map((p) => [p[0], p[1]]), n = raw.length, sm = [];
  for (let i = 0; i < n; i++) {
    let a = 0, b = 0, c = 0; for (let j = Math.max(0, i - 5); j <= Math.min(n - 1, i + 5); j++) { a += raw[j][0]; b += raw[j][1]; c++; }
    sm.push([a / c, b / c]);
  }
  const ext = (p, q, d) => { const L = Math.hypot(q[0] - p[0], q[1] - p[1]); return [p[0] + (p[0] - q[0]) / L * d, p[1] + (p[1] - q[1]) / L * d]; };
  const line = [ext(sm[0], sm[6], 40), ext(sm[0], sm[6], 20), ...sm, ext(sm[n - 1], sm[n - 7], 20), ext(sm[n - 1], sm[n - 7], 40)];
  const fr = line.map((_, i) => { const a = line[Math.max(0, i - 2)], b = line[Math.min(line.length - 1, i + 2)]; const L = Math.hypot(b[0] - a[0], b[1] - a[1]); return [(b[0] - a[0]) / L, (b[1] - a[1]) / L]; });
  const sdist = [0]; for (let i = 1; i < line.length; i++) sdist.push(sdist[i - 1] + Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]));
  // strip between cross-section points (xa, ya) and (xb, yb); x = metres right of the drive line
  function strip(xa, ya, xb, yb, mat, along, order) {
    const pos = [], uv = [], idx = [];
    line.forEach((p, i) => {
      const r = [fr[i][1], -fr[i][0]];
      for (const [x, y, u] of [[xa, ya, 0], [xb, yb, 1]]) { pos.push(...v3(p[0] + r[0] * x, p[1] + r[1] * x, y).toArray()); uv.push(u, sdist[i] / along); }
      if (i) { const k = 2 * i; idx.push(k - 2, k, k - 1, k - 1, k, k + 1); }
    });
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx); g.computeVertexNormals();
    const m = new THREE.Mesh(g, mat); m.receiveShadow = true; m.renderOrder = order || 0; scene.add(m); return m;
  }
  const lam = (map, rep, extra = {}) => { const t = map.clone(); t.needsUpdate = true; t.repeat.set(...rep); return new THREE.MeshStandardMaterial({ map: t, roughness: 0.95, side: THREE.DoubleSide, ...extra }); };
  const off = {};
  strip(xl, 0.02, xr, 0.02, lam(tex, [1, 1], off), TILE);                         // carriageway
  strip(xr, 0.02, xr, 0.16, lam(kerbTex, [1, 1]), 4);                            // right kerb face (painted)
  strip(xr, 0.16, xr + 3.6, 0.16, lam(pave, [3.6 / 2, 1]), 2);                    // footway, 0.5 m slabs
  strip(xl, 0.02, xl, 0.2, lam(kerbTex, [1, 1]), 4);                             // median kerb face
  strip(xl - 3.2, 0.2, xl, 0.2, lam(pave, [3.2 / 2, 1], { color: "#cfcac0" }), 2); // median under the viaduct
  // street trees along the outer edge of the footway, every ~9 m (the splat's trees smear when seen off the drive line):
  // broad ficus crowns built from lumpy blobs, and a date palm every third tree, as on the dashcam footage
  {
    const trunks = [], crowns = [], fronds = [], rnd = (i) => Math.abs((Math.sin(i * 12.9898) * 43758.5453) % 1);
    const leaf = new THREE.Color(), lumpy = (r, seed) => {
      const g = new THREE.IcosahedronGeometry(r, 3), p = g.attributes.position, c = new Float32Array(p.count * 3);
      for (let k = 0; k < p.count; k++) {
        const x = p.getX(k), y = p.getY(k), z = p.getZ(k);
        const n = 1 + 0.16 * Math.sin(x * 3.1 + seed) * Math.sin(y * 2.7 + seed * 1.7) * Math.sin(z * 3.3 + seed * 0.3)
                    + 0.07 * Math.sin(x * 9.0 + y * 7.0 + seed);
        p.setXYZ(k, x * n, y * n * 0.82, z * n);
        const top = 0.5 + 0.5 * y / r;
        leaf.setRGB(0.20 + 0.10 * top, 0.33 + 0.14 * top + 0.04 * Math.sin(seed), 0.13 + 0.05 * top);
        c.set([leaf.r, leaf.g, leaf.b], k * 3);
      }
      g.setAttribute("color", new THREE.BufferAttribute(c, 3)); g.deleteAttribute("uv"); g.deleteAttribute("normal");
      const m = mergeVertices(g, 1e-4); m.computeVertexNormals(); g.dispose();
      return m.toNonIndexed();
    };
    let acc = 0, idx = 0;
    for (let i = 2; i < line.length - 2; i++) {
      acc += sdist[i] - sdist[i - 1]; if (acc < 9) continue; acc = 0; idx++;
      const r = [fr[i][1], -fr[i][0]], x = xr + 3.0, e = line[i][0] + r[0] * x, nn = line[i][1] + r[1] * x;
      if (idx % 3 === 0) {                                   // date palm
        const h = 6.5 + 2.0 * rnd(i), lean = 0.25 * (rnd(i + 3) - 0.5);
        const t = new THREE.CylinderGeometry(0.2, 0.28, h, 8, 6); t.translate(0, h / 2, 0);
        const tp = t.attributes.position;
        for (let k = 0; k < tp.count; k++) { const y = tp.getY(k); tp.setX(k, tp.getX(k) + lean * (y / h) ** 2 * h * 0.15); }
        t.translate(e, 0.16, -nn); trunks.push(t);
        for (let f = 0; f < 16; f++) {
          const L = 3.0 + 0.6 * rnd(i * 31 + f), g = new THREE.PlaneGeometry(0.55, L, 1, 8); g.translate(0, L / 2, 0);
          const gp = g.attributes.position;
          for (let k = 0; k < gp.count; k++) {                 // arch each frond up and over, narrowing to the tip
            const s = gp.getY(k) / L, w = gp.getX(k) * (1 - 0.8 * s);
            gp.setXYZ(k, w, Math.sin(s * 2.2) * L * 0.42 - s * s * L * 0.35, s * L * 0.85);
          }
          g.rotateY((f / 16) * Math.PI * 2 + rnd(f + i)); g.rotateX(0);
          g.translate(e + lean * h * 0.15, 0.16 + h, -nn);
          const c = new Float32Array(gp.count * 3);
          for (let k = 0; k < gp.count; k++) c.set([0.22, 0.36 + 0.06 * rnd(f), 0.15], k * 3);
          g.setAttribute("color", new THREE.BufferAttribute(c, 3)); g.deleteAttribute("uv");
          fronds.push(g);
        }
      } else {                                               // ficus: a broad crown of 5 lumps on a short trunk
        const h = 2.6 + 1.0 * rnd(i), cr = 1.7 + 0.6 * rnd(i + 7);
        const t = new THREE.CylinderGeometry(0.13, 0.2, h + 0.6, 7); t.translate(e, 0.16 + (h + 0.6) / 2, -nn); trunks.push(t);
        for (let b = 0; b < 5; b++) {
          const a = b * 1.3 + rnd(i + b), d = b === 0 ? 0 : cr * 0.55;
          const g = lumpy(cr * (b === 0 ? 1.0 : 0.72), i * 7 + b);
          g.translate(e + Math.cos(a) * d, 0.16 + h + cr * (b === 0 ? 0.75 : 0.45 + 0.3 * rnd(b + i)), -nn + Math.sin(a) * d);
          crowns.push(g);
        }
      }
    }
    if (trunks.length) {
      const tm = new THREE.Mesh(mergeGeometries(trunks), new THREE.MeshStandardMaterial({ color: "#7a6650", roughness: 1 }));
      const cm = new THREE.Mesh(mergeGeometries(crowns), new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 }));
      for (const m of [tm, cm]) { m.castShadow = m.receiveShadow = true; scene.add(m); }
      if (fronds.length) {
        const pm = new THREE.Mesh(mergeGeometries(fronds), new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9, side: THREE.DoubleSide }));
        pm.castShadow = pm.receiveShadow = true; scene.add(pm);
      }
    }
  }
  return { xl, xr, line, fr };
})();

// ---------- buildings (GBA footprints at their heights)
const pathXY = S.path.map((p) => [p[0], p[1]]);
const nearPath = (x, y, r) => pathXY.some((p) => (p[0] - x) ** 2 + (p[1] - y) ** 2 < r * r);
const buildingRanges = [];
let buildingColors, architecturalColors, lastBuildingState;
const BUILDING_U = { uArch: { value: 1 }, uNight: { value: 0 } };
{
  const geoms = [];
  const col = new THREE.Color();
  let offset = 0;
  for (const [index, [h, flat]] of BLD.entries()) {
    const pts = []; for (let i = 0; i < flat.length; i += 2) pts.push(new THREE.Vector2(flat[i], flat[i + 1]));
    if (pts.length < 3) continue;
    const shape = new THREE.Shape(pts);
    const g = new THREE.ExtrudeGeometry(shape, { depth: Math.max(3, h), bevelEnabled: false });
    g.rotateX(-Math.PI / 2);                  // shape xy -> x, -z ; extrusion along +y
    const n = g.attributes.position.count, c = new Float32Array(n * 3), bc = new Float32Array(n * 3);
    const tone = 0.86 + 0.08 * Math.sin(flat[0] * 0.37 + flat[1] * 0.11);
    col.setRGB(0.93 * tone, 0.9 * tone, 0.85 * tone);
    let cx = 0, cy = 0; for (const p of pts) { cx += p.x; cy += p.y; } cx /= pts.length; cy /= pts.length;
    const seed = (Math.sin(cx * 12.9898 + cy * 78.233) * 43758.5453) % 1;
    for (let i = 0; i < n; i++) { c.set([col.r, col.g, col.b], i * 3); bc.set([cx, cy, Math.abs(seed)], i * 3); }
    g.setAttribute("color", new THREE.BufferAttribute(c, 3));
    g.setAttribute("bc", new THREE.BufferAttribute(bc, 3));
    g.deleteAttribute("uv");
    geoms.push(g);
    buildingRanges.push([index, offset, offset + n * 3]);
    offset += n * 3;
  }
  const merged = mergeGeometries(geoms, false);
  buildingColors = merged.attributes.color.setUsage(THREE.DynamicDrawUsage);
  architecturalColors = buildingColors.array.slice();
  geoms.forEach(g => g.dispose());
  const bmat = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.9, metalness: 0 });
  // roofs: the satellite image itself (Esri World Imagery), sampled a little toward the footprint's centre because the
  // imagery leans; walls: plaster tinted by that building's own roof colour, window bays every 3.6 m, floors every
  // 3.1 m, some windows shuttered, a shop band on the ground floor, darker at the foot (ambient occlusion by hand)
  BUILDING_U.uNear = { value: TEX_NEAR }; BUILDING_U.uFar = { value: TEX_FAR };
  BUILDING_U.uNearB = { value: bounds(S.ground_near) }; BUILDING_U.uFarB = { value: bounds(S.ground_far) };
  bmat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, BUILDING_U);
    const U = "uniform sampler2D uNear, uFar; uniform vec4 uNearB, uFarB; uniform float uArch, uNight; float gGlow;";
    sh.vertexShader = sh.vertexShader.replace("#include <common>", "#include <common>\nattribute vec3 bc; varying vec3 vWP; varying vec3 vWN; varying vec3 vBC;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvWP = (modelMatrix * vec4(transformed, 1.0)).xyz; vWN = normalize(mat3(modelMatrix) * normal); vBC = bc;");
    sh.fragmentShader = sh.fragmentShader.replace("#include <common>", `#include <common>
      varying vec3 vWP; varying vec3 vWN; varying vec3 vBC; ${U}
      vec3 sat(vec2 en) {            // east, north (m) -> satellite colour; near strip where it has data
        vec2 un = (en - uNearB.xy) / (uNearB.zw - uNearB.xy);
        if (all(greaterThan(un, vec2(0.002))) && all(lessThan(un, vec2(0.998)))) return texture2D(uNear, un).rgb;
        return texture2D(uFar, (en - uFarB.xy) / (uFarB.zw - uFarB.xy)).rgb;
      }
      float h21(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }`)
      .replace("#include <color_fragment>", `#include <color_fragment>
      gGlow = 0.0;
      if (uArch > 0.5) {
        vec2 en = vec2(vWP.x, -vWP.z), cen = vBC.xy;
        vec3 roof = sat(mix(en, cen, 0.15));
        vec3 tint = sat(cen);
        float lum = dot(tint, vec3(0.299, 0.587, 0.114));
        vec3 plaster = mix(vec3(0.80, 0.72, 0.60), vec3(0.88, 0.85, 0.79), vBC.z);   // sand ... off-white
        plaster = mix(plaster, tint / max(lum, 0.05) * 0.78, 0.22);
        if (vWN.y > 0.5) {
          vec3 pr = plaster * vec3(0.92, 0.90, 0.86);
          diffuseColor.rgb = max(mix(roof, pr, 0.3), pr * 0.62);   // the imagery's leaning shadows must not paint roofs black
        }
        else {
          diffuseColor.rgb = plaster;
          vec3 tg = normalize(cross(vec3(0.0, 1.0, 0.0), vWN));
          vec2 q = vec2(dot(vWP, tg) / 3.6, vWP.y / 3.1);
          vec2 f = fract(q), fw = fwidth(q), id = floor(q);
          float aa = clamp(1.0 - 3.0 * max(fw.x, fw.y), 0.0, 1.0);
          float upper = step(1.0, q.y);
          float win = upper * step(0.26, f.x) * step(f.x, 0.74) * step(0.28, f.y) * step(f.y, 0.80);
          float frame = upper * step(0.22, f.x) * step(f.x, 0.78) * step(0.24, f.y) * step(f.y, 0.84) - win;
          float shop = (1.0 - upper) * step(0.08, f.x) * step(f.x, 0.92) * step(0.12, f.y) * step(f.y, 0.72);
          float slab = upper * (1.0 - step(0.06, f.y));
          float r = h21(id + vBC.xy);
          vec3 glass = mix(vec3(0.16, 0.20, 0.24), vec3(0.42, 0.52, 0.60), 0.35 + 0.35 * f.y);
          vec3 shutter = mix(vec3(0.47, 0.36, 0.26), vec3(0.60, 0.55, 0.46), step(0.5, fract(r * 7.0)));
          vec3 wcol = r < 0.28 ? shutter * (0.85 + 0.15 * step(0.5, fract(f.y * 9.0))) : glass;
          diffuseColor.rgb = mix(diffuseColor.rgb, diffuseColor.rgb * 0.82, frame * aa);
          diffuseColor.rgb = mix(diffuseColor.rgb, wcol, win * aa + 0.15 * (1.0 - aa) * upper);
          diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.20, 0.24, 0.27), 0.85 * shop * aa);
          gGlow = (win * step(0.42, fract(r * 13.0)) + shop * 0.8) * max(aa, 0.35);   // lit rooms and shopfronts after dark
          diffuseColor.rgb *= 1.0 - 0.10 * slab * aa;
          diffuseColor.rgb *= 0.70 + 0.30 * smoothstep(0.0, 5.0, vWP.y);
          diffuseColor.rgb *= 0.94 + 0.12 * (0.5 + 0.5 * vWN.x);
        }
      } else if (abs(vWN.y) < 0.5) { diffuseColor.rgb *= 0.92; }`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
      totalEmissiveRadiance += gGlow * uNight * vec3(1.0, 0.70, 0.40) * 2.6;`);
  };
  const mesh = new THREE.Mesh(merged, bmat);
  mesh.castShadow = mesh.receiveShadow = true;
  scene.add(mesh);
}

function colorBuildings() {
  const showReach = ACCESS && $("building-mode").value === "reach";
  const key = showReach ? `${scenario}/${tier}/${activeTime}` : "architecture";
  if (lastBuildingState === key) return;
  lastBuildingState = key;
  const base = ACCESS?.base[activeTime];
  const choice = ACCESS?.modes[scenario]?.[tier]?.[activeTime];
  const colors = buildingColors.array;
  colors.set(architecturalColors);
  BUILDING_U.uArch.value = showReach ? 0 : 1;
  $("scene-reach-key").hidden = !showReach;
  if (showReach && choice) {
    $("scene-reach-key").textContent = `Teal · newly within 15 min · ${ACCESS.times[activeTime]}`;
    const bright = new THREE.Color("#0ab69b"), existing = new THREE.Color("#8cb0b2"), muted = new THREE.Color("#81919c");
    for (const [i, start, end] of buildingRanges) {
      const row = ACCESS.scene_rows[i];
      if (!ACCESS.buildings[row]?.[2]) continue;
      const reached = choice[row] != null && choice[row] <= ACCESS.threshold;
      const unlocked = reached && (base[row] == null || base[row] > ACCESS.threshold);
      const col = unlocked ? bright : reached ? existing : muted;
      for (let j = start; j < end; j += 3) { colors[j] = col.r; colors[j + 1] = col.g; colors[j + 2] = col.b; }
    }
  }
  buildingColors.needsUpdate = true;
}

// ---------- monorail viaduct + station from OSM (outside the reconstructed stretch, where the splat has it)
let VIADUCT_NEAR = null;
const CONCRETE = new THREE.MeshStandardMaterial({ color: "#d9d6cf", roughness: 0.85 });
{
  const parts = [], near = [];
  let sink = parts;
  const box = (a, b, y0, y1, w) => {              // beam between world points a, b (east, north)
    const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy);
    const g = new THREE.BoxGeometry(L, y1 - y0, w);
    g.rotateY(Math.atan2(dy, dx)); g.translate((a[0] + b[0]) / 2, (y0 + y1) / 2, -(a[1] + b[1]) / 2);
    sink.push(g);
  };
  const tracks = S.monorail;
  for (const line of tracks) for (let i = 0; i + 1 < line.length; i++) {
    const a = line[i], b = line[i + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(1, Math.ceil(L / 12));
    for (let k = 0; k < n; k++) {
      const p = [a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n], q = [a[0] + (b[0] - a[0]) * (k + 1) / n, a[1] + (b[1] - a[1]) * (k + 1) / n];
      sink = nearPath((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, 24) ? near : parts;
      box(p, q, 9.4, 11.0, 0.95);
    }
  }
  // piers every ~30 m along the first track, cap over both
  if (tracks.length >= 2) {
    const A = tracks.flat(), B = tracks.slice(1).flat();
    let acc = 0;
    const line = tracks.reduce((m, l) => (l.length > m.length ? l : m), tracks[0]);
    for (let i = 0; i + 1 < line.length; i++) {
      const a = line[i], b = line[i + 1], L = Math.hypot(b[0] - a[0], b[1] - a[1]);
      for (let s = (30 - acc) % 30; s < L; s += 30) {
        const p = [a[0] + (b[0] - a[0]) * s / L, a[1] + (b[1] - a[1]) * s / L];
        let best = null; for (const q of A) { const d = Math.hypot(q[0] - p[0], q[1] - p[1]); if (d > 2 && d < 9 && (!best || d < best[0])) best = [d, q]; }
        const mid = best ? [(p[0] + best[1][0]) / 2, (p[1] + best[1][1]) / 2] : p;
        sink = nearPath(mid[0], mid[1], 24) ? near : parts;
        const g = new THREE.CylinderGeometry(0.8, 0.95, 9.4, 12); g.translate(mid[0], 4.7, -mid[1]); sink.push(g);
        if (best) box([p[0] + (p[0] - best[1][0]) * 0.25, p[1] + (p[1] - best[1][1]) * 0.25], [best[1][0] + (best[1][0] - p[0]) * 0.25, best[1][1] + (best[1][1] - p[1]) * 0.25], 8.6, 9.4, 1.6);
      }
      acc = (acc + L) % 30;
    }
    void B;
  }
  if (parts.length) { const m = new THREE.Mesh(mergeGeometries(parts), CONCRETE); m.castShadow = m.receiveShadow = true; scene.add(m); }
  // over the reconstructed stretch: the splat has the viaduct at street level, but the drive never saw its top,
  // so from above (camera > 35 m) the drawn viaduct stands in and the splat is hidden
  if (near.length) { VIADUCT_NEAR = new THREE.Mesh(mergeGeometries(near), CONCRETE); VIADUCT_NEAR.castShadow = true; VIADUCT_NEAR.visible = false; scene.add(VIADUCT_NEAR); }
}

// ---------- Gaussian splats (own shader; back-to-front, depth-tested against the meshes)
function decode(buf) {
  const n = buf.byteLength / 32, f = new Float32Array(buf), u8 = new Uint8Array(buf);
  return { n, f, u8 };
}
const _f = new Float32Array(1), _i = new Int32Array(_f.buffer);
function toHalf(v) {
  _f[0] = v; const x = _i[0];
  const sign = ((x >>> 31) << 15) & 0xffff, exp = ((x >> 23) & 0xff) - 127 + 15, frac = (x >> 13) & 0x3ff;
  if (exp <= 0) return sign; if (exp >= 31) return sign | 0x7bff;
  return sign | (exp << 10) | frac;
}
const half2 = (a, b) => ((toHalf(a) & 0xffff) | ((toHalf(b) & 0xffff) << 16)) >>> 0;
function packSplats(parts) {
  const n = parts.reduce((s, p) => s + p.n, 0), W = 2048, H = Math.max(1, Math.ceil(2 * n / W));
  const tex = new Uint32Array(W * H * 4), texF = new Float32Array(tex.buffer), pos = new Float32Array(3 * n);
  let j = 0;
  for (const { n: m, f, u8 } of parts) for (let i = 0; i < m; i++, j++) {
    const e = f[8 * i], nn = f[8 * i + 1], z = f[8 * i + 2];
    const x = e, y = z, zz = -nn;                         // world (E, N, Z) -> three (x, y, z)
    pos[3 * j] = x; pos[3 * j + 1] = y; pos[3 * j + 2] = zz;
    texF[8 * j] = x; texF[8 * j + 1] = y; texF[8 * j + 2] = zz;
    const c = 32 * i + 24;
    tex[8 * j + 3] = (u8[c] | (u8[c + 1] << 8) | (u8[c + 2] << 16) | (u8[c + 3] << 24)) >>> 0;
    const sx = f[8 * i + 3], sy = f[8 * i + 4], sz = f[8 * i + 5];
    let w = (u8[c + 4] - 128) / 128, a = (u8[c + 5] - 128) / 128, b = (u8[c + 6] - 128) / 128, d = (u8[c + 7] - 128) / 128;
    const ql = Math.hypot(w, a, b, d) || 1; w /= ql; a /= ql; b /= ql; d /= ql;
    const R = [1 - 2 * (b * b + d * d), 2 * (a * b - w * d), 2 * (a * d + w * b),
      2 * (a * b + w * d), 1 - 2 * (a * a + d * d), 2 * (b * d - w * a),
      2 * (a * d - w * b), 2 * (b * d + w * a), 1 - 2 * (a * a + b * b)];
    const Mw = [R[0] * sx, R[1] * sy, R[2] * sz, R[3] * sx, R[4] * sy, R[5] * sz, R[6] * sx, R[7] * sy, R[8] * sz];
    // rows of Mw in (E, N, Z); three = (E, Z, -N): reorder rows -> (row0, row2, -row1)
    const M = [Mw[0], Mw[1], Mw[2], Mw[6], Mw[7], Mw[8], -Mw[3], -Mw[4], -Mw[5]];
    const s0 = M[0] * M[0] + M[1] * M[1] + M[2] * M[2], s1 = M[0] * M[3] + M[1] * M[4] + M[2] * M[5], s2 = M[0] * M[6] + M[1] * M[7] + M[2] * M[8],
      s3 = M[3] * M[3] + M[4] * M[4] + M[5] * M[5], s4 = M[3] * M[6] + M[4] * M[7] + M[5] * M[8], s5 = M[6] * M[6] + M[7] * M[7] + M[8] * M[8];
    tex[8 * j + 4] = half2(s0, s1); tex[8 * j + 5] = half2(s2, s3); tex[8 * j + 6] = half2(s4, s5);
  }
  return { n, W, H, tex, pos };
}
const SPLAT_VS = `
precision highp float; precision highp int; precision highp usampler2D;
uniform usampler2D uTex; uniform vec2 uViewport; uniform float uAniso, uBig, uFade;
in vec3 position; in float splatIndex;
uniform mat4 modelViewMatrix, projectionMatrix;
out vec4 vColor; out vec2 vPos;
void main () {
  int idx = int(splatIndex + 0.5);
  ivec2 t0 = ivec2((idx & 1023) << 1, idx >> 10);
  uvec4 c = texelFetch(uTex, t0, 0);
  vec4 cam = modelViewMatrix * vec4(uintBitsToFloat(c.xyz), 1.0);
  vec4 clip = projectionMatrix * cam;
  float z = -cam.z;
  if (z < 0.2 || abs(clip.x) > 1.3 * clip.w || abs(clip.y) > 1.3 * clip.w) { gl_Position = vec4(0, 0, 2, 1); return; }
  uvec4 cv = texelFetch(uTex, t0 + ivec2(1, 0), 0);
  vec2 a = unpackHalf2x16(cv.x), b = unpackHalf2x16(cv.y), d = unpackHalf2x16(cv.z);
  mat3 V = mat3(a.x, a.y, b.x, a.y, b.y, d.x, b.x, d.x, d.y);
  float fx = projectionMatrix[0][0] * uViewport.x * 0.5, fy = projectionMatrix[1][1] * uViewport.y * 0.5;
  mat3 J = mat3(fx / z, 0.0, 0.0,  0.0, fy / z, 0.0,  fx * cam.x / (z * z), fy * cam.y / (z * z), 0.0);
  mat3 W = mat3(modelViewMatrix);
  mat3 T = J * W;
  mat3 c2 = T * V * transpose(T);
  c2[0][0] += 0.3; c2[1][1] += 0.3;
  float mid = 0.5 * (c2[0][0] + c2[1][1]), rad = length(vec2(0.5 * (c2[0][0] - c2[1][1]), c2[0][1]));
  float l1 = mid + rad, l2 = mid - rad;
  if (l2 <= 0.0) { gl_Position = vec4(0, 0, 2, 1); return; }
  // streak control: a Gaussian seen from off the drive line turns into a long needle or a huge blob; fade those
  float ratio = sqrt(l1 / l2), rpx = 3.0 * sqrt(l1);
  float keep = (1.0 - smoothstep(uAniso, uAniso * 2.2, ratio)) * (1.0 - smoothstep(uBig, uBig * 2.2, rpx)) * smoothstep(1.2, 3.5, z);
  if (keep < 0.03) { gl_Position = vec4(0, 0, 2, 1); return; }
  vec2 dg = normalize(vec2(c2[0][1], l1 - c2[0][0]));
  vec2 major = min(3.0 * sqrt(l1), 1024.0) * dg, minor = min(3.0 * sqrt(l2), 1024.0) * vec2(dg.y, -dg.x);
  vColor = vec4(float(c.w & 0xffu), float((c.w >> 8) & 0xffu), float((c.w >> 16) & 0xffu), float(c.w >> 24)) / 255.0;
  vColor.a *= keep * uFade;
  vPos = position.xy * 3.0;
  vec2 off = (position.x * major + position.y * minor) / uViewport * 2.0;
  gl_Position = vec4(clip.xy + off * clip.w, clip.z, clip.w);
}`;
const SPLAT_FS = `
precision highp float;
in vec4 vColor; in vec2 vPos; out vec4 fragColor;
uniform float uExposure;
// the frame goes through ACES + sRGB at the end (OutputPass); splat colours are already display colours, so undo both
// (per channel: the inverse of three's RRT/ODT fit, ignoring its small colour matrices)
vec3 undisplay(vec3 c) {
  vec3 y = clamp(mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)), 0.0, 0.93);
  vec3 A = y * 0.983729 - 1.0, B = y * 0.4329510 - 0.0245786, C = y * 0.238081 + 0.000090537;
  vec3 v = (-B - sqrt(max(B * B - 4.0 * A * C, 0.0))) / (2.0 * A);
  return clamp(v, 0.0, 3.0) * 0.6 / uExposure;
}
void main () {
  float r = dot(vPos, vPos);
  if (r > 9.0) discard;
  float al = min(0.99, exp(-0.5 * r) * vColor.a);
  if (al < 2.0 / 255.0) discard;
  fragColor = vec4(undisplay(vColor.rgb) * al, al);
}`;
class SplatLayer {
  constructor(parts) {
    this.d = packSplats(parts);
    const { n, W, H, tex } = this.d;
    const dt = new THREE.DataTexture(tex, W, H, THREE.RGBAIntegerFormat, THREE.UnsignedIntType);
    dt.internalFormat = "RGBA32UI"; dt.needsUpdate = true;
    const g = new THREE.InstancedBufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0]), 3));
    g.setIndex([0, 1, 2, 0, 2, 3]);
    this.order = new Float32Array(n); for (let i = 0; i < n; i++) this.order[i] = i;
    this.attr = new THREE.InstancedBufferAttribute(this.order, 1); this.attr.setUsage(THREE.DynamicDrawUsage);
    g.setAttribute("splatIndex", this.attr); g.instanceCount = n;
    this.mat = new THREE.RawShaderMaterial({
      glslVersion: THREE.GLSL3, vertexShader: SPLAT_VS, fragmentShader: SPLAT_FS,
      uniforms: { uTex: { value: dt }, uViewport: { value: new THREE.Vector2(1, 1) }, uAniso: { value: 6 }, uBig: { value: 140 }, uFade: { value: 1 }, uExposure: { value: renderer.toneMappingExposure } },
      transparent: true, depthWrite: false, depthTest: true, side: THREE.DoubleSide,
      blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
      blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor,
    });
    this.mesh = new THREE.Mesh(g, this.mat); this.mesh.frustumCulled = false; this.mesh.renderOrder = 5;
    this.key = "";
  }
  sort(cam) {
    const k = cam.matrixWorldInverse.elements, key = Array.from(k).map((v) => v.toFixed(2)).join();
    if (key === this.key) return; this.key = key;
    const { n, pos } = this.d, z = new Float32Array(n);
    let lo = Infinity, hi = -Infinity;
    for (let i = 0; i < n; i++) { const v = k[2] * pos[3 * i] + k[6] * pos[3 * i + 1] + k[10] * pos[3 * i + 2]; z[i] = v; if (v < lo) lo = v; if (v > hi) hi = v; }
    const B = 65536, s = (B - 1) / Math.max(1e-6, hi - lo), cnt = new Uint32Array(B), key16 = new Uint16Array(n);
    for (let i = 0; i < n; i++) { const q = ((z[i] - lo) * s) | 0; key16[i] = q; cnt[q]++; }
    for (let i = 1; i < B; i++) cnt[i] += cnt[i - 1];
    const o = this.order;                                  // camera z is negative: most negative (farthest) first
    for (let i = n - 1; i >= 0; i--) o[--cnt[key16[i]]] = i;
    this.attr.needsUpdate = true;
  }
}
// keep what the drive captured well: the viaduct and station (high up), kerbside poles, signs and trees; drop the
// leftovers on the carriageway (the drawn road replaces them) and the facades seen only at grazing angles
// (GBA buildings stand there instead). ?raw=1 shows the splat as trained.
function corridor(part) {
  if (new URLSearchParams(location.search).has("raw")) return part;
  const { n, f } = part, keep = [], L = ROAD.line, F = ROAD.fr;
  for (let i = 0; i < n; i++) {
    const e = f[8 * i], nn = f[8 * i + 1], z = f[8 * i + 2];
    let best = 1e18, k = 0;
    for (let j = 0; j < L.length; j++) { const d = (L[j][0] - e) ** 2 + (L[j][1] - nn) ** 2; if (d < best) { best = d; k = j; } }
    const x = (e - L[k][0]) * F[k][1] - (nn - L[k][1]) * F[k][0];       // metres right of the drive line
    const onRoad = x > ROAD.xl + 0.3 && x < ROAD.xr - 0.3;
    const ok = z > 6 ? x > -45 && x < ROAD.xr + 7 : onRoad ? z > 4 : x > ROAD.xl - 6 && x < ROAD.xr + 3.4;
    if (ok) keep.push(i);
  }
  const src = new Uint8Array(part.u8.buffer), out = new Uint8Array(keep.length * 32);
  keep.forEach((i, j) => out.set(src.subarray(32 * i, 32 * i + 32), 32 * j));
  return decode(out.buffer);
}
const street = corridor(decode(streetBuf)), concept = decode(conceptBuf), today = decode(todayBuf);
const LAYERS = { today: new SplatLayer([street, today]), prop: new SplatLayer([street, concept]) };
let mode = "today";
scene.add(LAYERS.today.mesh); scene.add(LAYERS.prop.mesh); LAYERS.prop.mesh.visible = false;
function setMode(m) {
  mode = m; LAYERS.today.mesh.visible = m === "today"; LAYERS.prop.mesh.visible = m === "prop";
  $("b-today").classList.toggle("on", m === "today"); $("b-prop").classList.toggle("on", m === "prop");
  $("tag").className = "tag" + (m === "prop" ? " prop" : "");
  $("tag").innerHTML = m === "prop" ? "Proposed Civil Concept · 3D mock-up<small>crossing, refuge, HAWK signals, scooter lane</small>"
    : "Today<small>South 90th reconstructed from a real drive</small>";
  labelsDirty = true;
}
$("b-today").onclick = () => setMode("today"); $("b-prop").onclick = () => setMode("prop");

// ---------- WASL overlays: fixes of the chosen budget, scooter routes, station, bus stops
const overlay = new THREE.Group(); scene.add(overlay);
const CAT = { crossing: "#0f7c8c", shade: "#3a8f4b", sidewalk: "#c2571a", micromobility: "#7a4fc4", lighting: "#d98218", shuttle: "#009688", gate: "#555" };
const tiers = R ? R.budgets.map((b) => b.budget_egp) : [];
let tier = R ? (R.budgets.some((b) => b.budget_egp === +QS.get("tier")) ? +QS.get("tier") : R.meta.headline_budget_egp) : 0;
let labelDefs = [];
let dockRings = [];
const motion = matchMedia("(prefers-reduced-motion: reduce)");
const egp = (x) => (x >= 1e6 ? `${+(x / 1e6).toFixed(2)}M` : `${Math.round(x / 1e3)}k`);
function tube(coords, color, y, r) {
  const pts = coords.map(([lon, lat]) => { const [x, n] = geo(lon, lat); return v3(x, n, y); });
  if (pts.length < 2) return null;
  const curve = new THREE.CatmullRomCurve3(pts, false, "catmullrom", 0.05);
  const m = new THREE.Mesh(new THREE.TubeGeometry(curve, Math.max(8, pts.length * 6), r, 6), new THREE.MeshBasicMaterial({ color, fog: false }));
  m.userData.aerial = true; overlay.add(m); return m;
}
function drawOverlay() {
  overlay.traverse((object) => { if (object.isMesh) { object.geometry.dispose(); object.material.dispose(); } });
  overlay.clear(); lastAerial = null; dockRings = [];
  labelDefs = [{ cls: "station", t: "Narges monorail station", p: v3(0, 0, 22) }];
  if (TR) for (const [k, [lon, lat]] of Object.entries(TR.stops)) {
    const [x, n] = geo(lon, lat);
    labelDefs.push({ cls: "bus", t: `Bus stop ${k.endsWith("north") ? "N" : "S"}`, s: k.endsWith("north") ? "westbound" : "eastbound", p: v3(x, n, 4) });
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.25, 0.25, 4, 8), new THREE.MeshBasicMaterial({ color: "#b8461b" }));
    pole.position.copy(v3(x, n, 2)); overlay.add(pole);
  }
  if (!R) return;
  const b = R.budgets.find((x) => x.budget_egp === tier) || R.budgets[0];
  const chosen = new Set(b.wasl_selected);
  for (const c of R.candidates) {
    if (!c.audit_pass) continue;
    const on = chosen.has(c.id), col = CAT[c.category] || "#555";
    if (c.coords_wgs84 && c.coords_wgs84.length > 1 && c.category !== "micromobility") tube(c.coords_wgs84, on ? col : "#9aa3a8", on ? 1.2 : 0.6, on ? 1.4 : 0.5);
    const [x, n] = geo(c.lon, c.lat);
    if (on) {
      const pin = new THREE.Mesh(new THREE.CylinderGeometry(0.6, 0.6, 14, 10), new THREE.MeshBasicMaterial({ color: col, fog: false }));
      pin.position.copy(v3(x, n, 7)); pin.userData.aerial = true; overlay.add(pin);
      labelDefs.push({ cls: c.category === "micromobility" ? "dock" : "fix", t: c.id, s: c.title.split(",")[0].replace(/ \+.*$/, ""), p: v3(x, n, 15), far: true });
      if (c.category === "micromobility") {
        const ring = new THREE.Mesh(new THREE.RingGeometry(347, 350, 80),
          new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.35, depthWrite: false }));
        ring.rotation.x = -Math.PI / 2;
        ring.position.copy(v3(x, n, 1.2));
        ring.userData.aerial = true;
        overlay.add(ring);
        dockRings.push(ring);
      }
    }
  }
  for (const f of b.connector_routes_geojson || []) tube(f.geometry.coordinates, "#7a4fc4", 1.6, 1.6);
  const met = b.wasl_metrics || {};
  setKPIs(b, met);
  colorBuildings();
  labelsDirty = true;
}

// ---------- labels
const labelsEl = $("labels"); let labelsDirty = true;
function drawLabels() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  let html = "";
  const camPos = camera.position;
  const street = camPos.y < 45;
  const concept = mode === "prop" ? S.concept_labels.map((L) => ({ cls: "", t: L.t, s: L.s, p: v3(L.p[0], L.p[1], L.p[2]), near: true })) : [];
  const defs = street ? concept.concat(labelDefs.filter((L) => !L.far)) : labelDefs.concat(concept);
  const placed = [];
  for (const L of defs) {
    const d = camPos.distanceTo(L.p);
    if (L.near && d > 140) continue;
    if (!L.far && !L.near && d > 2500) continue;
    if (L.far && d < 25) continue;
    const q = L.p.clone().project(camera);
    if (q.z > 1 || q.x < -1.1 || q.x > 1.1 || q.y < -1.1 || q.y > 1.1) continue;
    const X = (q.x + 1) / 2 * w, Y = (1 - q.y) / 2 * h, bw = 7 * Math.max(L.t.length, (L.s || "").length * 0.92) + 16, bh = L.s ? 34 : 20;
    const box = [X - bw / 2, Y - bh - 5, X + bw / 2, Y];
    if (box[1] < (EMBED ? 48 : 0) || box[3] > h - 50 || box[0] < 4 || box[2] > w - 4) continue;   // whole label on screen, clear of chips and bar
    if (placed.some((b) => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) continue;
    placed.push(box);
    html += `<div class="lab ${L.cls}" style="left:${(q.x + 1) / 2 * w}px;top:${(1 - q.y) / 2 * h}px">${L.t}${L.s ? `<small>${L.s}</small>` : ""}</div>`;
  }
  labelsEl.innerHTML = html;
}

// ---------- chapters
const fmt = (x) => Math.round(x).toLocaleString("en");
function setKPIs(b) { const el = document.getElementById("k-tier"); if (el) el.innerHTML = kpiTier(b); }
function kpiTier(b) {
  return `<div class="kpis"><div class="kpi"><b>+${fmt(b.wasl_unlocked_riders)}</b><small>modeled daily ${scenario === "hub" ? "trips" : "riders"} at EGP ${egp(b.budget_egp)}</small></div>
    <div class="kpi"><b>${egp(b.wasl_cost_egp)}</b><small>EGP spent: ${b.wasl_selected.join(", ")}</small></div></div>`;
}
const x06 = TR && TR.singles["X-06"];
const CH = [
  { id: "catch", k: "Catchment", t: "1 · The catchment", s: "4,993 real buildings within 1.55 km",
    txt: () => `<div class="kpis"><div class="kpi"><b>${R ? fmt(R.baseline.riders) : "–"}</b><small>modeled daily ${scenario === "hub" ? "trips" : "riders"}, baseline</small></div>
      <div class="kpi"><b>${R ? R.baseline.access_15m_pct.std_08.toFixed(1) : "–"}%</b><small>within 15 minutes of the monorail at 08:00</small></div></div>
      <p>Switch Buildings to 15-min reach to see which homes the selected bundle brings within reach.</p>`,
    cam: [[-620, 760, 380], [60, 0, -60]] },
  { id: "buy", k: "What WASL buys", t: "2 · What WASL buys", s: "Fixes for the chosen budget, scooter routes in purple",
    txt: () => `<div id="k-tier">${R ? kpiTier(R.budgets.find((x) => x.budget_egp === tier)) : ""}</div>
      <p>Purple lines follow the protected street routes. Rings indicate a nominal 350 m radius around each selected dock.</p>`,
    cam: [[260, 1150, 900], [180, 0, -120]] },
  { id: "street", k: "South 90th today", t: "3 · South 90th, today", s: "The street rebuilt from a real drive",
    txt: () => `<p>The viaduct and kerbside details come from a public dashcam reconstruction. Road surfaces, footways and trees are
      drawn in 3D. Measurements are approximate and the live sun affects the 3D geometry.</p>`,
    cam: null, street: { u: 40, lift: 3.5, back: 14, pitch: 13 } },
  { id: "prop", k: "Proposed crossing", t: "4 · Proposed crossing", s: "Step-free crossing under the station",
    txt: () => `<p>Refuge crossing with HAWK signals at site X-06 and a protected scooter lane, built as Gaussians on the fitted road.
      Engine: <b>${x06 ? "+" + Math.round(x06.monorail) : "+15"}</b> riders for the monorail, <b>${x06 ? "+" + Math.round(x06.monorail + (x06.bus_north + x06.bus_south) / 2) : "+73"}</b>
      once the far-side bus stop counts. EGP 4.1 M.</p>`,
    cam: null, street: { u: 62, lift: 9, back: 22, pitch: 24 }, mode: "prop" },
  { id: "bus", k: "Bus stops", t: "5 · The buses", s: "One stop per direction, opposite sides",
    txt: () => `<p>The two directions use stops on opposite sides of South 90th. The hub scenario assumes equal bus and monorail demand, with bus trips split between the two directions.</p>`,
    cam: [[160, 95, 120], [70, 0, -10]] },
];
const chEl = $("chapters");
chEl.innerHTML = CH.map((c) => `<div class="ch" data-id="${c.id}"><b>${c.t}</b><small>${c.s}</small><div class="txt"></div></div>`).join("");
chEl.addEventListener("click", (e) => { const el = e.target.closest(".ch"); if (el) goChapter(el.dataset.id); });
function goChapter(id) {
  const c = CH.find((x) => x.id === id);
  if (!c) return;
  chEl.querySelectorAll(".ch").forEach((el) => {
    el.classList.toggle("on", el.dataset.id === id);
    if (el.dataset.id === id) el.querySelector(".txt").innerHTML = c.txt();
  });
  $("chips").querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.id === id));
  setMode(c.mode || "today"); stopDrive();
  if (c.street) flyTo(...streetView(c.street.u, c.street));
  else flyTo(new THREE.Vector3(...c.cam[0]), new THREE.Vector3(...c.cam[1]));
}
if (R) {
  $("tiers").innerHTML = tiers.map((t) => `<button data-t="${t}" class="${t === tier ? "on" : ""}">${egp(t)}</button>`).join("");
  $("tiers").addEventListener("click", (e) => {
    if (!e.target.dataset.t) return; tier = +e.target.dataset.t;
    $("tiers").querySelectorAll("button").forEach((b) => b.classList.toggle("on", +b.dataset.t === tier)); drawOverlay();
  });
}
addEventListener("message", (e) => {             // from the main WASL app when embedded
  if (!EMBED || e.origin !== location.origin || e.source !== parent || !e.data) return;
  const nextScenario = e.data.wasl_scenario === "hub" && HUB ? "hub" : "monorail";
  const nextTier = tiers.includes(e.data.wasl_tier) ? e.data.wasl_tier : tier;
  if (scenario !== nextScenario || tier !== nextTier) {
    scenario = nextScenario;
    R = scenario === "hub" ? HUB : MONORAIL;
    tier = nextTier;
    drawOverlay();
    $("tiers").querySelectorAll("button").forEach((b) => b.classList.toggle("on", +b.dataset.t === tier));
    const current = chEl.querySelector(".ch.on");
    if (current) current.querySelector(".txt").innerHTML = CH.find(c => c.id === current.dataset.id).txt();
  }
  if (e.data.wasl_time) {
    setSun(sunTrack.findIndex(([time]) => time === e.data.wasl_time));
    colorBuildings();
  }
  if (e.data.wasl_chapter) goChapter(e.data.wasl_chapter);
});
// embedded: the side panel is hidden, so the chapters become chips over the view
$("chips").innerHTML = CH.map((c) => `<button data-id="${c.id}">${c.k}</button>`).join("");
$("chips").addEventListener("click", (e) => { if (e.target.dataset.id) goChapter(e.target.dataset.id); });

// ---------- camera moves
const P = S.path.map((p) => v3(p[0], p[1], p[2]));
function pathAt(u) {
  u = Math.max(0, Math.min(P.length - 1.001, u)); const i = Math.floor(u), t = u - i;
  const p = P[i].clone().lerp(P[i + 1], t), f = P[Math.min(i + 3, P.length - 1)].clone().sub(P[Math.max(i - 3, 0)]).setY(0).normalize();
  return { p, f };
}
function streetView(u, o) {
  const { p, f } = pathAt(u);
  const eye = p.clone().addScaledVector(f, -(o.back || 0)).add(new THREE.Vector3(0, o.lift || 0, 0));
  const tgt = p.clone().addScaledVector(f, 30).add(new THREE.Vector3(0, (o.lift || 0) - 30 * Math.tan(THREE.MathUtils.degToRad(o.pitch || 0)), 0));
  return [eye, tgt];
}
let fly = null;
function flyTo(eye, tgt, ms = 1600) {
  fly = { t0: performance.now(), ms, e0: camera.position.clone(), t0v: controls.target.clone(), e1: eye, t1: tgt };
}
let drive = null;
function stopDrive() { drive = null; controls.enabled = true; }   // the Drive button was removed; chapters still call this

// ---------- measure (on the ground plane)
let measuring = false, mpts = [];
$("b-meas").onclick = () => { measuring = !measuring; mpts = []; $("b-meas").classList.toggle("on", measuring); $("m-out").textContent = measuring ? "click two points on the ground" : ""; };
const ray = new THREE.Raycaster(), groundPl = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
canvas.addEventListener("pointerdown", (e) => {
  if (!measuring || e.button !== 0) return;
  const r = canvas.getBoundingClientRect();
  ray.setFromCamera(new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1), camera);
  const p = new THREE.Vector3(); if (!ray.ray.intersectPlane(groundPl, p)) return;
  mpts = mpts.length >= 2 ? [p] : [...mpts, p];
  $("m-out").textContent = mpts.length === 2 ? `${mpts[0].distanceTo(mpts[1]).toFixed(1)} m on the ground` : "now the second point";
  e.stopPropagation();
}, true);
function drawMeasure() {
  const w = canvas.clientWidth, h = canvas.clientHeight, svg = $("meas");
  const s = mpts.map((p) => p.clone().project(camera)).filter((q) => q.z < 1).map((q) => [(q.x + 1) / 2 * w, (1 - q.y) / 2 * h]);
  let out = s.map((q) => `<circle cx="${q[0]}" cy="${q[1]}" r="5" fill="#f2b705" stroke="#16202a" stroke-width="1.5"/>`).join("");
  if (s.length === 2) out = `<line x1="${s[0][0]}" y1="${s[0][1]}" x2="${s[1][0]}" y2="${s[1][1]}" stroke="#f2b705" stroke-width="3"/>` + out;
  svg.innerHTML = out;
}

// ---------- loop
// ambient occlusion (GTAO) for contact shadows between buildings, trees and the ground; the splats are left out of its
// depth pass (they would be drawn as opaque quads there). ?ao=0 turns it off.
const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const gtao = QS.get("ao") === "0" ? null : new GTAOPass(scene, camera, 800, 600);
if (gtao) {
  gtao.updateGtaoMaterial({ radius: 6, distanceExponent: 1.4, thickness: 3, scale: 1.0, samples: 16 });
  gtao.blendIntensity = 0.85;
  const inner = gtao.render.bind(gtao);
  gtao.render = (...args) => {
    const hidden = Object.values(LAYERS).map((L) => [L.mesh, L.mesh.visible]);
    hidden.forEach(([m]) => { m.visible = false; });
    try { inner(...args); } finally { hidden.forEach(([m, v]) => { m.visible = v; }); }
  };
  composer.addPass(gtao);
}
composer.addPass(new OutputPass());
function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
  composer.setPixelRatio(renderer.getPixelRatio()); composer.setSize(w, h);
  for (const L of Object.values(LAYERS)) L.mat.uniforms.uViewport.value.set(w, h);
}
addEventListener("resize", resize); resize();
const ease = (t) => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2);
let lastSort = 0, lastAerial = null;
const _look = new THREE.Vector3();
function nearestU(p) { let b = 1e18, k = 0; P.forEach((q, i) => { const d = (q.x - p.x) ** 2 + (q.z - p.z) ** 2; if (d < b) { b = d; k = i; } }); return k; }
function frame(now) {
  if (fly) {
    const t = Math.min(1, (now - fly.t0) / fly.ms), k = ease(t);
    camera.position.lerpVectors(fly.e0, fly.e1, k); controls.target.lerpVectors(fly.t0v, fly.t1, k);
    if (t >= 1) fly = null;
  }
  if (drive) {
    drive.u += 0.045; if (drive.u >= P.length - 2) stopDrive();
    else { const [e, t] = streetView(drive.u, { lift: 0.6, back: 0, pitch: 2 }); camera.position.copy(e); controls.target.copy(t); }
  }
  controls.update();
  camera.updateMatrixWorld();
  const aerial = camera.position.y > 45;                  // map overlays only from above; at street level they clutter
  if (aerial !== lastAerial) { lastAerial = aerial; overlay.children.forEach((o) => { if (o.userData.aerial) o.visible = aerial; }); }
  // the splat is one eastbound drive: it holds up looking ahead, not looking back. Looking against the drive (or from
  // above 35 m) it fades out and the drawn viaduct, road and buildings take over.
  const high = camera.position.y > 35;
  camera.getWorldDirection(_look); _look.y = 0; _look.normalize();
  const fwd = pathAt(nearestU(camera.position)).f, c = _look.dot(fwd);
  const fade = high ? 0 : THREE.MathUtils.smoothstep(c, -0.45, 0.15);
  for (const k of ["today", "prop"]) { LAYERS[k].mat.uniforms.uFade.value = fade; LAYERS[k].mesh.visible = fade > 0.02 && mode === k; }
  if (VIADUCT_NEAR) VIADUCT_NEAR.visible = fade < 0.5;
  placeSun(controls.target, camera.position.y > 360);
  dockRings.forEach((ring, i) => {
    ring.material.opacity = motion.matches ? 0.35 : 0.32 + 0.16 * Math.sin(now / 700 + i * 0.7);
  });
  const L = LAYERS[mode];
  if (now - lastSort > 80) { L.sort(camera); lastSort = now; }
  composer.render();
  drawLabels(); drawMeasure();
  requestAnimationFrame(frame);
}
camera.position.set(-620, 760, 380); controls.target.set(60, 0, -60);
$("scene-sun").max = Math.max(0, sunTrack.length - 1);
$("scene-sun").disabled = !sunTrack.length;
$("scene-sun").addEventListener("input", () => { setSun(Number($("scene-sun").value)); colorBuildings(); });
$("building-mode").disabled = !ACCESS;
$("building-mode").addEventListener("change", colorBuildings);
setSun(sunTrack.findIndex(([time]) => time === (QS.get("time") || "13:30")));
drawOverlay();
setMode("today");
goChapter(CH.some((c) => c.id === QS.get("ch")) ? QS.get("ch") : "catch");
$("load").remove();
requestAnimationFrame(frame);
window.__scene = { THREE, renderer, scene, camera, controls, LAYERS, S, flyTo, streetView, goChapter, setMode };
