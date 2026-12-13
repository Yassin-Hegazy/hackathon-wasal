// WASL showcase: reads Contract B (data/wasl_results.json), the street layer and the business case. No build step.
"use strict";

const CAT = {
  crossing: { color: "var(--crossing)", hex: "#c8423b", name: "Crossing" },
  shade: { color: "var(--shade)", hex: "#2f7d4f", name: "Shade" },
  sidewalk: { color: "var(--sidewalk)", hex: "#36618f", name: "Ramp / sidewalk kit" },
  micromobility: { color: "var(--micromobility)", hex: "#7a55b0", name: "Scooter dock" },
  lighting: { color: "var(--lighting)", hex: "#d98218", name: "Night lighting" },
  shuttle: { color: "var(--shuttle)", hex: "#009688", name: "EV shuttle loop" },
};
const ROUTE = "#0f7c8c";
const EV_ROUTE = "#009688";
const SAFETY_BAND = { safe: "#2f8f6b", risk: "#e0a43a", danger: "#d96b27", grave_danger: "#b8292f" };
const egp = (x) => (x == null ? "–" : "EGP " + Math.round(x).toLocaleString("en-US"));
const egpShort = (x) => x >= 1e6 ? `${+(x / 1e6).toFixed(2)}M` : `${Math.round(x / 1e3)}k`;
const num = (x, d = 0) => (x == null ? "–" : Number(x).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }));
const $ = (id) => document.getElementById(id);

async function getJSON(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

const TIMES = ["08:00", "13:30", "19:30"];
const SHADE_LENSES = ["sigma_08", "sigma_13", "sigma_19"];
const state = { tier: null, lens: "sigma_13", base: "light", scenario: "monorail", time: 1,
                catchment: false, shadows: false, policy: "balanced", pinMode: false, pinKind: "dark" };
const citizenPins = [];
const shadowFiles = new Map();
let R, MONORAIL, HUB, ACCESS, BC, STREETS, INC, ZONES, map, layers = {}, sweep = null;

async function main() {
  const optional = (path) => getJSON(path).catch(() => null);
  [MONORAIL, STREETS, BC, HUB, ACCESS] = await Promise.all([
    getJSON("data/wasl_results.json"), getJSON("data/streets.geojson"), optional("data/business_case.json"),
    optional("data/wasl_hub.json"), optional("data/catchment.json")
  ]);
  R = MONORAIL;
  [INC, ZONES] = await Promise.all([optional("data/inclusion.json"), optional("data/safety_zones.geojson")]);
  if (HUB?.meta.generated_at !== R.meta.generated_at) HUB = null;
  if (ACCESS?.generated_at !== R.meta.generated_at) ACCESS = null;
  if (R.meta.synthetic) $("synthetic-banner").hidden = false;
  $("station-name").textContent = R.meta.station_name || "the station";
  state.tier = R.meta.headline_budget_egp || R.budgets[Math.floor(R.budgets.length / 2)].budget_egp;
  try { initMap(); } catch (e) {          // e.g. the Leaflet CDN is blocked: keep the panel working
    console.error(e); map = null;
    $("map").innerHTML = `<p class="note" style="padding:16px">The map couldn't load (no connection to the map library). The numbers on the right still work.</p>`;
  }
  initTiers();
  initScenario();
  initPolicy();
  initPinTool();
  initAdaScanner();
  initAssumptions();
  initVideo();
  initConcepts();
  initTransit();
  initFare();
  initPilot();
  initScooter();
  initTerrain();
  initCanopy();
  render();
}

// ---------------------------------------------------------------- map
function initMap() {
  map = L.map("map", { zoomControl: false, attributionControl: true, zoomSnap: 0.5 }).setView([R.meta.lat, R.meta.lon], 16);
  L.control.zoom({ position: window.innerWidth < 900 ? "bottomright" : "topleft" }).addTo(map);
  layers.light = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, className: "calm-tiles", attribution: "© OpenStreetMap contributors" }).addTo(map);
  layers.sat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 19, attribution: "Imagery © Esri, Maxar, Earthstar Geographics" });
  layers.zones = L.layerGroup().addTo(map);
  layers.streets = L.layerGroup().addTo(map);
  map.createPane("wasl-shadows").style.zIndex = 350;
  map.createPane("wasl-catchment").style.zIndex = 390;
  layers.shadowCanvas = L.canvas({ pane: "wasl-shadows" });
  layers.catchmentCanvas = L.canvas({ pane: "wasl-catchment" });
  layers.shadows = L.layerGroup().addTo(map);
  layers.catchment = L.layerGroup().addTo(map);
  layers.cuts = L.layerGroup().addTo(map);
  layers.cands = L.layerGroup().addTo(map);
  layers.route = L.layerGroup().addTo(map);
  layers.pins = L.layerGroup().addTo(map);
  L.circleMarker([R.meta.lat, R.meta.lon], { radius: 8, color: "#fff", weight: 3, fillColor: "#1b2230", fillOpacity: 1 })
    .bindTooltip(R.meta.station_name || "Station", { permanent: true, direction: "right", className: "fix-label", offset: [8, 0] })
    .addTo(map);
  document.querySelectorAll("[data-base]").forEach((b) => b.addEventListener("click", () => {
    state.base = b.dataset.base;
    document.querySelectorAll("[data-base]").forEach((x) => x.classList.toggle("on", x === b));
    if (state.base === "sat") { map.removeLayer(layers.light); layers.sat.addTo(map); }
    else { map.removeLayer(layers.sat); layers.light.addTo(map); }
    layers.sat.bringToBack(); layers.light.bringToBack();
  }));
  $("lens").addEventListener("change", (e) => {
    state.lens = e.target.value;
    const index = SHADE_LENSES.indexOf(state.lens);
    if (index >= 0) setMapTime(index);
    else drawStreets();
  });
  if (ACCESS) initMapAnalysis();
  drawStreets();
  const b = ACCESS ? L.latLngBounds(ACCESS.buildings.map(([lon, lat]) => [lat, lon])) : L.geoJSON(STREETS).getBounds();
  if (b.isValid()) map.fitBounds(b.pad(0.08));
}

function initMapAnalysis() {
  $("map-analysis").hidden = false;
  $("map-time").addEventListener("input", (e) => setMapTime(Number(e.target.value)));
  $("show-shadows").disabled = !R.shadows?.computed;
  for (const [id, key, draw] of [["show-shadows", "shadows", drawShadows], ["show-catchment", "catchment", drawCatchment]]) {
    $(id).addEventListener("click", () => {
      state[key] = !state[key];
      $(id).classList.toggle("on", state[key]);
      $(id).setAttribute("aria-pressed", String(state[key]));
      draw();
      if (key === "catchment") drawStreets();
      drawLegend();
    });
  }
  $("map-play").addEventListener("click", () => {
    if (sweep !== null) { stopSweep(); return; }
    if (!state.shadows && !$("show-shadows").disabled) $("show-shadows").click();
    setMapTime(0);
    $("map-play").textContent = "Pause sweep";
    $("map-play").setAttribute("aria-pressed", "true");
    sweep = setInterval(() => {
      if (state.time === TIMES.length - 1) stopSweep();
      else setMapTime(state.time + 1);
    }, 1550);
  });
}

function stopSweep() {
  clearInterval(sweep);
  sweep = null;
  $("map-play").textContent = "Play sweep";
  $("map-play").setAttribute("aria-pressed", "false");
}

function setMapTime(index) {
  state.time = index;
  state.lens = SHADE_LENSES[index];
  $("lens").value = state.lens;
  $("map-time").value = index;
  $("map-time").setAttribute("aria-valuetext", TIMES[index]);
  $("map-time-label").value = TIMES[index];
  drawStreets();
  drawShadows();
  drawCatchment();
  post3d(undefined, TIMES[index]);
}

async function drawShadows() {
  if (!map) return;
  layers.shadows.clearLayers();
  if (!state.shadows) return;
  const frame = state.time;
  if (!shadowFiles.has(frame)) {
    shadowFiles.set(frame, getJSON(`data/shadows_${TIMES[frame].replace(":", "")}.geojson`).catch(() => null));
  }
  const layer = await shadowFiles.get(frame);
  if (layer && state.shadows && frame === state.time && !layers.shadows.getLayers().length) {
    L.geoJSON(layer, { renderer: layers.shadowCanvas, pane: "wasl-shadows", interactive: false,
      style: { stroke: false, fillColor: "#394867", fillOpacity: 0.13 } }).addTo(layers.shadows);
  }
}

function drawCatchment() {
  if (!map) return;
  layers.catchment.clearLayers();
  if (!ACCESS || !state.catchment) return;
  const base = ACCESS.base[state.time];
  const times = ACCESS.modes[state.scenario]?.[state.tier]?.[state.time];
  if (!times) return;
  ACCESS.buildings.forEach(([lon, lat, residents], i) => {
    const reached = residents > 0 && times[i] != null && times[i] <= ACCESS.threshold;
    const unlocked = reached && (base[i] == null || base[i] > ACCESS.threshold);
    L.circleMarker([lat, lon], { radius: unlocked ? 4 : residents ? 2.1 : 1.6, stroke: false,
      fillColor: unlocked ? "#008c73" : reached ? "#52727c" : "#657383",
      fillOpacity: unlocked ? 0.9 : reached ? 0.55 : 0.28, interactive: false,
      renderer: layers.catchmentCanvas, pane: "wasl-catchment" }).addTo(layers.catchment);
  });
}

function shadeColor(s) {           // 0 = full sun (warm) -> 1 = fully shaded (cool)
  const a = [214, 118, 42], z = [64, 110, 160];
  const t = Math.max(0, Math.min(1, s));
  return `rgb(${a.map((v, i) => Math.round(v + (z[i] - v) * t)).join(",")})`;
}
const LTS = { 1: "#3b8f5a", 2: "#8bbf6a", 3: "#e0a43a", 4: "#c8423b" };

function drawStreets() {
  if (!map) return;
  layers.streets.clearLayers();
  layers.zones.clearLayers();
  layers.cuts.clearLayers();
  const lens = state.lens;
  if (lens === "cpted" && ZONES) {
    L.geoJSON(ZONES, {
      filter: (f) => f.properties.kind === "social",
      style: (f) => ({
        color: f.properties.severity === "grave" ? "#b8292f" : "#d98218",
        weight: 1,
        fillOpacity: f.properties.severity === "grave" ? 0.24 : 0.14,
      }),
      onEachFeature: (f, l) => l.bindTooltip(`CPTED ${f.properties.zone_id}: ${f.properties.reason}`, { sticky: true }),
    }).addTo(layers.zones);
  }
  L.geoJSON(STREETS, {
    style: (f) => {
      const p = f.properties;
      const major = p.lts >= 4;
      let color = lens === "lts" ? LTS[p.lts] || "#999" : shadeColor(p[lens] ?? p.sigma_13);
      let weight = state.catchment ? (major ? 3 : 2) : (major ? 5 : 3);
      if (lens === "cpted") color = SAFETY_BAND[p.social_band] || "#888";
      else if (lens === "wheelchair") {
        if (p.crossing_type === "footbridge" || p.highway === "steps") { color = "#9e1c24"; weight = 4; }
        else if (p.lts === 1 && !p.crossing_type) { color = "#2f8f6b"; weight = 4; }
        else if (p.lts >= 4) { color = "#e0a43a"; weight = 4; }
        else { color = "#d64545"; weight = 2.6; }
      }
      return { color, weight, opacity: state.catchment ? 0.53 : 0.9,
               dashArray: p.crossing_type === "jaywalk" ? "2 6" : null, lineCap: "round" };
    },
    onEachFeature: (f, l) => {
      const p = f.properties;
      l.bindTooltip(`${p.highway}${p.crossing_type ? " · " + p.crossing_type : ""} · LTS ${p.lts}` +
        ` · night ${p.social_band} / dogs ${p.dog_band}` +
        ` · shade 08:00 ${Math.round(p.sigma_08 * 100)}% / 13:30 ${Math.round(p.sigma_13 * 100)}% / 19:30 ${Math.round(p.sigma_19 * 100)}%`,
        { sticky: true });
    },
  }).addTo(layers.streets);
  if (lens === "wheelchair" && INC && INC.wheelchair_bottlenecks) {
    for (const b of INC.wheelchair_bottlenecks.bottlenecks || []) {
      const ll = b.coords_wgs84.map(([x, y]) => [y, x]);
      L.polyline(ll, { color: "#ff2e4c", weight: 10, opacity: 0.38 }).addTo(layers.cuts);
      L.circleMarker([b.lat, b.lon], { radius: 8, color: "#fff", weight: 2, fillColor: "#b8292f", fillOpacity: 0.95 })
        .bindTooltip(`<b>${b.id} Barrier Choke-Point</b><br>${b.reason}`, { sticky: true })
        .addTo(layers.cuts);
    }
  }
  drawLegend();
}

function drawLegend() {
  const lens = state.lens;
  let h = "";
  if (lens === "lts") {
    h += `<b>Scooter stress</b>` + [1, 2, 3, 4].map((k) =>
      `<div class="row"><span class="sw" style="background:${LTS[k]}"></span>LTS ${k}${k <= 2 ? " · scooter-safe" : k === 4 ? " · arterial, blocked" : ""}</div>`).join("");
  } else if (lens === "cpted") {
    h += `<b>Night safety (19:30 CPTED)</b>
      <div class="row"><span class="sw" style="background:${SAFETY_BAND.safe}"></span>Safe · eyes-on-street / lit</div>
      <div class="row"><span class="sw" style="background:${SAFETY_BAND.risk}"></span>Risk · low density, unlit</div>
      <div class="row"><span class="sw" style="background:${SAFETY_BAND.danger}"></span>Danger · isolated frontage</div>
      <div class="row"><span class="sw" style="background:${SAFETY_BAND.grave_danger}"></span>Grave danger · women avoid</div>`;
  } else if (lens === "wheelchair") {
    h += `<b>Wheelchair &amp; ADA access</b>
      <div class="row"><span class="sw" style="background:#2f8f6b"></span>Continuous step-free path</div>
      <div class="row"><span class="sw" style="background:#e0a43a"></span>Exposed arterial verge</div>
      <div class="row"><span class="sw" style="background:#d64545"></span>Blocked · fragmented ramps</div>
      <div class="row"><span class="dot" style="background:#b8292f"></span>Barrier-cut choke-point</div>`;
  } else {
    const t = { sigma_08: "08:00", sigma_13: "13:30", sigma_19: "19:30" }[lens];
    const sh = R.shadows && R.shadows.times && R.shadows.times[t];
    h += `<b>Shade at ${t}</b>${sh ? ` <span style="color:var(--ink-3)">(sun ${sh.elevation_deg}° up)</span>` : ""}
      <div class="ramp" style="background:linear-gradient(90deg, ${shadeColor(0)}, ${shadeColor(1)})"></div>
      <div class="row" style="justify-content:space-between"><span>full sun</span><span>shaded</span></div>`;
  }
  if (state.catchment) h += `<div class="reach-key"><b>15-min monorail reach · ${TIMES[state.time]}</b>
    <div class="row"><span class="dot" style="background:#008c73"></span>Newly within reach</div>
    <div class="row"><span class="dot" style="background:#52727c"></span>Already within reach</div></div>`;
  h += `<div class="lg-fixes"><b class="span">Fixes (solid = in the plan)</b>` + Object.values(CAT).map((c) =>
    `<div class="row"><span class="dot" style="background:${c.hex}"></span>${c.name}</div>`).join("") +
    `<div class="row span"><span class="sw" style="background:${ROUTE}"></span>Route to the station</div>` +
    `<div class="row span"><span class="sw" style="background:repeating-linear-gradient(90deg,#999 0 4px,transparent 4px 7px)"></span>Excluded in site review</div></div>`;
  $("legend").innerHTML = h;
}

function candLatLngs(c) {
  const line = c.connector_wgs84 || c.coords_wgs84;          // docks: the full street path of the connector
  if (line && line.length > 1) return line.map(([x, y]) => [y, x]);
  return null;
}

function drawCandidates(tier, activeSelected, activeRoutes) {
  if (!map) return;
  layers.cands.clearLayers(); layers.route.clearLayers();
  const picked = new Set(activeSelected || tier.wasl_selected), naive = new Set(tier.naive_selected);
  const recipe = new Map((BC ? BC.cost_check : []).map((r) => [r.id, r]));
  for (const c of R.candidates) {
    const cat = CAT[c.category] || { hex: "#777", name: c.category };
    const on = picked.has(c.id);
    const rej = !c.audit_pass;
    const color = rej ? "#9aa1ab" : cat.hex;
    const rc = recipe.get(c.id);
    const pop = `<h4>${c.id} · ${c.title}</h4>
      ${rej ? `<div class="rej">Excluded in site review</div>` : ""}
      <div>${c.civil_spec || ""}</div>
      ${c.site_checked === false || /^Desk estimate|desk estimate/.test(c.audit_evidence || "") ? `<div class="rej" style="background:#fff4d6;color:#6b4b00">Desk estimate · not site-checked</div>` : ""}
      <div style="margin-top:4px;color:var(--ink-2)">${c.audit_evidence || ""}</div>
      <div style="margin-top:6px">Engine cost ${egp(c.cost_egp)}${rc && rc.recipe_base ? ` · bottom-up ${egp(rc.recipe_base)}` : ""}</div>
      <div style="color:var(--ink-3)">Buyer: ${c.target_funder || "–"}</div>
      ${on ? `<div style="margin-top:4px"><b style="color:${ROUTE}">In active bundle</b></div>` : naive.has(c.id) ? `<div style="margin-top:4px">In the naive bundle</div>` : ""}`;
    const ll = candLatLngs(c);
    let lyr;
    if (ll) {
      lyr = L.polyline(ll, { color, weight: on ? 9 : 4.5, opacity: on ? 1 : 0.45, dashArray: rej ? "4 6" : null, lineCap: "round" });
    } else {
      lyr = L.circleMarker([c.lat, c.lon], { radius: on ? 9 : 6, color: "#fff", weight: 2, fillColor: color,
        fillOpacity: on ? 1 : 0.55, dashArray: rej ? "3 3" : null });
    }
    lyr.bindPopup(pop);
    if (on) lyr.bindTooltip(c.id, { permanent: true, direction: "top", className: "fix-label", offset: [0, -6] });
    lyr.addTo(layers.cands);
    // Draw hail-and-ride loop stops for active Accessible EV Shuttles
    if (on && c.category === "shuttle" && c.hub_coords_wgs84) {
      for (const [hx, hy] of c.hub_coords_wgs84) {
        L.circleMarker([hy, hx], { radius: 4.5, color: "#fff", weight: 1.5, fillColor: EV_ROUTE, fillOpacity: 0.95 })
          .bindTooltip(`${c.id} hail-and-ride accessible EV stop`, { sticky: true })
          .addTo(layers.cands);
      }
    }
    c._layer = lyr;
  }
  for (const f of activeRoutes || tier.connector_routes_geojson || []) {
    const ll = f.geometry.coordinates.map(([x, y]) => [y, x]);
    const isEv = f.properties.mode === "ev-shuttle";
    L.polyline(ll, { color: "#fff", weight: 9, opacity: 0.9 }).addTo(layers.route);
    L.polyline(ll, { color: isEv ? EV_ROUTE : ROUTE, weight: 4.5, opacity: 1, dashArray: isEv ? "10 6" : null })
      .bindTooltip(isEv && f.properties.cycle_min
        ? `${f.properties.from} · ${num(f.properties.cycle_min, 1)} min cycle · ${num(f.properties.wait_min, 1)} min wait · ${num(f.properties.seats_per_hour, 1)} seats/h`
        : `${f.properties.from} → station by ${f.properties.mode}: ${num(f.properties.minutes, 1)} min`, { sticky: true })
      .addTo(layers.route);
  }
  layers.route.eachLayer((l) => l.bringToBack && 0);
}

// ---------------------------------------------------------------- panel
function initTiers() {
  const box = $("tiers");
  box.replaceChildren();
  for (const t of R.budgets) {
    const b = document.createElement("button");
    b.textContent = egpShort(t.budget_egp);
    b.title = egp(t.budget_egp);
    b.dataset.tier = t.budget_egp;
    b.addEventListener("click", () => { state.tier = t.budget_egp; render(); });
    box.appendChild(b);
  }
}

function initScenario() {
  if (!HUB) return;
  const box = $("scenario");
  box.hidden = false;
  box.addEventListener("click", (event) => {
    const scenario = event.target.closest("[data-scenario]")?.dataset.scenario;
    if (!scenario || scenario === state.scenario) return;
    state.scenario = scenario;
    R = scenario === "hub" ? HUB : MONORAIL;
    box.querySelectorAll("button").forEach((b) => {
      const active = b.dataset.scenario === scenario;
      b.classList.toggle("on", active);
      b.setAttribute("aria-pressed", String(active));
    });
    $("scenario-note").hidden = scenario !== "hub";
    $("scenario-note").textContent = "Bus demand is assumed equal to monorail demand, split between the two directions.";
    document.querySelectorAll(".duel .unit").forEach((el) => {
      el.textContent = scenario === "hub" ? "modelled new daily transit trips" : "modelled new daily riders";
    });
    initAssumptions();
    render();
  });
}

function renderBudgetCurve() {
  const curve = $("budget-curve");
  const tiers = R.budgets;
  if (curve.dataset.scenario !== state.scenario) {
    curve.dataset.scenario = state.scenario;
    const low = tiers[0].budget_egp, high = tiers[tiers.length - 1].budget_egp;
    const peak = Math.max(1, ...tiers.map((tier) => tier.wasl_unlocked_riders));
    const points = tiers.map((tier) => [5 + 90 * (tier.budget_egp - low) / Math.max(1, high - low),
      82 - 63 * tier.wasl_unlocked_riders / peak]);
    curve.innerHTML = `<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <path d="M5 82 H95" class="budget-axis"/>
      <polyline points="${points.map((p) => p.join(",")).join(" ")}" class="budget-line"/></svg>`;
    tiers.forEach((tier, i) => {
      const b = document.createElement("button");
      const label = `${egpShort(tier.budget_egp)} · +${num(tier.wasl_unlocked_riders)}`;
      b.type = "button";
      b.className = "budget-point";
      b.dataset.tier = tier.budget_egp;
      b.style.left = `${points[i][0]}%`;
      b.style.top = `${points[i][1]}%`;
      b.title = label;
      b.setAttribute("aria-label", label + (R.pareto_knee?.budget_egp === tier.budget_egp ? " · budget knee" : ""));
      b.classList.toggle("knee", R.pareto_knee?.budget_egp === tier.budget_egp);
      b.addEventListener("click", () => { state.tier = tier.budget_egp; render(); });
      curve.appendChild(b);
    });
  }
  curve.querySelectorAll("button").forEach((b) => {
    const active = Number(b.dataset.tier) === state.tier;
    b.classList.toggle("on", active);
    b.setAttribute("aria-pressed", String(active));
  });
}

// Plain-language titles for the panel lists (popups keep the engine's full title).
function shortTitle(c) {
  const t = c.title.replace(/^.*? - /, "");
  const km = (m) => `${(Number(m) / 1000).toFixed(1)} km`;
  let m;
  if ((m = t.match(/^Accessible EV Micro-Shuttle Loop (\d+) \((\d+) stops, (\d+) m/))) return `Accessible EV shuttle loop ${m[1]}: ${m[2]} stops, ${km(m[3])}`;
  if ((m = t.match(/^E-scooter dock (\d+) \+ (\d+) m protected connector/))) return `Scooter dock ${m[1]} + ${km(m[2])} protected lane to the station`;
  if ((m = t.match(/^Sidewalk section \d+ of (ADA-\d+) \((\d+) m\)/))) return `Ramp kit: ${m[2]} m of step-free sidewalk (${m[1]})`;
  if ((m = t.match(/^Sidewalk section \d+ of (SW-\d+) \((\d+) m\)/))) return `${m[2]} m of continuous sidewalk (${m[1]})`;
  if ((m = t.match(/^Shade section \d+ of (SH-\d+) \((\d+) m\)/))) return `${m[2]} m of shade canopy (${m[1]})`;
  return t;
}

function fixList(el, ids) {
  el.innerHTML = "";
  if (!ids.length) { el.innerHTML = `<li class="empty">Nothing fits</li>`; return; }
  const byId = new Map(R.candidates.map((c) => [c.id, c]));
  for (const id of ids) {
    const c = byId.get(id);
    if (!c) continue;                                  // stale id from another run: skip, don't break the page
    const li = document.createElement("li");
    li.innerHTML = `<span class="chip" style="background:${(CAT[c.category] || {}).hex || "#777"}"></span>
      <span class="id">${id}</span><span class="t">${shortTitle(c)}</span>`;
    li.tabIndex = 0; li.setAttribute("role", "button"); li.title = "Show on the map";
    li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); li.click(); } });
    li.addEventListener("click", () => { if (map && c._layer) { c._layer.openPopup(); map.panTo(c._layer.getBounds ? c._layer.getBounds().getCenter() : c._layer.getLatLng()); } });
    el.appendChild(li);
  }
}

function activePolicyData(tier) {
  if (state.scenario !== "monorail") return null;          // policy frontiers are computed for the monorail run
  if (!INC || !INC.equity_frontiers || !INC.equity_frontiers.tiers) return null;
  const row = INC.equity_frontiers.tiers[String(tier.budget_egp)];
  return row ? row[state.policy] || row.balanced : null;
}

function render() {
  const tier = R.budgets.find((t) => t.budget_egp === state.tier);
  const pol = activePolicyData(tier);
  const selected = pol ? pol.selected : tier.wasl_selected;
  const cost = pol ? pol.cost_egp : tier.wasl_cost_egp;
  const riders = pol ? pol.unlocked_riders : tier.wasl_unlocked_riders;
  const routes = pol ? pol.connector_routes_geojson : tier.connector_routes_geojson;
  const access15 = pol ? pol.access_15m_pct : tier.access_15m_pct;

  document.querySelectorAll("#tiers button").forEach((b) => b.classList.toggle("on", +b.dataset.tier === state.tier));
  renderBudgetCurve();
  document.querySelectorAll("#policy-modes button").forEach((b) => b.classList.toggle("on", b.dataset.policy === state.policy));
  $("tier-note").textContent = `${egp(tier.budget_egp)} to spend. WASL spends ${egp(cost)}.` +
    (!pol && tier.wasl_shared_savings_egp ? ` Shared connector savings: ${egp(tier.wasl_shared_savings_egp)}.` : "") +
    (R.pareto_knee?.budget_egp === tier.budget_egp ? " Further spending adds fewer riders per pound." : "");
  if (pol && INC.equity_frontiers.modes[state.policy]) $("policy-note").textContent = INC.equity_frontiers.modes[state.policy].desc;
  $("wasl-riders").textContent = num(riders);
  $("naive-riders").textContent = num(tier.naive_unlocked_riders);
  fixList($("wasl-fixes"), selected);
  const sameFixes = selected.length && [...selected].sort().join("|") === [...tier.naive_selected].sort().join("|");
  if (sameFixes) $("naive-fixes").innerHTML = '<li class="empty">Same selection</li>';
  else fixList($("naive-fixes"), tier.naive_selected);
  const v = pol ? (tier.naive_unlocked_riders > 0 ? 100 * (riders - tier.naive_unlocked_riders) / tier.naive_unlocked_riders : null)
                : tier.vs_naive_pct;
  $("verdict").innerHTML = !selected.length ? "No useful fix fits this budget."
    : state.policy === "equity_first" && pol
      ? `<b>No one left behind:</b> part of the budget moves to step-free shuttles, ramp kits and lighting for wheelchair users and women after dark (${v >= 0 ? "+" : ""}${num(v, 1)}% riders vs one-at-a-time).`
    : v > 0.1 ? `At this budget cap, WASL projects <b>${num(v, 1)}% more ${state.scenario === "hub" ? "trips" : "riders"}</b> than the one-at-a-time rule.`
    : v < -0.1 ? "This plan prioritizes access for the groups weighted in the objective."
    : "Both methods project the same gain at this budget.";
  drawCandidates(tier, selected, routes);
  drawCatchment();
  renderAccess(tier, access15);
  renderInclusion(tier, pol);
  post3d();
  renderSynergy(tier);
  $("money-block").hidden = state.scenario === "hub";
  if (state.scenario === "monorail") renderMoney(tier);
  renderRobust(tier);
}

function bars(rows, max) {
  return `<div class="bars">${rows.map((r) => `<div class="bar ${r.cls || ""}"><span class="lab" title="${r.lab}">${r.lab}</span>
    <span class="track"><span class="fill" style="width:${max ? (100 * r.v / max).toFixed(1) : 0}%"></span></span>
    <span class="val">${num(r.v)}</span></div>`).join("")}</div>`;
}

function renderSynergy(tier) {
  const joint = tier.wasl_unlocked_riders;
  const difference = tier.synergy_bonus_riders || 0;
  const rows = [{ lab: "Fixes scored alone", v: joint - difference, cls: "sum" },
    { lab: "Bundle scored jointly", v: joint, cls: "joint" }];
  const max = Math.max(...rows.map((r) => r.v));
  const unit = state.scenario === "hub" ? "daily trips" : "daily riders";
  $("synergy-title").textContent = "How the selected fixes interact";
  $("synergy-note").textContent = `Modeled new ${unit}`;
  $("synergy").innerHTML = bars(rows, max) + (difference < 0
    ? `<p class="note">The selected fixes serve overlapping areas. Joint gain is ${num(-difference, 1)} fewer ${unit} than the standalone gains added up.</p>`
    : `<p class="note">Joint gain adds ${num(difference, 1)} ${unit} beyond the standalone gains.</p>`);
}

function renderAccess(tier, overrideAccess) {
  const box = $("access"), a0 = R.baseline.access_15m_pct || {}, a1 = overrideAccess || tier.access_15m_pct || {};
  const rows = [["std_08", "Commuter, 08:00"], ["std_13", "Commuter, 13:30 heat"], ["fem_19", "Woman, 19:30 after dark"], ["whl_13", "Wheelchair / elderly, 13:30"]]
    .filter(([k]) => k in a0 && k in a1);
  box.innerHTML = rows.length ? `<dl class="kv">${rows.map(([k, lab]) =>
    `<dt>${lab}</dt><dd>${num(a0[k], 1)}% → <b>${num(a1[k], 1)}%</b></dd>`).join("")}</dl>
    <p class="note">The 15-minute threshold uses modeled travel time. The effect of proposed evening lighting is a planning assumption. Switch the policy priority above to compare.</p>` : "";
  $("access-block").hidden = !rows.length;
}

// ---------------------------------------------------------------- Inclusion, Equity, ADA Scanner & Citizen Pinning
function initPolicy() {
  if (!INC || !INC.equity_frontiers) return;
  $("policy-wrap").hidden = false;
  $("policy-modes").addEventListener("click", (e) => {
    const p = e.target.dataset.policy;
    if (!p) return;
    state.policy = p;
    render();
  });
}

function renderInclusion(tier, pol) {
  if (!INC) return;
  $("inclusion-block").hidden = false;
  const trow = INC.equity_frontiers && INC.equity_frontiers.tiers[String(tier.budget_egp)];
  if (pol && trow) {
    const bEq = INC.equity_frontiers.baseline_equity_ratios;
    const er = pol.equity_ratios;
    const eqMode = trow.equity_first;
    const ridMode = trow.ridership;
    const trade = trow.tradeoff_vs_ridership_pct;
    $("equity-scorecard").innerHTML = `
      <p class="note" style="margin-bottom:8px">Each group's 15-minute reach as a share of the morning commuter's (100% = the same reach).</p>
      <div class="eq-cards">
        <div class="eq-card">
          <div class="eq-k">Women after dark</div>
          <div class="eq-v">${num(er.women_to_morning_ratio * 100, 0)}%</div>
          <div class="eq-s">Today ${num(bEq.women_to_morning_ratio * 100, 0)}% · +${num(pol.unlocked_by_persona.evening_female)} women a day</div>
        </div>
        <div class="eq-card">
          <div class="eq-k">Wheelchair users</div>
          <div class="eq-v">${num(er.wheelchair_to_morning_ratio * 100, 0)}%</div>
          <div class="eq-s">Today ${num(bEq.wheelchair_to_morning_ratio * 100, 0)}% · +${num(pol.unlocked_by_persona.wheelchair)} riders a day</div>
        </div>
      </div>
      <div class="eq-tradeoff">
        <b>At EGP ${egpShort(tier.budget_egp)}, "No one left behind"</b> gets women after dark to
        <b>${num(eqMode.access_15m_pct.fem_19, 1)}%</b> and wheelchair users to <b>${num(eqMode.access_15m_pct.whl_13, 1)}%</b>
        within 15 minutes, and adds ${num(eqMode.equity_unlocked_riders)} riders a day from these two groups
        ("Max riders": ${num(ridMode.equity_unlocked_riders)}).
        ${Math.abs(trade) < 0.05 ? "Total riders stay the same." : `Total riders change by <b>${trade > 0 ? "+" : ""}${num(trade, 1)}%</b>.`}
      </div>`;
  }
  const wb = INC.wheelchair_bottlenecks;
  if (wb) {
    const cuts = (wb.bottlenecks || []).slice(0, 4);
    $("wheelchair-cuts").innerHTML = `
      <p class="note"><b>Where wheelchair routes break.</b> Only ${num(wb.summary.baseline_wheelchair_15m_pct, 1)}% of wheelchair users
        reach the station within 15 minutes today.
        ${wb.summary.n_fragmented_edges != null ? num(wb.summary.n_fragmented_edges) + " street links have an assumed ramp delay." : ""}
        These are the worst links. Each needs a site check. Click one to see it:</p>
      <ul class="cut-list">${cuts.map((c) => `
        <li data-lat="${c.lat}" data-lon="${c.lon}" data-id="${c.id}">
          <div class="cut-top"><span>${c.id} · ${num(c.length_m)} m choke-point</span><span>${egp(c.fix_cost_egp)}</span></div>
          <div class="cut-sub">${c.reason}</div>
        </li>`).join("")}</ul>`;
    $("wheelchair-cuts").querySelectorAll("li").forEach((li) => li.addEventListener("click", () => {
      if (!map) return;
      state.lens = "wheelchair"; $("lens").value = "wheelchair"; drawStreets();
      map.setView([+li.dataset.lat, +li.dataset.lon], 17);
    }));
  }
  const th = INC.thermal_audit;
  if (th && INC.cpted_summary) {
    const cs = INC.cpted_summary;
    const thNow = state.policy === "equity_first" ? th.equity_first_headline : th.balanced_headline;
    $("thermal-audit").innerHTML = `
      <p class="note" style="margin-top:10px"><b>Night safety (estimate).</b> ${cs.social_zones} isolated frontages and ${cs.dog_zones} vacant-land zones, estimated from building density and mapped shops (GlobalBuildingAtlas + OSM), not field-checked (${cs.grave_danger_edges} links in the worst band).</p>
      <p class="note"><b>Midday heat.</b> Commuters whose walk has more than ${num(th.threshold_m)} m of unbroken sun at 13:30:
        ${num(th.baseline.choice.pct_exposed_over_200m, 1)}% today, <b>${num(thNow.choice.pct_exposed_over_200m, 1)}%</b> with the
        EGP ${egpShort(INC.headline_budget_egp || 5e6)} plan (longest sunny stretch ${num(th.baseline.choice.mean_max_unbroken_sun_m)} m →
        <b>${num(thNow.choice.mean_max_unbroken_sun_m)} m</b> on average).</p>`;
  }
}

function initAdaScanner() {
  if (!INC || !INC.ada_scanner || !INC.ada_scanner.scans || !INC.ada_scanner.scans.length) return;
  const sc = INC.ada_scanner;
  $("ada-scan-sub").textContent = `${sc.method}. ${sc.scalability}`;
  const tabs = $("ada-scan-tabs"), view = $("ada-scan-view");
  let cur = 0;
  const show = () => {
    const s = sc.scans[cur];
    tabs.querySelectorAll("button").forEach((b, i) => b.classList.toggle("on", i === cur));
    view.innerHTML = `<div class="ada-card">
      <img src="${s.image}" alt="${s.title}">
      <div class="ada-meta">
        <div><span class="ada-fail">${s.status}</span><b>${s.title}</b></div>
        <div style="margin-top:3px"><b>Check:</b> ${s.ada_check}</div>
        <div><b>Measured:</b> ${s.measured}</div>
        <div><b>Prescribed fix:</b> ${s.fix_type}</div>
        <div style="color:var(--ink-3);margin-top:2px">${s.source}</div>
      </div></div>`;
  };
  sc.scans.forEach((s, i) => tabs.insertAdjacentHTML("beforeend", `<button data-i="${i}">Scan ${i + 1}</button>`));
  tabs.addEventListener("click", (e) => { if (e.target.dataset.i != null) { cur = +e.target.dataset.i; show(); } });
  show();
  $("ada-scan-block").hidden = false;
}

const PIN_META = {
  dark: { label: "Dark / Unsafe at Night", color: "#d98218", kind: "social", deduction: 7 },
  dogs: { label: "Stray Dogs Pack", color: "#8e44ad", kind: "dogs", deduction: 6 },
  ramp: { label: "Blocked Sidewalk / No Ramp", color: "#c8423b", kind: "wheelchair", deduction: 10 },
  cross: { label: "Dangerous Fast Crossing", color: "#b8292f", kind: "crossing", deduction: 8 },
};

function estimateAffected(lat, lon) {
  if (!INC || !INC.commuter_grid) return { commuters: 0, women: 0, wheelchair: 0 };
  const cosLat = Math.cos(lat * Math.PI / 180);
  let total = 0;
  for (const [glat, glon, comm] of INC.commuter_grid) {
    const dx = (glon - lon) * 111320 * cosLat, dy = (glat - lat) * 110540;
    if (dx * dx + dy * dy <= 250 * 250) total += comm;
  }
  return { commuters: total, women: Math.round(total * 0.9 * 0.23), wheelchair: Math.round(total * 0.1) };
}

function initPinTool() {
  const btn = $("pin-mode-btn"), drawer = $("pin-drawer");
  if (!btn || !drawer) return;
  const setPinMode = (on) => {
    state.pinMode = on;
    btn.classList.toggle("on", on);
    drawer.hidden = !on;
    if (map) map.getContainer().style.cursor = on ? "crosshair" : "";
  };
  btn.addEventListener("click", () => setPinMode(!state.pinMode));
  $("pin-close").addEventListener("click", () => setPinMode(false));
  $("pin-kinds").addEventListener("click", (e) => {
    if (!e.target.dataset.kind) return;
    state.pinKind = e.target.dataset.kind;
    $("pin-kinds").querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.kind === state.pinKind));
  });
  const renderPins = () => {
    $("pin-list").innerHTML = citizenPins.length
      ? citizenPins.map((p, i) => `<div class="pin-item"><b>#${i + 1} ${p.label}</b><br>
          ~${num(p.impact.commuters)} nearby commuters (${num(p.impact.women)} evening women · ${num(p.impact.wheelchair)} wheelchair/elderly)</div>`).join("")
      : `<div class="pin-hint" style="margin:0">No pins yet — click any street on the map.</div>`;
    $("pin-export").disabled = $("pin-clear").disabled = citizenPins.length === 0;
  };
  renderPins();
  if (map) {
    map.on("click", (ev) => {
      if (!state.pinMode) return;
      const meta = PIN_META[state.pinKind];
      const impact = estimateAffected(ev.latlng.lat, ev.latlng.lng);
      const pin = { lat: ev.latlng.lat, lon: ev.latlng.lng, ...meta, impact };
      citizenPins.push(pin);
      L.circle([pin.lat, pin.lon], { radius: 250, color: meta.color, weight: 1, dashArray: "4 4", fillOpacity: 0.08 }).addTo(layers.pins);
      L.circleMarker([pin.lat, pin.lon], { radius: 7, color: "#fff", weight: 2, fillColor: meta.color, fillOpacity: 1 })
        .bindPopup(`<b>Citizen Report: ${meta.label}</b><br>Within 250 m: ~${num(impact.commuters)} commuters<br>(${num(impact.women)} women at 19:30 · ${num(impact.wheelchair)} wheelchair/elderly)`)
        .addTo(layers.pins).openPopup();
      renderPins();
    });
  }
  $("pin-clear").addEventListener("click", () => { citizenPins.length = 0; if (layers.pins) layers.pins.clearLayers(); renderPins(); });
  $("pin-export").addEventListener("click", () => {
    const fc = {
      type: "FeatureCollection",
      features: citizenPins.map((p, i) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [p.lon, p.lat] },
        properties: { zone_id: `CITIZEN-${i + 1}`, kind: p.kind, deduction: p.deduction, verified: false,
          label: p.label, affected_commuters_250m: p.impact.commuters },
      })),
    };
    const blob = new Blob([JSON.stringify(fc, null, 2)], { type: "application/geo+json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "wasl_citizen_barriers.geojson"; a.click();
  });
}

function renderMoney(tier) {
  const box = $("money");
  const row = BC && BC.tiers.find((t) => t.budget_egp === tier.budget_egp);
  if (!row || !row.wasl_recipe) {
    box.innerHTML = `<p class="note">${BC ? "Nothing selected at this budget." : "Run scripts/05_business_case.py to add the business case."}</p>`;
    return;
  }
  const f = row.wasl_file, w = tier.wasl_metrics?.annual_expenses_egp != null ? f : row.wasl_recipe;
  const ratio = w.capex / f.capex;
  const warn = ratio > 1.5 ? `<div class="warnbox">Priced bottom-up (signals, paving, labour, design, 20% contingency) this bundle
    costs <b>${egp(w.capex)}</b>, ${num(ratio, 1)}× the engine's ${egp(f.capex)}. The numbers below use the bottom-up price.</div>` : "";
  const revised = tier.wasl_metrics?.annual_expenses_egp != null;
  const pb = revised ? (tier.payback_months == null ? null : tier.payback_months / 12) : w.operator_view.payback_years;
  box.innerHTML = warn + `<dl class="kv">
    <dt>Capital cost</dt><dd>${egp(w.capex)}</dd>
    <dt>Service and upkeep per year</dt><dd>${egp(w.om_per_year)}</dd>
    <dt>New fare money per year</dt><dd>${egp(w.benefits_per_year.fare)}</dd>
    <dt>Discounted operator payback</dt><dd class="hl">${pb == null ? "Unrecovered in 10 years" : num(pb, 1) + " years"}</dd>
    <dt>Benefit to society per pound (10 y)</dt><dd class="hl">${num(w.social_view.bcr, 1)}×</dd>
    <dt>Modeled CO₂ avoided</dt><dd>${num(w.co2_t_per_year)} t / year</dd>
    <dt>Cost per new daily rider</dt><dd>${egp(w.egp_per_daily_rider)}</dd>
    <dt>…the monorail itself, per rider</dt><dd>${egp(w.monorail_egp_per_daily_rider)}</dd>
  </dl>` + sensitivityTable(row);
}

function sensitivityTable(row) {
  const s = row.wasl_sensitivity;
  if (!s) return `<p class="note">Sensitivity is computed for the headline budget (${egp(BC.headline.budget_egp)}).</p>`;
  const label = { "capex_-25pct": "Costs −25%", "capex_+25pct": "Costs +25%", "riders_-25pct": "Riders −25%",
    "riders_+25pct": "Riders +25%", "worst_case_capex+25_riders-25": "Costs +25%, riders −25%",
    discount_6pct: "Discount rate 6%", discount_14pct: "Discount rate 14%", unit_costs_low: "Low unit-cost estimates",
    unit_costs_high: "High unit-cost estimates" };
  const rows = Object.entries(s).map(([k, v]) => `<tr><td>${label[k] || k}</td><td>${num(v.social_bcr, 1)}×</td>
    <td>${"operator_payback_years" in v ? (v.operator_payback_years == null ? "&gt;10 y" : num(v.operator_payback_years, 1) + " y") : "–"}</td></tr>`).join("");
  return `<table class="mini"><thead><tr><th>If…</th><th>Society per pound</th><th>Operator payback</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function renderRobust(tier) {
  const rb = R.robustness;
  if (!rb) { $("robust").innerHTML = ""; return; }
  const k = String(tier.budget_egp);
  const d = rb.demand_retention?.n_draws > 0 && rb.demand_retention.tiers[k];
  const c = rb.cost_retention && rb.cost_retention.tiers[k];
  const mr = tier.metric_ranges && tier.metric_ranges.wasl;
  $("robust").innerHTML = `<dl class="kv">
    ${d?.mean_riders_lost != null ? `<dt>Daily riders lost against the best evaluated plan, mean / 95th percentile</dt>
      <dd>${num(d.mean_riders_lost, 1)} / ${num(d.p95_riders_lost, 1)}</dd>` : ""}
    ${d ? `<dt>Same bundle when demand inputs move ±25% (${rb.demand_retention.n_draws} runs)</dt><dd>${num(d.exact_retention_pct)}%</dd>
          <dt>Re-selected objective meets or beats greedy</dt><dd>${num(d.wasl_ge_naive_pct)}%</dd>` : ""}
    ${c ? `<dt>Same bundle when each fix's price moves ±25% (${num(rb.cost_retention.n_draws)} runs)</dt><dd>${num(c.exact_retention_pct, 1)}%</dd>` : ""}
    ${mr && mr.co2_tons_year ? `<dt>CO₂ avoided, 5th–95th percentile</dt><dd>${num(mr.co2_tons_year.p5)}–${num(mr.co2_tons_year.p95)} t</dd>` : ""}
  </dl>`;
}

function initAssumptions() {
  const dl = $("assumptions");
  dl.replaceChildren();
  for (const [k, v] of Object.entries(R.assumptions || {})) {
    const val = typeof v.value === "object" ? JSON.stringify(v.value) : v.value;
    dl.insertAdjacentHTML("beforeend", `<dt>${k.replace(/_/g, " ")}: ${val}</dt><dd>${v.source || ""}</dd>`);
  }
}

// Before/after concept images (scripts/06_concepts.py). The panel stays hidden until web/data/concepts.json exists.
async function initConcepts() {
  let C;
  try { C = await getJSON("data/concepts.json"); } catch { return; }
  const ids = Object.keys(C);
  if (!ids.length) return;
  let cur = ids[0];
  const after = $("concept-img"), before = $("concept-before"), pick = $("concept-pick"), split = $("concept-split");
  const show = () => {
    const c = C[cur];
    before.src = c.before;
    before.alt = `Dashcam frame today: ${c.title}`;
    after.src = c.after;
    after.alt = `Proposed civil concept, AI-generated: ${c.title}`;
    const credit = { A: "خروجة 5roga", B: "Gawla / جولة", C: "Explore with sami" }[cur];
    $("concept-cap").textContent = `${c.title}. ${c.fix}.` + (credit ? ` Before: frame from a public YouTube drive (${credit}).` : "");
    pick.querySelectorAll("button").forEach((b) => {
      b.classList.toggle("on", b.dataset.id === cur);
      b.setAttribute("aria-pressed", String(b.dataset.id === cur));
    });
  };
  ids.forEach((id) => pick.insertAdjacentHTML("beforeend", `<button data-id="${id}" title="${C[id].title}">${id}</button>`));
  pick.addEventListener("click", (e) => { if (e.target.dataset.id) { cur = e.target.dataset.id; show(); } });
  split.addEventListener("input", () => {
    split.parentElement.style.setProperty("--split", `${100 - Number(split.value)}%`);
    split.setAttribute("aria-valuetext", `${split.value}% proposed`);
  });
  show();
  $("concepts-block").hidden = false;
}

async function initTransit() {
  let T;
  try { T = await getJSON("data/transit_scenario.json"); } catch { return; }
  const f = (v) => (v >= 0 ? "+" : "") + Math.round(v);
  const rows = ["X-06", "X-07", "M-04", "M-02"].filter((i) => T.singles[i]).map((i) => {
    const s = T.singles[i], tot = s.monorail + (s.bus_north + s.bus_south) / 2;
    return `<tr><td>${i}</td><td>${f(s.monorail)}</td><td>${f(s.bus_north)} / ${f(s.bus_south)}</td><td><b>${f(tot)}</b></td>
      <td>${egpShort(T.costs[i])}</td></tr>`;
  });
  $("transit").innerHTML = `<tr><th>Fix</th><th>Monorail</th><th>Bus stop N / S</th><th>Total</th><th>EGP</th></tr>` + rows.join("");
  const b = T.pairs[0];
  $("transit-pair").innerHTML = `Crossing under the station: ${f(T.singles["X-06"].monorail)} riders for the monorail alone,
    <b>${f(T.singles["X-06"].monorail + (T.singles["X-06"].bus_north + T.singles["X-06"].bus_south) / 2)}</b> once the far-side
    bus stop counts. Best 1+1 pair: ${b.crossing} + ${b.dock}, ${f(b["x_alone_r1.0"])} and ${f(b["m_alone_r1.0"])} alone,
    ${f(b["total_gain_r1.0"])} together (synergy ${f(b["total_synergy_r1.0"])}). At Narges the docks and the crossings mostly
    serve different people, so most pairs just add up.`;
  $("transit-block").hidden = false;
}

async function initPilot() {
  let P;
  try { P = await getJSON("data/pilot.json"); } catch { return; }
  const n = (v) => Math.round(v).toLocaleString("en-US"), a = P.access_15m_pct;
  const pc = R.candidates.find((c) => c.id === P.id);
  $("pilot-note").innerHTML = `<b>${P.id}</b>: ${pc ? shortTitle(pc) : P.title}. EGP ${egpShort(P.build_egp)} to build and EGP ${egpShort(P.running_egp_year)}
    a year to run (vans and drivers, ASSUMED). ${P.best_at_2m_for_every_scooter_share ? `It is the best single fix at EGP 2M whatever share of
    people would use a scooter, so the pilot doesn't rest on that unmeasured number.` : ""}
    ${P.site_checked ? "" : `<span class="rej" style="background:#fff4d6;color:#6b4b00;display:inline-block;margin-top:4px">Desk estimate · the loop is not site-checked yet</span>`}`;
  const row = (k, label) => `<tr><td>${label}</td><td>${a.today[k]}%</td><td><b>${a.pilot[k]}%</b></td></tr>`;
  $("pilot").innerHTML = `<tr><th>Within 15 min of the station</th><th>Today</th><th>With the pilot</th></tr>` +
    row("std_08", "Commuters, 08:00") + row("fem_19", "Women, 19:30") + row("whl_13", "Wheelchair users, 13:30") +
    `<tr><td>New daily riders (modelled)</td><td></td><td><b>+${n(P.added_riders)}</b></td></tr>
     <tr><td>New fares a year</td><td></td><td>EGP ${egpShort(P.new_fares_egp_year)}${P.fares_cover_running ? ", more than its running cost" : ""}</td></tr>`;
  $("pilot-go").innerHTML = `<b>Go / no-go:</b> ${P.go_rule.text} We count: ${P.measure.join("; ")}.`;
  $("pilot-block").hidden = false;
  let F = null;
  try { F = await getJSON("data/fare_lever.json"); } catch { /* the plan projection is skipped */ }
  initTracker(P, F);
}

// ---- Pilot tracker: what the counted boardings say about the model ------------------------------------------
// theta = counted riders / modelled riders. Prior Gamma(K0, K0): mean 1, +-50 % (the model is uncalibrated for
// Cairo). Daily counts are Poisson around theta x modelled, with day-to-day swings PHI times wider than Poisson
// (weather, school days, word of mouth), so the counts weigh 1/PHI as much. Posterior Gamma(K0 + N/PHI,
// K0 + days x modelled / PHI). All ASSUMED settings; the call follows the pilot's own go rule.
const PT = { K0: 4, PHI: 8, MIN_DAYS: 28, SURE: 0.9 };

function lnGamma(x) {                                   // Lanczos, |error| < 1e-10 for x > 0
  const g = [676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059,
    12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
  if (x < 0.5) return Math.log(Math.PI / Math.sin(Math.PI * x)) - lnGamma(1 - x);
  x -= 1; let a = 0.99999999999980993; const t = x + 7.5;
  g.forEach((c, i) => { a += c / (x + i + 1); });
  return 0.5 * Math.log(2 * Math.PI) + (x + 0.5) * Math.log(t) - t + Math.log(a);
}

function gammaP(a, x) {                                 // regularized lower incomplete gamma P(a, x)
  if (x <= 0) return 0;
  const lead = -x + a * Math.log(x) - lnGamma(a);
  if (x < a + 1) {                                      // series
    let sum = 1 / a, term = sum;
    for (let n = 1; n < 500; n++) { term *= x / (a + n); sum += term; if (term < sum * 1e-14) break; }
    return Math.min(1, sum * Math.exp(lead));
  }
  let b = x + 1 - a, c = 1e300, d = 1 / b, h = d;       // continued fraction for Q
  for (let i = 1; i < 500; i++) {
    const an = -i * (i - a); b += 2;
    d = an * d + b; if (Math.abs(d) < 1e-300) d = 1e-300;
    c = b + an / c; if (Math.abs(c) < 1e-300) c = 1e-300;
    d = 1 / d; const del = d * c; h *= del; if (Math.abs(del - 1) < 1e-14) break;
  }
  return Math.max(0, 1 - Math.exp(lead) * h);
}

function gammaQ(a, p) {                                 // quantile of Gamma(a, rate 1), by bisection
  let lo = 0, hi = Math.max(10, a * 10);
  for (let i = 0; i < 100; i++) { const m = (lo + hi) / 2; if (gammaP(a, m) < p) lo = m; else hi = m; }
  return (lo + hi) / 2;
}

function initTracker(P, F) {
  const model = P.added_riders, goDaily = P.go_rule.min_daily_riders, goShare = goDaily / model;
  const n = (v) => Math.round(v).toLocaleString("en-US");
  $("pt-model").textContent = n(model);
  const ids = ["pt-days", "pt-n", "pt-w", "pt-f"];
  const val = (id) => { const v = parseFloat($(id).value); return Number.isFinite(v) && v >= 0 ? v : null; };
  const fill = (vals) => { ids.forEach((id, i) => { $(id).value = vals[i] ?? ""; }); update(); };

  function update() {
    const days = val("pt-days"), N = val("pt-n"), out = $("pt-out");
    if (!days || N === null) {
      out.innerHTML = `Before any counts the model's ${n(model)} a day is a guess with a wide range; the go rule needs
        ${n(goDaily)}+ a day over ${P.go_rule.months} months.`;
      return;
    }
    const A = PT.K0 + N / PT.PHI, B = PT.K0 + days * model / PT.PHI;
    const q = (p) => gammaQ(A, p) / B;
    const med = q(0.5), lo = q(0.1), hi = q(0.9);
    const pGo = 1 - gammaP(A, goShare * B);
    const perDay = N / days;
    let call, cls;
    if (days < PT.MIN_DAYS) { call = "Too early to call"; cls = "wait"; }
    else if (pGo >= PT.SURE) { call = "On track: build the rest of the plan"; cls = "go"; }
    else if (pGo <= 1 - PT.SURE) { call = "Below the go line: re-fit the model before spending more"; cls = "stop"; }
    else { call = "Keep counting"; cls = "wait"; }
    if (days >= P.go_rule.months * 30 && cls === "wait")
      call = perDay >= goDaily ? "Three months in, just above the line: go, and keep counting" : "Three months in, below the line: re-fit";
    const max = Math.max(model * 1.6, hi * model * 1.1), x = (v) => `${Math.min(100, 100 * v / max).toFixed(1)}%`;
    const bar = `<div class="pt-bar" role="img" aria-label="80% range ${n(lo * model)} to ${n(hi * model)} riders a day">
        <div class="rng" style="left:${x(lo * model)};width:calc(${x(hi * model)} - ${x(lo * model)})"></div>
        <div class="go-line" style="left:${x(goDaily)}" title="go line ${n(goDaily)}"></div>
        <div class="model-line" style="left:${x(model)}" title="model ${n(model)}"></div>
        <div class="med" style="left:${x(med * model)}"></div></div>
      <div class="pt-scale"><span>0</span><span>dashed: go line ${n(goDaily)} · blue: model ${n(model)}</span><span>${n(max)}</span></div>`;
    const sub = [];
    const w = val("pt-w"), f = val("pt-f");
    if (w !== null) sub.push(`wheelchair / walker ${(w / days).toFixed(1)} a day (model ${P.added_by_persona.wheelchair.toFixed(1)})`);
    if (f !== null) sub.push(`women after 18:00 ${(f / days).toFixed(1)} a day (model ${P.added_by_persona.evening_female.toFixed(1)})`);
    const plan = F ? `<br>If the rest of the plan is off by the same factor, EGP ${egpShort(F.headline_budget_egp)} would add about
      <b>${n(med * F.wasl_added_riders)}</b> riders a day (${n(lo * F.wasl_added_riders)}-${n(hi * F.wasl_added_riders)}), not ${n(F.wasl_added_riders)}.` : "";
    out.innerHTML = `<span class="pt-call ${cls}">${call}</span><br>
      Counted ${n(perDay)} new riders a day over ${n(days)} days. Best estimate <b>${n(med * model)}</b> a day
      (80% range ${n(lo * model)}-${n(hi * model)}), ${Math.round(100 * med)}% of what the model said.
      Chance the pilot clears the go line of ${n(goDaily)}: <b>${pGo > 0.99 ? "over 99" : pGo < 0.01 ? "under 1" : Math.round(100 * pGo)}%</b>.${bar}
      ${sub.length ? `By group: ${sub.join("; ")}.` : ""}${plan}`;
  }

  ids.forEach((id) => $(id).addEventListener("input", update));
  // Illustrative numbers only, to show how the tracker reads; not counts.
  $("pt-ex-good").addEventListener("click", () => fill([42, 42 * 262, 42 * 9, 42 * 21]));
  $("pt-ex-weak").addEventListener("click", () => fill([42, 42 * 131, 42 * 3, 42 * 6]));
  $("pt-clear").addEventListener("click", () => fill([]));
  $("pilot-tracker").hidden = false;
  update();
}

async function initFare() {
  let F;
  try { F = await getJSON("data/fare_lever.json"); } catch { return; }
  const n = (v) => Math.round(v).toLocaleString("en-US");
  $("fare-note").innerHTML = `Today about <b>${n(F.baseline_riders)}</b> daily riders around Narges pay EGP ${F.fare_egp_today} a trip.
    WASL at EGP ${egpShort(F.headline_budget_egp)} adds <b>+${n(F.wasl_added_riders)}</b> riders for a one-off EGP ${egpShort(F.wasl_cost_egp)},
    and they bring <b>EGP ${egpShort(F.wasl_added_fare_revenue_egp_year)}</b> of fares a year. A fare cut instead:`;
  $("fare").innerHTML = `<tr><th>Elasticity</th><th>Fare cut</th><th>Riders added</th><th>Fares lost / yr</th><th>With WASL too</th></tr>` +
    F.scenarios.map((r) => `<tr><td>${r.elasticity_value}</td><td>${r.fare_cut_pct}% (EGP ${r.fare_egp})</td>
      <td>+${n(r.fare_cut_alone_added_riders)}</td><td>EGP ${egpShort(r.fare_cut_alone_lost_revenue_egp_year)}</td>
      <td><b>+${n(r.wasl_plus_fare_cut_added_riders)}</b></td></tr>`).join("");
  $("fare-block").hidden = false;
}

async function initTerrain() {
  let T;
  try { T = await getJSON("data/terrain.json"); } catch { return; }
  const flat = T.grade_distribution.slice(0, 2).reduce((a, d) => a + d.pct, 0);
  const t5 = T.tiers.find((t) => t.budget_egp === 5_000_000);
  const same = T.tiers.every((t) => JSON.stringify(t.flat) === JSON.stringify(t.repicked_with_slopes));
  $("terrain-note").innerHTML = `<b>Slopes checked.</b> Every street graded from the Copernicus 30 m elevation model
    (${T.relief_m} m of relief): ${Math.round(flat)}% of ${Math.round(T.street_km)} km is under 5%, the walkway limit.
    With wheelchair routes slowed above 5% and closed above 10%, ${same ? "no budget's pick changes" : "some picks change"}
    and wheelchair access at EGP 5M stays ${t5.repicked_with_slopes.whl_13_access_pct}%.
    Details: <code>docs/TERRAIN.md</code>.`;
  $("terrain-note").hidden = false;
  $("checks-block").hidden = false;
}

async function initCanopy() {
  let C;
  try { C = await getJSON("data/canopy.json"); } catch { return; }
  const sh = C.shade_1330, t5 = C.tiers.find((t) => t.budget_egp === 5_000_000);
  const same = C.tiers.every((t) => JSON.stringify(t.buildings_only.selected) === JSON.stringify(t.repicked_with_canopy.selected));
  $("canopy-note").innerHTML = `<b>Trees and the viaduct checked.</b> Adding the shade of existing trees (ESA WorldCover
    satellite map, ${C.sources.tree_cover_km2} km² of canopy) and of the monorail deck: at 13:30 in July the sun is so high that the
    shaded share of the streets only goes from ${sh.buildings_only_pct}% to ${sh.with_trees_viaduct_pct}%.
    ${same ? "No budget's pick changes" : "Some picks change"}; at EGP 5M, ${t5.repicked_with_canopy.std_13_access_pct}% of commuters
    reach the station within 15 min at 13:30 (${t5.buildings_only.std_13_access_pct}% with building shade only).
    Midday walking here is in the sun, so shade has to be built. Details: <code>docs/CANOPY.md</code>.`;
  $("canopy-note").hidden = false;
  $("checks-block").hidden = false;
  initTreeShade();
}

async function initTreeShade() {
  let T;
  try { T = await getJSON("data/tree_shade.json"); } catch { return; }
  const egp = (v) => (v >= 1e6 ? `EGP ${(v / 1e6).toFixed(1)}M` : `EGP ${Math.round(v / 1000)}k`);
  const costs = Object.values(T.shade_costs);
  const lo = (k) => Math.min(...costs.map((c) => c[k])), hi = (k) => Math.max(...costs.map((c) => c[k]));
  const [head, mature, young] = T.scenarios;
  const shadeIn = (s) => s.tiers.filter((t) => t.selected.some((id) => id.startsWith("SH-")))
    .map((t) => `EGP ${t.budget_egp / 1e6}M`);
  const said = (s) => {
    const tiers = shadeIn(s);
    return tiers.length ? `the search buys a tree row at ${tiers.join(", ")}` : "the search still buys none";
  };
  const t5 = (s) => s.tiers.find((t) => t.budget_egp === 5_000_000);
  const dropped = t5(head).selected.filter((id) => !t5(mature).selected.includes(id));
  $("tree-note").innerHTML = `<b>What if shade were just trees?</b> Each shade fix in the model is a solar canopy with trees
    (${egp(lo("canopy_egp"))}–${egp(hi("canopy_egp"))} a corridor). A plain row of trees, one every ${T.tree_spacing_m} m on both sides
    at EGP ${T.tree_egp.toLocaleString("en-US")} a tree with three years of care, costs ${egp(lo("trees_egp"))}–${egp(hi("trees_egp"))}.
    Grown trees (shading ~60% of the walk): ${said(mature)}; the best single row adds
    +${Math.round(mature.best_single_shade.unlocked)} riders a day, and at EGP 5M ${t5(mature).std_13_access_pct}% of commuters reach the
    station within 15 min at 13:30 (${t5(head).std_13_access_pct}% in the headline plan). Young trees (~30%): ${said(young)}.
    ${dropped.length ? `The catch: at EGP 5M the trees take the place of ${dropped.join(", ")}, and wheelchair access at 13:30 dips
    from ${t5(head).whl_13_access_pct}% to ${t5(mature).whl_13_access_pct}%. For +${Math.round(t5(mature).unlocked - t5(head).unlocked)}
    riders a day the headline plan keeps it; trees are a cheap add-on once there is money left over.` : ""}
    Shade percentages are assumptions. Details: <code>docs/TREE_SHADE.md</code>.`;
  $("tree-note").hidden = false;
}

async function initScooter() {
  let S;
  try { S = await getJSON("data/scooter_willingness.json"); } catch { return; }
  const n = (v) => Math.round(v).toLocaleString("en-US");
  const budgets = [2_000_000, 5_000_000];
  $("scooter").innerHTML = `<tr><th>Would ride a scooter</th>${budgets.map((b) => `<th>EGP ${egpShort(b)}</th>`).join("")}</tr>` +
    S.scenarios.map((sc) => {
      const on = Math.abs(sc.scooter_willing - S.default) < 1e-9;
      const cells = budgets.map((b) => {
        const t = sc.tiers.find((x) => x.budget_egp === b);
        return t ? `<td>${on ? "<b>" : ""}+${n(t.unlocked_riders)}${on ? "</b>" : ""}<br><small>${t.selected.join(", ")}</small></td>` : "<td>–</td>";
      }).join("");
      return `<tr${on ? ' class="on"' : ""}><td>${Math.round(100 * sc.scooter_willing)}%${on ? " (plan)" : ""}</td>${cells}</tr>`;
    }).join("");
  const at = (w) => S.scenarios.find((s) => Math.abs(s.scooter_willing - w) < 1e-9)?.tiers.find((t) => t.budget_egp === 5_000_000);
  const lo = at(0.18), hi = at(0.6);
  if (lo && hi) $("scooter-note").innerHTML = `From a fifth to more than half, the EGP 5M result ranges between
    <b>+${n(lo.unlocked_riders)}</b> and <b>+${n(hi.unlocked_riders)}</b> modeled daily riders.`;
  $("scooter-block").hidden = false;
}

function initVideo() {
  const c3 = $("concept-3d");
  c3.addEventListener("error", () => { c3.hidden = true; $("concept-3d-cap").hidden = true; }, { once: true });
  const v = $("street-video");
  const srcs = ["media/street_photoreal.mp4", "media/street_raised_ai_enhanced.mp4"];   // newest first
  let k = 0;
  v.src = srcs[k];
  v.addEventListener("error", () => {
    if (++k < srcs.length) v.src = srcs[k];
    else { v.hidden = true; $("street-missing").hidden = false; }
  });
}

main().catch((e) => {
  document.body.insertAdjacentHTML("afterbegin", `<div class="banner" style="margin:12px">Could not load data: ${e.message}.
    Serve the folder (python -m http.server -d web) instead of opening the file directly.</div>`);
  console.error(e);
});

// ---------- Map | 3D: the 3D view (scene.html, embedded) follows the budget tier chosen here
function post3d(chapter, time) {
  const f = $("scene3d");
  if (f?.contentWindow && f.src) f.contentWindow.postMessage({ wasl_tier: state.tier, wasl_chapter: chapter,
    wasl_scenario: state.scenario, wasl_time: time }, location.origin);
}
function setView(v, chapter) {
  const wrap = document.querySelector(".mapwrap"), f = $("scene3d"), is3d = v === "3d";
  document.querySelectorAll("[data-view]").forEach((b) => b.classList.toggle("on", b.dataset.view === v));
  wrap.classList.toggle("is3d", is3d); f.hidden = !is3d; $("map").style.visibility = is3d ? "hidden" : "";
  if (is3d && !f.src) f.src = `scene.html?embed=1&tier=${state.tier}&scenario=${state.scenario}&time=${TIMES[state.time]}${chapter ? "&ch=" + chapter : ""}`;
  else if (is3d) post3d(chapter);
  if (!is3d && map) map.invalidateSize();
}
document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));

// ---------- Presenter keys: left/right arrows step through the budgets, V switches Map | 3D.
// Ignored while typing in a field (the pilot tracker) or with a modifier held.
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || !R) return;
  if (e.target.closest && e.target.closest("input, select, textarea, [contenteditable]")) return;
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    const i = R.budgets.findIndex((t) => t.budget_egp === state.tier);
    const j = Math.max(0, Math.min(R.budgets.length - 1, i + (e.key === "ArrowRight" ? 1 : -1)));
    if (j !== i) { state.tier = R.budgets[j].budget_egp; render(); }
    e.preventDefault();
  } else if (e.key === "v" || e.key === "V") {
    setView(document.querySelector(".mapwrap").classList.contains("is3d") ? "map" : "3d");
  }
});
document.querySelectorAll("[data-open3d]").forEach((b) => b.addEventListener("click", () => {
  setView("3d", b.dataset.open3d); document.querySelector(".mapwrap").scrollIntoView({ behavior: "smooth", block: "nearest" });
}));
