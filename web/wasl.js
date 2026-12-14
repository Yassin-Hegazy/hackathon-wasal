// WASL page. Reads the engine's results (data/wasl_results.json) and shows them; it computes no rider numbers itself.
import { CityMap, COLOR } from "./map.js?v=3";
import { LineMap } from "./line.js?v=6";
import { openQueues } from "./queues.js?v=1";

const $ = (id) => document.getElementById(id);
const num = (x, d = 0) => (x == null ? "–" : Number(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }));
const money = (x) => (x == null ? "–" : x >= 999_500 ? `EGP ${num(x / 1e6, x >= 9.95e6 ? 0 : 1)}M` : `EGP ${num(x / 1e3)}k`);
const tierName = (b) => `${+(b / 1e6).toFixed(1)}M`;
const json = (p) => fetch(p, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(`${p}: ${r.status}`); return r.json(); });
const TIMES = ["08:00", "13:30", "19:30"], KEYS = ["08", "13", "19"];
const REACH = [["std_08", "Commuters, 08:00"], ["std_13", "Commuters, 13:30 heat"], ["fem_19", "Women after dark, 19:30"], ["whl_13", "Wheelchair users, 13:30"]];
const pressed = (group, on) => group.forEach((b) => { const y = on(b); b.classList.toggle("on", y); b.setAttribute("aria-pressed", String(y)); });

const state = { tier: 5_000_000, time: 0, plan: true, shade: false, old: false, view: "map", step: -1 };
let R, D, REACHED, LINE, BC, queues, city, line, shadows = {};

async function main() {
  const soft = (p) => json(p).catch(() => null);
  const [res, access, streets, blocks, scene, lineData, bc] = await Promise.all([
    json("data/wasl_results.json"), json("data/catchment.json"), json("data/streets.geojson"),
    json("media/scene/buildings.json"), json("media/scene/scene.json"), soft("data/line.json"), soft("data/business_case.json")]);
  R = res; D = res.design; REACHED = access; LINE = lineData; BC = bc;
  soft("data/shuttle_replay.json").then(report => {
    if (report && report.generated_at === R.meta.generated_at) {
      queues = report;
      if (city) panel();
      if (new URLSearchParams(location.search).get("queues") === "1") $("open-queues")?.click();
    }
  });
  state.tier = R.meta.headline_budget_egp;
  city = new CityMap($("map"), $("tip"));
  city.setCity({ origin: scene.origin_utm36n, buildings: blocks, rows: access.scene_rows, people: access.buildings.map((b) => b[2]),
    streets: streets.features, monorail: scene.monorail });
  city.describe = (b) => {
    const t0 = REACHED.base[state.time][b.row], t1 = plan()?.[b.row];
    const min = (v) => (v == null ? "no route" : `${Math.round(v / 10)} min`);
    return `<b>${b.people} commuters</b><br>${min(t0)} today${state.plan ? `, ${min(t1)} with the plan` : ""}`;
  };
  city.setOld((D.old_loops || []).map((l) => ({ ...l, name: l.id, note: `${num(l.loop_km, 1)} km loop, ${num(l.cycle_min)} min on legal streets` })));
  if (LINE) line = new LineMap($("line"), $("tip"), LINE, (slug) => lineStation(slug));
  else document.querySelector('[data-view="line"]').hidden = true;
  controls();
  $("scene").src = `scene.html?embed=1&tier=${state.tier}&time=${TIMES[state.time]}`;      // loaded ahead, so the 3D opens at once
  overview(0);
  update(true);
  window.WASL = { state, setTier, setView, story, go, city };              // for the recording script
  document.body.dataset.ready = "1";
}

const tier = () => R.budgets.find((t) => t.budget_egp === state.tier);
const detail = () => D.tiers[String(state.tier)];
const plan = () => REACHED.modes.monorail[String(state.tier)]?.[state.time];

// ------------------------------------------------------------------ map
const AREA = [-1320, -1330, 1380, 1330];
function overview(ms = 900) { city.pad = pads(); city.fit(AREA, ms); }
// in the story the caption sits bottom right, over the empty desert, and the map moves left to clear it
function pads() { return state.step >= 0 ? { l: 20, r: Math.min(420, innerWidth * 0.24), t: 20, b: 20 } : { l: 10, r: 10, t: 62, b: 86 }; }
function planBox() {
  const pts = detail().lines.flatMap((l) => l.path.map(([a, b]) => city.geo(a, b))).concat([[-60, -80], [90, 60]]);
  const x = pts.map((p) => p[0]), y = pts.map((p) => p[1]);
  return [Math.min(...x) - 120, Math.min(...y) - 120, Math.max(...x) + 120, Math.max(...y) + 120];
}

function update(first = false) {
  const d = detail(), t = tier(), byId = new Map(R.candidates.map((c) => [c.id, c]));
  const picked = t.wasl_selected.map((i) => byId.get(i)).filter(Boolean);
  city.setPlan({
    lines: d.lines.map((l, i) => ({ ...l, name: `Loop ${"ABCDEFG"[i]}` })),
    docks: picked.filter((c) => c.category === "micromobility"),
    lanes: picked.filter((c) => c.category === "lane").flatMap((c) => c.segments_wgs84),
  });
  paint();
  panel();
  pressed([...$("steps").children], (b) => +b.dataset.tier === state.tier);
  post3d();
  if (first) return;
}

function paint() {
  city.showPlan = state.plan; city.showOld = state.old;
  city.lens = state.shade ? "heat" : "reach"; city.shadeKey = `sigma_${KEYS[state.time]}`;
  city.setReach(REACHED.base[state.time], state.plan ? plan() : null, REACHED.threshold);
  pressed([...$("time").children], (b) => +b.dataset.time === state.time);
  pressed([...$("show").children], (b) => (b.dataset.show === "plan") === state.plan);
  $("b-shade").classList.toggle("on", state.shade); $("b-shade").setAttribute("aria-pressed", String(state.shade));
  $("b-old").classList.toggle("on", state.old); $("b-old").setAttribute("aria-pressed", String(state.old));
  $("key").innerHTML = state.shade
    ? `<b>Streets at ${TIMES[state.time]}, mid July</b><div><i class="ramp"></i>full sun to full shade</div>`
    : `<b>Reach the station in 15 min at ${TIMES[state.time]}</b>
       ${state.plan ? `<div><i style="background:${COLOR.gained}"></i>with the plan</div>` : ""}
       <div><i style="background:${COLOR.today}"></i>already today</div><div><i style="background:${COLOR.homes}"></i>cannot</div>
       ${state.plan && detail().lines.length ? `<div><i class="bar" style="background:${COLOR.plan}"></i>shuttle loop</div>` : ""}
       ${state.plan && detail().docks ? `<div><i class="bar" style="background:${COLOR.scooter}"></i>scooter lane and docks</div>` : ""}
       ${state.old ? `<div><i class="bar" style="background:${COLOR.old}"></i>loop from our first plan</div>` : ""}`;
  if (state.shade) loadShade();
}
async function loadShade() {
  const i = state.time;
  shadows[i] ??= json(`data/shadows_${TIMES[i].replace(":", "")}.geojson`).then((g) => {
    const rings = [];
    const add = (geom) => {
      if (geom.type === "Polygon") rings.push(geom.coordinates[0].map(([a, b]) => city.geo(a, b)));
      else if (geom.type === "MultiPolygon") geom.coordinates.forEach((p) => rings.push(p[0].map(([a, b]) => city.geo(a, b))));
    };
    (g.features || [{ geometry: g }]).forEach((f) => f.geometry && add(f.geometry));
    return rings;
  }).catch(() => []);
  const rings = await shadows[i];
  if (i === state.time) { city.shade = rings; city.dirty = true; }
}

function setTier(b) { state.tier = b; state.plan = true; update(); }
function setView(v) {
  state.view = v;
  $("map").hidden = v !== "map"; $("line").hidden = v !== "line"; $("scene").hidden = v !== "3d";
  $("tip").hidden = true;
  $("controls").hidden = $("key").hidden = v !== "map";
  $("budget").hidden = v === "line";
  pressed([...document.querySelectorAll(".tabs button")], (b) => b.dataset.view === v);
  if (v === "3d") post3d();
  if (v === "map") city.resize();
  if (v === "line") { line.resize(); line.home(); }
  panel();
}
function post3d(chapter, more = {}) {
  const f = $("scene");
  if (f.src) f.contentWindow?.postMessage({ wasl_tier: state.tier, wasl_scenario: "monorail", wasl_time: TIMES[state.time], wasl_chapter: chapter,
    wasl_story: state.step >= 0, ...more }, location.origin);
}
/** The story's 3D step plays the 40-second flight as soon as the scene is ready. */
let sceneReady = false;
addEventListener("message", (e) => {
  if (e.origin !== location.origin || e.source !== $("scene").contentWindow || !e.data?.wasl_scene_ready) return;
  sceneReady = true;
  if (state.step >= 0 && state.view === "3d") flyStation(); else post3d();
});
function flyStation() { if (sceneReady) post3d(undefined, { wasl_flight: true }); }

// ------------------------------------------------------------------ panel
function countUp(el, to) {
  const from = Number(el.dataset.v || 0), t0 = performance.now();
  el.dataset.v = to;
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { el.textContent = `+${num(to)}`; return; }
  const tick = (t) => {
    const k = Math.min(1, (t - t0) / 700);
    el.textContent = `+${num(from + (to - from) * (1 - (1 - k) ** 3))}`;
    if (k < 1 && el.isConnected) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

const bar = (label, v, max, color, unit = "") => `<div class="row"><span>${label}</span><div class="track">
  <i style="width:${Math.max(0.5, 78 * v / max)}%;background:${color}"></i><b>${unit}${num(v)}</b></div></div>`;

function panel() {
  const box = $("panel");
  if (state.view === "line") { box.innerHTML = linePanel(); box.scrollTop = 0; wireLine(); return; }
  const t = tier(), d = detail(), s = D.stress[String(state.tier)], base = R.baseline, before = box.querySelector(".hero .n")?.dataset.v || 0;
  const max = Math.max(t.wasl_unlocked_riders, d.best_old.riders, d.operator?.riders || 0);
  const bc = BC?.tiers?.find((x) => x.budget_egp === state.tier)?.wasl_file;
  const span = Math.max(s.new_p95, s.best_old_p95) * 1.06, at = (v) => `${(100 * v / span).toFixed(1)}%`;
  const top = Math.max(50, ...REACH.map(([k]) => t.access_15m_pct[k]));
  box.innerHTML = `
  <section class="hero">
    <div class="n" data-v="${before}">+${num(before)}</div>
    <p class="l">more riders a day at Narges</p>
    <p class="s">${num(base.riders)} today, ${num(base.riders + t.wasl_unlocked_riders)} with the ${tierName(state.tier)} plan. Modelled, not counted.</p>
  </section>
  <section><h2>What ${money(t.wasl_cost_egp)} builds and runs for a year</h2>
    <ul class="builds">
      ${d.lines.map((l, i) => `<li><i>${"ABCDEFG"[i]}</i><div><b>Shuttle loop, ${l.vans} ${l.vans > 1 ? "vans" : "van"}</b>
        <span>every ${num(l.every_min)} min${l.peak_only ? " at peak hours" : " all day"}, ${l.stops.length} stops, ${num(l.loop_km, 1)} km</span></div></li>`).join("")}
      ${d.docks ? `<li><i class="sc">${d.docks}</i><div><b>Scooter ${d.docks > 1 ? "docks" : "dock"}</b><span>${d.scooters} scooters, ${num(d.lane_m / 1000, 1)} km of protected lane on busy streets</span></div></li>` : ""}
    </ul>
    ${d.lines.length && d.lines.every(l => queues?.tiers?.[state.tier]?.[l.id])
      ? '<button id="open-queues">Test the morning queue <span aria-hidden="true">↗</span></button>' : ""}
  </section>
  <section><h2>Who can reach the station in 15 minutes</h2>
    <div class="swatches"><span><i style="background:var(--today)"></i>today</span><span><i style="background:var(--plan)"></i>with the plan</span></div>
    <div class="reach">${REACH.map(([k, lab]) => `<div class="row"><div class="lab">${lab}<span>${num(base.access_15m_pct[k], 1)}% to <b>${num(t.access_15m_pct[k], 1)}%</b></span></div>
      <div class="track"><i class="after" style="width:${100 * t.access_15m_pct[k] / top}%"></i><i class="before" style="width:${100 * base.access_15m_pct[k] / top}%"></i></div></div>`).join("")}</div>
  </section>
  <section><h2>Same money, other ways to spend it</h2>
    <div class="bars">
      ${bar("Designed as one network", t.wasl_unlocked_riders, max, "var(--plan)", "+")}
      ${bar("Best plan from our first site list", d.best_old.riders, max, "var(--old)", "+")}
      ${bar("Best projects picked one by one", t.naive_unlocked_riders, max, "var(--today)", "+")}
    </div>
    ${d.operator ? `<p class="note">If a scooter company brought its own ${d.operator.scooters} scooters, the best plan would change to ${d.operator.docks} docks${d.operator.lines ? ` and ${d.operator.lines} shuttle loop${d.operator.lines > 1 ? "s" : ""}` : ""}: +${num(d.operator.riders)} riders.</p>` : ""}
  </section>
  <section><h2>If our behaviour numbers are 25% off</h2>
    <div class="bars">
      ${[["Designed network", "new", "var(--plan)"], ["Best plan from the first list", "best_old", "var(--old)"]].map(([lab, k, c]) => `<div class="row"><span>${lab}</span>
        <div class="range" title="Middle 90% of ${D.n_worlds} test worlds"><i style="left:${at(s[`${k}_p5`])};width:${(100 * (s[`${k}_p95`] - s[`${k}_p5`]) / span).toFixed(1)}%;background:${c}"></i><em style="left:${at(s[`${k}_p50`])}"></em></div></div>`).join("")}
    </div>
    <div class="axis"><span>0</span><span>+${num(span / 2)}</span><span>+${num(span)} riders a day</span></div>
    <p class="note">Bars hold 90% of ${D.n_worlds} test worlds: +${num(s.new_p5)} to +${num(s.new_p95)} for the network. It beats the first list in ${num(s.beats_best_old_pct)}% of them.</p>
  </section>
  <section><h2>Money, every cost on the bill</h2>
    <dl class="kv">
      <dt>Build once</dt><dd>${money(d.capital_egp)}</dd>
      <dt>Run each year</dt><dd>${money(d.running_egp_year)}</dd>
      <dt>New train fares each year</dt><dd>${money(d.fares_egp_year)}</dd>
      <dt>Running cost covered by fares</dt><dd>${num(d.fares_cover_pct)}%</dd>
      <dt>Full cost per new trip</dt><dd>EGP ${num(d.egp_per_new_trip, 1)}</dd>
      ${bc ? `<dt>Worth to society per pound, 10 years</dt><dd>${num(bc.social_view.bcr, 1)}</dd>
      <dt>CO₂ avoided each year</dt><dd>${num(bc.co2_t_per_year)} t</dd>` : ""}
    </dl>
    <p class="note">Fares alone do not pay for it. Like any feeder bus, it needs a yearly budget.</p>
  </section>
  <section><h2>We checked our own numbers</h2>${history()}</section>
  <section><details><summary>Every assumption</summary><dl>${Object.entries(R.assumptions).filter(([, a]) => a.source && typeof a.value !== "object")
    .map(([k, a]) => `<div><dt>${k.replace(/[_.]/g, " ")}: ${typeof a.value === "number" ? num(a.value, a.value % 1 ? 2 : 0) : a.value}</dt><dd>${a.source}</dd></div>`).join("")}</dl></details></section>
  <section><p class="note" style="margin:0">Streets: OpenStreetMap contributors. Buildings: GlobalBuildingAtlas (CC BY-NC 4.0). Shuttle loops and stops were checked on satellite images, not on site. Docks and lanes are desk designs.</p></section>`;
  countUp(box.querySelector(".hero .n"), t.wasl_unlocked_riders);
  if ($("open-queues")) $("open-queues").onclick = () => openQueues(queues, d.lines, state.tier, city);
}

function history() {
  const h = D.history;
  return `<ol class="steps">
    <li><b>+${num(h.submitted)}</b><span>The EGP 5M plan we submitted</span></li>
    <li><b>+${num(h.seats_and_waiting)}</b><span>The same plan once vans have seats and a real timetable</span></li>
    <li><b>+${num(h.legal_streets)}</b><span>And once vans keep to legal, public streets: one loop grows to ${num(Math.max(...h.loops.map((l) => l.legal_loop_km)), 1)} km</span></li>
    <li class="win"><b>+${num(h.redesigned)}</b><span>Redesigned from scratch under those rules</span></li></ol>`;
}

// ------------------------------------------------------------------ whole line
function linePanel() {
  const st = LINE.stations, max = Math.max(...st.map((s) => s.riders));
  return `<section class="hero"><div class="n" style="font-size:52px">${num(st[0].riders / st.find((s) => s.slug === "narges").riders, 1)}×</div>
      <p class="l">the gain of Narges, at ${st[0].name}</p>
      <p class="s">The same EGP 5M, designed the same way at ${st.length} of the line's 22 stations.</p></section>
    <section><h2>New riders a day for EGP 5M</h2><ol class="rank">${st.map((s) => `<li><button data-slug="${s.slug}" class="${s.slug}">
      <span class="name"><b>${s.name}</b><span>+${num(s.riders)}</span></span><i style="width:${100 * s.riders / max}%"></i></button></li>`).join("")}</ol></section>
    ${LINE.splits ? `<section><h2>EGP 20M for the whole line</h2><p class="note" style="margin:0 0 10px">The best way to share it adds +${num(LINE.splits[2].riders)} riders a day:</p>
      <dl class="kv">${LINE.splits[2].picks.slice().sort((a, b) => b.riders - a.riders).map((q) => `<dt>${st.find((s) => s.slug === q.slug).name}</dt><dd>${money(q.budget_egp)}, +${num(q.riders)}</dd>`).join("")}</dl></section>` : ""}
    <section id="line-note"><p class="note" style="margin:0">A ranking to decide where to look next, not a plan. Each home counts for its nearest station only, so Narges is a little lower here. Nobody has checked these sites, most station entrances are assumed,
      and the Metro near Cairo Stadium is not counted. Narges is in teal.</p></section>`;
}
function wireLine() {
  document.querySelectorAll(".rank button").forEach((b) => b.addEventListener("click", () => lineStation(b.dataset.slug)));
}
function lineStation(slug) {
  document.querySelectorAll(".rank button").forEach((b) => b.classList.toggle("on", b.dataset.slug === slug));
  const s = LINE.stations.find((x) => x.slug === slug);
  line.focus(slug);
  $("line-note").innerHTML = `<h2>${s.name}</h2><dl class="kv"><dt>Commuters nearby</dt><dd>${num(s.commuters)}</dd><dt>Modelled riders today</dt><dd>${num(s.base)}</dd>
    <dt>With EGP 5M</dt><dd>+${num(s.riders)}</dd><dt>What it buys</dt><dd>${[s.vans && `${s.vans} ${s.vans > 1 ? "vans" : "van"}`, s.docks && `${s.docks} ${s.docks > 1 ? "docks" : "dock"}`].filter(Boolean).join(", ")}</dd>
    <dt>Reach in 15 min, 08:00</dt><dd>${num(s.access0, 1)}% to ${num(s.access1, 1)}%</dd></dl>
    <p class="note">Desk scan, not site-checked.${s.assumed ? " Station entrances are assumed." : ""}</p>`;
}

// ------------------------------------------------------------------ story
const STORY = [
  { view: "map", set: { plan: false, old: false, shade: false, time: 0 }, box: AREA,
    h: () => "Narges has a monorail. Most people around it can't get to it.",
    p: () => `${num(R.meta.total_commuters)} commuters live in this picture. In the morning only ${num(R.baseline.access_15m_pct.std_08)}% can reach the station in 15 minutes.` },
  { set: { plan: false, shade: true, time: 1 }, box: [-760, -700, 800, 620],
    h: () => "At 13:30 in July, it drops to " + num(R.baseline.access_15m_pct.std_13) + "%.",
    p: () => "Shade worked out from the height of 4,993 buildings. The orange streets have almost none." },
  { set: { plan: false, shade: false, old: true, time: 0 }, box: AREA,
    h: () => "Our first plan did not survive our own check.",
    p: () => { const l = D.history.loops.reduce((a, b) => (b.legal_loop_km > a.legal_loop_km ? b : a));
      return `On real one-way streets, one of its shuttle loops grows to ${num(l.legal_loop_km, 1)} km and ${num(l.legal_cycle_min)} minutes. The promised ${num(D.history.submitted)} riders become ${num(D.history.legal_streets)}.`; } },
  { set: { plan: true, shade: false, old: false, time: 0 }, box: "plan",
    h: () => `Redesigned: ${detail().lines.length === 1 ? "one loop" : `${["zero", "one", "two", "three", "four"][detail().lines.length]} loops`}, ${detail().lines.reduce((s, l) => s + l.vans, 0)} vans.`,
    p: () => `A van every ${num(Math.max(...detail().lines.map((l) => l.every_min)))} minutes, only on public streets it may legally drive, with every seat counted. The search tried tens of thousands of layouts.` },
  { set: { plan: true, time: 0 }, box: AREA,
    h: () => `+${num(tier().wasl_unlocked_riders)} riders a day for ${money(tier().wasl_cost_egp)}.`,
    p: () => `Reach goes from ${num(R.baseline.access_15m_pct.std_08)}% to ${num(tier().access_15m_pct.std_08)}%. After dark, for women, from ${num(R.baseline.access_15m_pct.fem_19)}% to ${num(tier().access_15m_pct.fem_19)}%. In a wheelchair, from ${num(R.baseline.access_15m_pct.whl_13, 1)}% to ${num(tier().access_15m_pct.whl_13, 1)}%.` },
  { view: "3d", h: () => "The station, rebuilt from a dashcam drive.", p: () => "Its shape was fitted to real video frames. The crossing and the green lane are a concept, not part of this plan." },
  { view: "line", left: true, if: () => LINE, h: () => `The same money could do ${num(LINE.stations[0].riders / LINE.stations.find((s) => s.slug === "narges").riders, 1)} times as much up the line.`,
    p: () => `We ran the same design at ${LINE.stations.length} stations. ${LINE.stations[0].name} comes first. Each needs a site visit before it is a plan.` },
];
function steps() { return STORY.filter((s) => !s.if || s.if()); }
function story(on = true) {
  if (!on) {
    state.step = -1; document.body.classList.remove("telling"); $("caption").hidden = true; $("story-start").textContent = "Start the story";
    Object.assign(state, { plan: true, old: false, shade: false });
    setView("map"); paint(); requestAnimationFrame(() => { city.resize(); overview(); });
    return;
  }
  document.body.classList.add("telling"); $("story-start").textContent = "Leave the story";
  state.tier = R.meta.headline_budget_egp; update(); go(0);
}
function go(i) {
  const list = steps(); i = Math.max(0, Math.min(list.length - 1, i));
  state.step = i; const s = list[i];
  Object.assign(state, s.set || {});
  setView(s.view || "map");
  if ((s.view || "map") === "map") {
    if (state.old) city.oldBorn = performance.now();
    if (state.plan && s.box === "plan") city.born = performance.now();
    paint();
    requestAnimationFrame(() => { city.resize(); city.pad = pads(); city.fit(s.box === "plan" ? planBox() : s.box, 1500); });
  }
  if (s.view === "3d") flyStation(); else post3d(undefined, { wasl_flight: false });
  $("caption").classList.toggle("right", !s.left && s.view !== "3d");
  if (s.view === "line") requestAnimationFrame(() => { line.resize(); line.home(); });
  $("caption").hidden = false;
  $("caption").innerHTML = `<h2>${s.h()}</h2><p>${s.p()}</p><nav><button data-d="-1">Back</button><button data-d="1">${i === list.length - 1 ? "Finish" : "Next"}</button><span>${i + 1} of ${list.length}</span></nav>`;
  $("caption").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
    if (b.dataset.d === "1" && i === list.length - 1) story(false); else go(i + +b.dataset.d);
  }));
}

// ------------------------------------------------------------------ controls
function controls() {
  $("steps").innerHTML = R.budgets.map((t) => `<button data-tier="${t.budget_egp}"><b>${tierName(t.budget_egp)}</b><span>+${num(t.wasl_unlocked_riders)}</span></button>`).join("");
  $("steps").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) setTier(+b.dataset.tier); });
  $("time").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.time = +b.dataset.time; paint(); post3d(); } });
  $("show").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.plan = b.dataset.show === "plan"; if (state.plan) city.born = performance.now(); paint(); } });
  $("b-shade").addEventListener("click", () => { state.shade = !state.shade; if (state.shade && state.time === 0) state.time = 1; paint(); });
  $("b-old").addEventListener("click", () => { state.old = !state.old; city.oldBorn = performance.now(); paint(); });
  document.querySelector(".tabs").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { if (state.step >= 0) story(false); setView(b.dataset.view); } });
  $("story-start").addEventListener("click", () => story(state.step < 0));
  addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.("input, select, textarea")) return;
    const k = e.key.toLowerCase(), telling = state.step >= 0;
    if (telling && ["arrowright", "pagedown", " ", "enter"].includes(k) && !(k === " " || k === "enter" ? e.target.closest?.("button") : false)) { go(state.step + 1); e.preventDefault(); }
    else if (telling && ["arrowleft", "pageup"].includes(k)) { go(state.step - 1); e.preventDefault(); }
    else if (telling && k === "escape") story(false);
    else if (!telling && (k === "arrowright" || k === "arrowleft") && state.view !== "line") {
      const i = R.budgets.findIndex((t) => t.budget_egp === state.tier) + (k === "arrowright" ? 1 : -1);
      if (R.budgets[i]) setTier(R.budgets[i].budget_egp); e.preventDefault();
    } else if (k === "s") story(!telling);
    else if (k === "v") setView(state.view === "3d" ? "map" : "3d");
    else if (k === "l" && LINE) setView(state.view === "line" ? "map" : "line");
    else if (k === "t" && state.view === "map") { state.plan = !state.plan; if (state.plan) city.born = performance.now(); paint(); }
    else if (k === "h" && state.view === "map") $("b-shade").click();
    else if (k === "o" && state.view === "map") $("b-old").click();
  });
}

main().catch((e) => {
  console.error(e);
  $("panel").innerHTML = `<section class="hero"><p class="l">The results could not be loaded.</p><p class="s">Open this page through a local server, for example <code>python -m http.server -d web</code>.</p></section>`;
});
