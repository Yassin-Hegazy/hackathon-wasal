// WASL showcase: reads Contract B (data/wasl_results.json), the street layer and the business case. No build step.
"use strict";

const CAT = {
  crossing: { color: "var(--crossing)", hex: "#c8423b", name: "Crossing" },
  shade: { color: "var(--shade)", hex: "#2f7d4f", name: "Shade" },
  sidewalk: { color: "var(--sidewalk)", hex: "#36618f", name: "Sidewalk" },
  micromobility: { color: "var(--micromobility)", hex: "#7a55b0", name: "Scooter dock" },
};
const ROUTE = "#0f7c8c";
const egp = (x) => (x == null ? "–" : "EGP " + Math.round(x).toLocaleString("en-US"));
const egpShort = (x) => x >= 1e6 ? `${+(x / 1e6).toFixed(2)}M` : `${Math.round(x / 1e3)}k`;
const num = (x, d = 0) => (x == null ? "–" : Number(x).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }));
const $ = (id) => document.getElementById(id);

async function getJSON(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

const state = { tier: null, lens: "sigma_19", base: "light" };
let R, BC, STREETS, map, layers = {};

async function main() {
  [R, STREETS] = await Promise.all([getJSON("data/wasl_results.json"), getJSON("data/streets.geojson")]);
  BC = await getJSON("data/business_case.json").catch(() => null);
  if (R.meta.synthetic) $("synthetic-banner").hidden = false;
  $("station-name").textContent = R.meta.station_name || "the station";
  state.tier = R.meta.headline_budget_egp || R.budgets[Math.floor(R.budgets.length / 2)].budget_egp;
  try { initMap(); } catch (e) {          // e.g. the Leaflet CDN is blocked: keep the panel working
    console.error(e); map = null;
    $("map").innerHTML = `<p class="note" style="padding:16px">The map couldn't load (no connection to the map library). The numbers on the right still work.</p>`;
  }
  initTiers();
  initAssumptions();
  initVideo();
  initConcepts();
  initTransit();
  render();
}

// ---------------------------------------------------------------- map
function initMap() {
  map = L.map("map", { zoomControl: false, attributionControl: true }).setView([R.meta.lat, R.meta.lon], 16);
  L.control.zoom({ position: window.innerWidth < 900 ? "bottomright" : "topleft" }).addTo(map);
  layers.light = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, className: "calm-tiles", attribution: "© OpenStreetMap contributors" }).addTo(map);
  layers.sat = L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
    maxZoom: 19, attribution: "Imagery © Esri, Maxar, Earthstar Geographics" });
  layers.streets = L.layerGroup().addTo(map);
  layers.cands = L.layerGroup().addTo(map);
  layers.route = L.layerGroup().addTo(map);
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
  $("lens").addEventListener("change", (e) => { state.lens = e.target.value; drawStreets(); });
  drawStreets();
  const b = L.geoJSON(STREETS).getBounds();
  if (b.isValid()) map.fitBounds(b.pad(0.05));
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
  const lens = state.lens;
  L.geoJSON(STREETS, {
    style: (f) => {
      const p = f.properties;
      const major = p.lts >= 4;
      return { color: lens === "lts" ? LTS[p.lts] || "#999" : shadeColor(p[lens]), weight: major ? 5 : 3, opacity: 0.9,
               dashArray: p.crossing_type === "jaywalk" ? "2 6" : null, lineCap: "round" };
    },
    onEachFeature: (f, l) => {
      const p = f.properties;
      l.bindTooltip(`${p.highway}${p.crossing_type ? " · " + p.crossing_type : ""} · LTS ${p.lts} · shade 08:00 ` +
        `${Math.round(p.sigma_08 * 100)}% / 13:30 ${Math.round(p.sigma_13 * 100)}% / 19:30 ${Math.round(p.sigma_19 * 100)}%`,
        { sticky: true });
    },
  }).addTo(layers.streets);
  drawLegend();
}

function drawLegend() {
  const lens = state.lens;
  let h = "";
  if (lens === "lts") {
    h += `<b>Scooter stress</b>` + [1, 2, 3, 4].map((k) =>
      `<div class="row"><span class="sw" style="background:${LTS[k]}"></span>LTS ${k}${k <= 2 ? " · scooter-safe" : k === 4 ? " · arterial, blocked" : ""}</div>`).join("");
  } else {
    const t = { sigma_08: "08:00", sigma_13: "13:30", sigma_19: "19:30" }[lens];
    const sh = R.shadows && R.shadows.times && R.shadows.times[t];
    h += `<b>Shade at ${t}</b>${sh ? ` <span style="color:var(--ink-3)">(sun ${sh.elevation_deg}° up)</span>` : ""}
      <div class="ramp" style="background:linear-gradient(90deg, ${shadeColor(0)}, ${shadeColor(1)})"></div>
      <div class="row" style="justify-content:space-between"><span>full sun</span><span>shaded</span></div>`;
  }
  h += `<div class="lg-fixes"><div style="margin-top:6px"><b>Fixes</b></div>` + Object.values(CAT).map((c) =>
    `<div class="row"><span class="dot" style="background:${c.hex}"></span>${c.name}</div>`).join("") +
    `<div class="row"><span class="sw" style="background:${ROUTE}"></span>Scooter route to the station</div>` +
    `<div class="row"><span class="sw" style="background:repeating-linear-gradient(90deg,#999 0 4px,transparent 4px 7px)"></span>Rejected on site</div></div>`;
  $("legend").innerHTML = h;
}

function candLatLngs(c) {
  const line = c.connector_wgs84 || c.coords_wgs84;          // docks: the full street path of the connector
  if (line && line.length > 1) return line.map(([x, y]) => [y, x]);
  return null;
}

function drawCandidates(tier) {
  if (!map) return;
  layers.cands.clearLayers(); layers.route.clearLayers();
  const picked = new Set(tier.wasl_selected), naive = new Set(tier.naive_selected);
  const recipe = new Map((BC ? BC.cost_check : []).map((r) => [r.id, r]));
  for (const c of R.candidates) {
    const cat = CAT[c.category] || { hex: "#777", name: c.category };
    const on = picked.has(c.id);
    const rej = !c.audit_pass;
    const color = rej ? "#9aa1ab" : cat.hex;
    const rc = recipe.get(c.id);
    const pop = `<h4>${c.id} · ${c.title}</h4>
      ${rej ? `<div class="rej">Rejected on site</div>` : ""}
      <div>${c.civil_spec || ""}</div>
      <div style="margin-top:4px;color:var(--ink-2)">${c.audit_evidence || ""}</div>
      <div style="margin-top:6px">Engine cost ${egp(c.cost_egp)}${rc && rc.recipe_base ? ` · bottom-up ${egp(rc.recipe_base)}` : ""}</div>
      <div style="color:var(--ink-3)">Buyer: ${c.target_funder || "–"}</div>
      ${on ? `<div style="margin-top:4px"><b style="color:${ROUTE}">In WASL's bundle</b></div>` : naive.has(c.id) ? `<div style="margin-top:4px">In the naive bundle</div>` : ""}`;
    const ll = candLatLngs(c);
    let lyr;
    if (ll) {
      lyr = L.polyline(ll, { color, weight: on ? 9 : 5, opacity: on ? 1 : 0.55, dashArray: rej ? "4 6" : null, lineCap: "round" });
    } else {
      lyr = L.circleMarker([c.lat, c.lon], { radius: on ? 9 : 6, color: "#fff", weight: 2, fillColor: color,
        fillOpacity: on ? 1 : 0.6, dashArray: rej ? "3 3" : null });
    }
    lyr.bindPopup(pop);
    if (on) lyr.bindTooltip(c.id, { permanent: true, direction: "top", className: "fix-label", offset: [0, -6] });
    lyr.addTo(layers.cands);
    c._layer = lyr;
  }
  for (const f of tier.connector_routes_geojson || []) {
    const ll = f.geometry.coordinates.map(([x, y]) => [y, x]);
    L.polyline(ll, { color: "#fff", weight: 9, opacity: 0.9 }).addTo(layers.route);
    L.polyline(ll, { color: ROUTE, weight: 4.5, opacity: 1 })
      .bindTooltip(`${f.properties.from} → ${f.properties.via} → station by ${f.properties.mode}: ${num(f.properties.minutes, 1)} min`, { sticky: true })
      .addTo(layers.route);
  }
  layers.route.eachLayer((l) => l.bringToBack && 0);
}

// ---------------------------------------------------------------- panel
function initTiers() {
  const box = $("tiers");
  for (const t of R.budgets) {
    const b = document.createElement("button");
    b.textContent = egpShort(t.budget_egp);
    b.title = egp(t.budget_egp);
    b.dataset.tier = t.budget_egp;
    b.addEventListener("click", () => { state.tier = t.budget_egp; render(); });
    box.appendChild(b);
  }
}

function fixList(el, ids) {
  el.innerHTML = "";
  if (!ids.length) { el.innerHTML = `<li class="empty">Nothing fits</li>`; return; }
  const byId = new Map(R.candidates.map((c) => [c.id, c]));
  for (const id of ids) {
    const c = byId.get(id);
    const li = document.createElement("li");
    li.innerHTML = `<span class="chip" style="background:${(CAT[c.category] || {}).hex || "#777"}"></span>
      <span class="id">${id}</span><span class="t">${c.title.replace(/^.*? - /, "")}</span>`;
    li.tabIndex = 0; li.setAttribute("role", "button"); li.title = "Show on the map";
    li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); li.click(); } });
    li.addEventListener("click", () => { if (map && c._layer) { c._layer.openPopup(); map.panTo(c._layer.getBounds ? c._layer.getBounds().getCenter() : c._layer.getLatLng()); } });
    el.appendChild(li);
  }
}

function render() {
  const tier = R.budgets.find((t) => t.budget_egp === state.tier);
  document.querySelectorAll("#tiers button").forEach((b) => b.classList.toggle("on", +b.dataset.tier === state.tier));
  $("tier-note").textContent = `${egp(tier.budget_egp)} to spend. WASL spends ${egp(tier.wasl_cost_egp)}` +
    (R.pareto_knee && R.pareto_knee.budget_egp === tier.budget_egp ? ". This is the knee: past it each extra pound buys far fewer riders." : ".");
  $("wasl-riders").textContent = num(tier.wasl_unlocked_riders);
  $("naive-riders").textContent = num(tier.naive_unlocked_riders);
  fixList($("wasl-fixes"), tier.wasl_selected);
  fixList($("naive-fixes"), tier.naive_selected);
  const v = tier.vs_naive_pct;
  $("verdict").innerHTML = !tier.wasl_selected.length ? "No useful fix fits this budget."
    : v > 0 ? `Same money, <b>${num(v, 1)}% more riders</b> than buying the best fixes one at a time.` +
              (tier.wasl_metrics && tier.wasl_metrics.cars_removed_day ? ` About ${num(tier.wasl_metrics.cars_removed_day)} cars a day off the road.` : "")
    : "Here buying the best fixes one at a time does just as well: the budget has room for every good fix.";
  drawCandidates(tier);
  renderAccess(tier);
  post3d();
  renderSynergy();
  renderMoney(tier);
  renderRobust(tier);
}

function bars(rows, max) {
  return `<div class="bars">${rows.map((r) => `<div class="bar ${r.cls || ""}"><span class="lab" title="${r.lab}">${r.lab}</span>
    <span class="track"><span class="fill" style="width:${max ? (100 * r.v / max).toFixed(1) : 0}%"></span></span>
    <span class="val">${num(r.v)}</span></div>`).join("")}</div>`;
}

function renderSynergy() {
  const s = R.synergy_trio;
  if (!s) { $("synergy-block").hidden = true; return; }
  const rows = s.ids.map((id) => ({ lab: `${id} alone`, v: s.subsets[id] || 0 }));
  rows.push({ lab: "Sum of the three alone", v: s.sum_of_standalones, cls: "sum" });
  rows.push({ lab: s.ids.join(" + "), v: s.joint, cls: "joint" });
  const max = Math.max(...rows.map((r) => r.v));
  const adds = s.synergy > 1;
  $("synergy-title").textContent = adds ? "Why these go together" : "Do they work together?";
  $("synergy-note").textContent = adds
    ? "Riders each subset unlocks on its own. The crossing makes the dock reachable; the dock makes the crossing worth more."
    : "Riders each fix unlocks on its own, and all three together.";
  $("synergy").innerHTML = bars(rows, max) + (adds
    ? `<p class="note">Together: <b>+${num(s.synergy, 1)} riders</b> more than the parts added up.</p>`
    : `<p class="note">Here they simply add up (${s.synergy >= 0 ? "+" : ""}${num(s.synergy, 1)} riders): these serve mostly different homes. Where WASL beats one-at-a-time on small budgets, it wins by fitting the best set into the money and not counting shared homes twice.</p>`);
}

// Share of each persona's commuters within a 15-minute trip, today vs with this tier's fixes (idea from teammate 1)
function renderAccess(tier) {
  const box = $("access"), a0 = R.baseline.access_15m_pct || {}, a1 = tier.access_15m_pct || {};
  const rows = [["std_08", "Commuter, 08:00"], ["std_13", "Commuter, 13:30 heat"], ["fem_19", "Woman, after dark"], ["whl_13", "Wheelchair user"]]
    .filter(([k]) => k in a0 && k in a1);
  box.innerHTML = rows.length ? `<dl class="kv">${rows.map(([k, lab]) =>
    `<dt>${lab}</dt><dd>${num(a0[k], 1)}% → <b>${num(a1[k], 1)}%</b></dd>`).join("")}</dl>
    <p class="note">Modelled. Scooter docks help commuters most; wheelchair access barely moves without lifts and level
      crossings, which these budgets don't buy.</p>` : "";
  $("access-block").hidden = !rows.length;
}

function renderMoney(tier) {
  const box = $("money");
  const row = BC && BC.tiers.find((t) => t.budget_egp === tier.budget_egp);
  if (!row || !row.wasl_recipe) {
    box.innerHTML = `<p class="note">${BC ? "Nothing selected at this budget." : "Run scripts/05_business_case.py to add the business case."}</p>`;
    return;
  }
  const w = row.wasl_recipe, f = row.wasl_file;
  const ratio = w.capex / f.capex;
  const warn = ratio > 1.5 ? `<div class="warnbox">Priced bottom-up (signals, paving, labour, design, 20% contingency) this bundle
    costs <b>${egp(w.capex)}</b>, ${num(ratio, 1)}× the engine's ${egp(f.capex)}. The numbers below use the bottom-up price.</div>` : "";
  const pb = w.operator_view.payback_years;
  box.innerHTML = warn + `<dl class="kv">
    <dt>Capital cost (bottom-up)</dt><dd>${egp(w.capex)}</dd>
    <dt>Upkeep per year</dt><dd>${egp(w.om_per_year)}</dd>
    <dt>New fare money per year</dt><dd>${egp(w.benefits_per_year.fare)}</dd>
    <dt>Monorail operator pays back in</dt><dd class="hl">${pb == null ? "over 10 years" : num(pb, 1) + " years"}</dd>
    <dt>Benefit to society per pound (10 y)</dt><dd class="hl">${num(w.social_view.bcr, 1)}×</dd>
    <dt>CO₂ avoided</dt><dd>${num(w.co2_t_per_year)} t / year</dd>
    <dt>Cost per new daily rider</dt><dd>${egp(w.egp_per_daily_rider)}</dd>
    <dt>…the monorail itself, per rider</dt><dd>${egp(w.monorail_egp_per_daily_rider)}</dd>
    <dt>Pays for itself on safety if it saves</dt><dd>1 life every ${num(1 / w.safety_break_even.deaths_per_year, 0)} years</dd>
  </dl>` + sensitivityTable(row);
}

function sensitivityTable(row) {
  const s = row.wasl_sensitivity;
  if (!s) return `<p class="note">Sensitivity is computed for the headline budget (${egp(BC.headline.budget_egp)}).</p>`;
  const label = { "capex_-25pct": "Costs −25%", "capex_+25pct": "Costs +25%", "riders_-25pct": "Riders −25%",
    "riders_+25pct": "Riders +25%", "worst_case_capex+25_riders-25": "Costs +25%, riders −25%",
    discount_6pct: "Discount rate 6%", discount_14pct: "Discount rate 14%", unit_costs_low: "Cheapest quotes",
    unit_costs_high: "Dearest quotes" };
  const rows = Object.entries(s).map(([k, v]) => `<tr><td>${label[k] || k}</td><td>${num(v.social_bcr, 1)}×</td>
    <td>${"operator_payback_years" in v ? (v.operator_payback_years == null ? "&gt;10 y" : num(v.operator_payback_years, 1) + " y") : "–"}</td></tr>`).join("");
  return `<table class="mini"><thead><tr><th>If…</th><th>Society per pound</th><th>Operator payback</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function renderRobust(tier) {
  const rb = R.robustness;
  if (!rb) { $("robust").innerHTML = ""; return; }
  const k = String(tier.budget_egp);
  const d = rb.demand_retention && rb.demand_retention.tiers[k];
  const c = rb.cost_retention && rb.cost_retention.tiers[k];
  const mr = tier.metric_ranges && tier.metric_ranges.wasl;
  $("robust").innerHTML = `<dl class="kv">
    ${d ? `<dt>Same bundle when every demand input moves ±25% (${rb.demand_retention.n_draws} runs)</dt><dd>${num(d.exact_retention_pct)}%</dd>
          <dt>WASL does at least as well as the simple rule</dt><dd>${num(d.wasl_ge_naive_pct)}%</dd>` : ""}
    ${c ? `<dt>Same bundle when each fix's price moves ±25% (${num(rb.cost_retention.n_draws)} runs)</dt><dd>${num(c.exact_retention_pct, 1)}%</dd>` : ""}
    ${mr && mr.co2_tons_year ? `<dt>CO₂ avoided, 5th–95th percentile</dt><dd>${num(mr.co2_tons_year.p5)}–${num(mr.co2_tons_year.p95)} t</dd>` : ""}
  </dl>`;
}

function initAssumptions() {
  const dl = $("assumptions");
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
  let cur = ids[0], when = "after";
  const img = $("concept-img"), pick = $("concept-pick"), whenSeg = $("concept-when");
  const show = () => {
    const c = C[cur];
    img.src = c[when];
    img.alt = when === "after" ? `Proposed civil concept, AI-generated: ${c.title}` : `Dashcam frame today: ${c.title}`;
    const credit = { A: "خروجة 5roga", B: "Gawla / جولة", C: "Explore with sami" }[cur];
    $("concept-cap").textContent = `${c.title}. ${c.fix}.` + (credit ? ` Before: frame from a public YouTube drive (${credit}).` : "");
    pick.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.id === cur));
    whenSeg.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.when === when));
  };
  ids.forEach((id) => pick.insertAdjacentHTML("beforeend", `<button data-id="${id}" title="${C[id].title}">${id}</button>`));
  pick.addEventListener("click", (e) => { if (e.target.dataset.id) { cur = e.target.dataset.id; show(); } });
  whenSeg.addEventListener("click", (e) => { if (e.target.dataset.when) { when = e.target.dataset.when; show(); } });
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

function initVideo() {
  const c3 = $("concept-3d");
  c3.addEventListener("error", () => { c3.hidden = true; $("concept-3d-cap").hidden = true; }, { once: true });
  const v = $("street-video");
  v.src = "media/street_raised_ai_enhanced.mp4";
  v.addEventListener("error", () => { v.hidden = true; $("street-missing").hidden = false; }, { once: true });
}

main().catch((e) => {
  document.body.insertAdjacentHTML("afterbegin", `<div class="banner" style="margin:12px">Could not load data: ${e.message}.
    Serve the folder (python -m http.server -d web) instead of opening the file directly.</div>`);
  console.error(e);
});

// ---------- Map | 3D: the 3D view (scene.html, embedded) follows the budget tier chosen here
function post3d(chapter) {
  const f = $("scene3d");
  if (f && f.contentWindow && f.src) f.contentWindow.postMessage({ wasl_tier: state.tier, wasl_chapter: chapter }, "*");
}
function setView(v, chapter) {
  const wrap = document.querySelector(".mapwrap"), f = $("scene3d"), is3d = v === "3d";
  document.querySelectorAll("[data-view]").forEach((b) => b.classList.toggle("on", b.dataset.view === v));
  wrap.classList.toggle("is3d", is3d); f.hidden = !is3d; $("map").style.visibility = is3d ? "hidden" : "";
  if (is3d && !f.src) f.src = `scene.html?embed=1&tier=${state.tier}${chapter ? "&ch=" + chapter : ""}`;
  else if (is3d) post3d(chapter);
  if (!is3d && map) map.invalidateSize();
}
document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => setView(b.dataset.view)));
document.querySelectorAll("[data-open3d]").forEach((b) => b.addEventListener("click", () => {
  setView("3d", b.dataset.open3d); document.querySelector(".mapwrap").scrollIntoView({ behavior: "smooth", block: "nearest" });
}));
