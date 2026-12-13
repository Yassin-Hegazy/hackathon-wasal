// WASL video layer: KPI ribbon, "compare with one-at-a-time" map overlay, flowing connector
// routes and the "who earns the riders" block (exact Shapley credit + pair overlap).
// Loaded after app.js and reads its globals (R, BC, state, map, candLatLngs). Adds its own
// layers and DOM only, so app.js stays untouched.
(() => {
  const AMBER = "#d98a1c", TEAL = "#0f7c8c";
  const fmt = (x, d = 0) => (x == null ? "–" : Number(x).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d }));
  let A = null, lastTier = null, lastView = null, diffOn = false;   // overlay off by default: cleaner first view
  let gDiff = null, gFlow = null;
  const egpM = (x) => `EGP ${(x / 1e6).toFixed(2)} M`;

  // ---------------------------------------------------------------- KPI ribbon
  const ribbon = document.createElement("div");
  ribbon.className = "kpi-ribbon";
  ribbon.setAttribute("aria-live", "polite");

  function bcTier(t) { return (BC && BC.tiers || []).find((x) => x.budget_egp === t); }

  function renderRibbon(tier) {
    const base = R.baseline || {};
    const b0 = base.access_15m_pct ? base.access_15m_pct.std_08 : null;
    const b1 = tier.access_15m_pct ? tier.access_15m_pct.std_08 : null;
    const bc = bcTier(tier.budget_egp);
    const pay = tier.wasl_metrics?.annual_expenses_egp != null
      ? (tier.payback_months == null ? null : tier.payback_months / 12)
      : bc?.wasl_recipe?.operator_view?.payback_years;
    const m = tier.wasl_metrics || {};
    const pct = base.riders ? Math.round(100 * tier.wasl_unlocked_riders / base.riders) : null;
    const budget = `EGP ${fmt(tier.budget_egp / 1e6, tier.budget_egp % 1e6 ? 1 : 0)}M`;
    ribbon.innerHTML = `
      <div class="k tag"><b>${budget} plan</b><small>modelled</small></div>
      <div class="k lead"><b>+${fmt(tier.wasl_unlocked_riders)}</b><small>riders a day${pct != null ? ` (+${pct}%)` : ""}</small></div>
      <div class="k"><b>${fmt(b0, 0)}% → ${fmt(b1, 0)}%</b><small>reach the station in 15 min</small></div>
      <div class="k"><b>${pay != null ? fmt(pay, 1) + " y" : "–"}</b><small>payback (discounted)</small></div>
      <div class="k opt"><b>${fmt(m.co2_tons_year)} t</b><small>CO₂ avoided a year</small></div>
      <div class="k opt"><b>${fmt(m.cars_removed_day)}</b><small>cars off the road a day</small></div>`;
  }

  // ---------------------------------------------------------------- map overlays
  function cand(id) { return R.candidates.find((c) => c.id === id); }

  function drawDiff(tier) {
    gDiff.clearLayers();
    const w = new Set(tier.wasl_selected), n = new Set(tier.naive_selected);
    const onlyW = [...w].filter((i) => !n.has(i)), onlyN = [...n].filter((i) => !w.has(i));
    $legendDiff.hidden = !diffOn || (!onlyW.length && !onlyN.length);
    const left = tier.budget_egp - (tier.naive_cost_egp || 0);
    $legendDiff.querySelector(".why").innerHTML = left > 0.15 * tier.budget_egp
      ? `One-at-a-time spends ${egpM(tier.naive_cost_egp)} and gets stuck with <b>${egpM(left)} it can't use</b>; WASL spends ${egpM(tier.wasl_cost_egp)}.`
      : `Same money, different docks: WASL avoids docks that share homes.`;
    if (!diffOn) return;
    for (const [ids, color, dash, label] of [[onlyW, TEAL, null, "WASL only"], [onlyN, AMBER, "6 8", "one-at-a-time only"]]) {
      for (const id of ids) {
        const c = cand(id); if (!c) continue;
        const ll = candLatLngs(c);
        const opts = { color, weight: dash ? 4 : 18, opacity: dash ? 0.95 : 0.28, dashArray: dash, lineCap: "round",
                       interactive: false, className: dash ? "ghost" : "halo" };
        const lyr = ll ? L.polyline(ll, opts)
                       : L.circleMarker([c.lat, c.lon], { ...opts, radius: dash ? 13 : 16, fill: !dash, fillOpacity: dash ? 0 : 0.2 });
        lyr.addTo(gDiff);
        if (dash) {
          const at = [c.lat, c.lon];
          L.marker(at, { interactive: false, icon: L.divIcon({ className: "ghost-label", html: `${id} · ${label}`, iconSize: null }) }).addTo(gDiff);
        }
      }
    }
  }

  function drawFlow(tier) {
    gFlow.clearLayers();
    for (const f of tier.connector_routes_geojson || []) {
      const ll = f.geometry.coordinates.map(([x, y]) => [y, x]);
      L.polyline(ll, { color: "#ffffff", weight: 3, opacity: 0.95, dashArray: "2 16", lineCap: "round",
                       className: "flow", interactive: false, pane: "flowPane" }).addTo(gFlow);
    }
  }

  let $legendDiff;
  function initMapBits() {
    if (!map || gDiff) return;
    map.createPane("flowPane").style.zIndex = 450;
    map.getPane("flowPane").style.pointerEvents = "none";
    gDiff = L.layerGroup().addTo(map);
    gFlow = L.layerGroup().addTo(map);
    const mc = document.querySelector(".map-controls");
    const btn = document.createElement("button");
    btn.className = "diff-btn"; btn.type = "button";
    btn.textContent = "Compare with one-at-a-time";
    btn.setAttribute("aria-pressed", "false");
    btn.title = "Teal halo: fixes only WASL buys. Dashed amber: fixes buying the best riders-per-pound one at a time would buy instead.";
    btn.onclick = () => { diffOn = !diffOn; btn.classList.toggle("on", diffOn); btn.setAttribute("aria-pressed", String(diffOn)); lastTier = null; };
    mc && mc.prepend(btn);
    $legendDiff = document.createElement("div");
    $legendDiff.className = "diff-legend";
    $legendDiff.innerHTML = `<div><span class="sw halo"></span>only WASL buys <span class="sw ghost"></span>one-at-a-time buys instead</div><div class="why"></div>`;
    document.querySelector(".mapwrap").appendChild($legendDiff);
  }

  // ---------------------------------------------------------------- who earns the riders
  const block = document.createElement("details");
  block.className = "block fold"; block.id = "credit-block";
  block.innerHTML = `<summary><h2>Who earns the riders</h2></summary>
    <p class="note">Each fix's fair share of the bundle's riders (exact Shapley value over every subset, same engine).
      Red pairs compete for the same homes: one-at-a-time ranking counts those riders twice.</p>
    <div id="credit"></div><div id="pairs"></div><div id="cert"></div>`;

  function renderCredit(tier) {
    if (!A) return;
    const row = (A.tiers || []).find((t) => t.budget_egp === tier.budget_egp);
    const box = block.querySelector("#credit");
    if (!row) { box.innerHTML = `<p class="note">Computed for bundles of up to six fixes (EGP 1–5 M).</p>`; }
    else {
      const max = Math.max(...row.ids.map((i) => row.alone[i]));
      const lines = row.ids.slice().sort((a, b) => row.shapley[b] - row.shapley[a]).map((i) => {
        const lost = row.alone[i] - row.shapley[i];
        return `<div class="cr"><span class="lab">${i}</span>
          <span class="track"><span class="fill" style="width:${100 * row.shapley[i] / max}%"></span>${lost > 0.5 ? `<span class="lost" style="left:${100 * row.shapley[i] / max}%;width:${100 * lost / max}%"></span>` : ""}</span>
          <span class="val">${fmt(row.shapley[i])}</span></div>`;
      }).join("");
      const dbl = row.sum_alone - row.joint;
      box.innerHTML = `<div class="crs">${lines}</div>
        <p class="note">Ranked alone, these fixes claim <b>${fmt(row.sum_alone)}</b> riders; together they get <b>${fmt(row.joint)}</b>.
        ${dbl > 0.5 ? `<span class="neg">${fmt(dbl)} riders would be counted twice</span> (hatched).` : "No homes are shared: they add up."}</p>`;
    }
    const P = A.pairs, ids = P ? P.ids.filter((i) => tier.wasl_selected.includes(i) || tier.naive_selected.includes(i)) : [];
    const pb = block.querySelector("#pairs");
    if (!P || ids.length < 2) { pb.innerHTML = ""; }
    else {
      const get = (a, b) => P.interaction[`${a}|${b}`] ?? P.interaction[`${b}|${a}`] ?? 0;
      const mx = Math.max(1, ...Object.values(P.interaction).map(Math.abs));
      let h = `<table class="pairs"><tr><th></th>${ids.map((i) => `<th>${i}</th>`).join("")}</tr>`;
      for (const a of ids) {
        h += `<tr><th>${a}</th>` + ids.map((b) => {
          if (a === b) return `<td class="self"></td>`;
          const v = get(a, b), s = Math.min(1, Math.abs(v) / mx);
          const bg = Math.abs(v) < 0.5 ? "#f4f6f8" : v < 0 ? `rgba(200,66,59,${0.15 + 0.75 * s})` : `rgba(47,125,79,${0.15 + 0.75 * s})`;
          return `<td style="background:${bg};color:${s > 0.55 ? "#fff" : "inherit"}" title="${a} + ${b}: ${v > 0 ? "+" : ""}${fmt(v, 1)} riders vs adding them up">${Math.abs(v) < 0.5 ? "0" : (v > 0 ? "+" : "") + fmt(v)}</td>`;
        }).join("") + `</tr>`;
      }
      pb.innerHTML = h + `</table><p class="note">Riders gained (green) or lost (red) by building a pair together instead of
        adding their separate totals. Fixes shown: this tier's WASL and one-at-a-time picks.</p>`;
    }
    const c = (A.certificate || []).find((x) => x.budget_egp === tier.budget_egp);
    block.querySelector("#cert").innerHTML = c
      ? `<div class="cert ${c.wasl_is_optimal ? "ok" : ""}">${c.wasl_is_optimal ? "✓ Checked against all" : "Checked against all"}
          <b>${fmt(c.n_bundles)}</b> affordable bundles at this budget: ${c.wasl_is_optimal ? "WASL's pick is the <b>global best</b>" : `best is ${c.best.join(", ")}`}.
          One-at-a-time's pick ranks <b>#${fmt(c.naive_rank)}</b>.</div>`
      : `<div class="cert">At this budget there are more than 40,000 affordable bundles, too many to check one by one; WASL uses local search with paired swaps here.</div>`;
  }

  // ---------------------------------------------------------------- wiring
  function tick() {
    if (typeof R === "undefined" || !R || !state.tier) return;
    if (!ribbon.isConnected) {
      (document.getElementById("kpi-slot") || document.querySelector(".mapwrap")).appendChild(ribbon);
      const syn = document.getElementById("synergy-block");
      syn && syn.after(block);
    }
    initMapBits();
    const view = document.querySelector(".mapwrap").classList.contains("is3d");
    if (state.tier === lastTier && view === lastView) return;
    lastTier = state.tier; lastView = view;
    const tier = R.budgets.find((t) => t.budget_egp === state.tier);
    if (!tier) return;
    renderRibbon(tier);
    renderCredit(tier);
    if (gDiff) { drawDiff(tier); drawFlow(tier); }
  }

  fetch("data/attribution.json").then((r) => (r.ok ? r.json() : null)).then((j) => { A = j; lastTier = null; }).catch(() => {});
  setInterval(tick, 200);
})();
