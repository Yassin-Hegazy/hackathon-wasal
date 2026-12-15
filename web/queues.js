// Results only. All dispatch decisions and rider-level measurements run offline.
const cases = {
  scheduled: ["Regular service", "People arrive at random over two hours."],
  pulse: ["Rush of arrivals", "Half of expected arrivals come during the middle 30 minutes."],
  traffic: ["Slower traffic", "Every loop takes 20% longer, including stops."],
  outage: ["One van out", "One van is unavailable on this loop for the full morning."],
  irregular: ["Bunched vans", "Each lap runs up to 20% faster or slower, so gaps build up."],
  delay: ["Delayed reports", "New arrivals take two minutes to appear in downstream counts."],
  combined: ["Both", "Uneven laps and a two-minute lag in queue reports."],
};
const pct = v => v > 0 && v < .05 ? "<0.1%" : v.toFixed(1) + "%";
const letter = i => String.fromCharCode(65 + i);

function mapOf(line, city) {
  const points = line.path.map(p => city.geo(...p));
  const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
  const x = Math.min(...xs), y = Math.max(...ys);
  const width = Math.max(...xs) - x, height = y - Math.min(...ys);
  const scale = Math.min(296 / width, 287 / height);
  const xy = p => [180 + (p[0] - x - width/2)*scale, 180 + (y - p[1] - height/2)*scale];
  const curve = pts => "M" + pts.map(p => xy(p).map(Math.round).join(",")).join("L");
  const roads = city.streets.filter(r => r.pts.some(p => xy(p).every(n => n > -25 && n < 385)));
  const [sx, sy] = xy(points[0]);
  return `<svg viewBox="0 0 360 360" role="img" aria-label="Narges shuttle stops numbered in pickup order, north up">
    <path d="${roads.map(r => curve(r.pts)).join("")}" stroke="#d8d7cd" stroke-width="1.6" fill="none"/>
    <path d="${curve(points)}" fill="none" stroke="white" stroke-width="8"/>
    <path d="${curve(points)}" fill="none" stroke="var(--plan)" stroke-linejoin="round" stroke-width="4"/>
    <g transform="translate(${sx} ${sy})"><rect x="-8" y="-8" width="16" height="16" fill="var(--ink)" rx="3"/>
      <text y="-14" x="0" text-anchor="${sx>260?'end':sx<100?'start':'middle'}" class="q-station">Narges</text></g>
    ${line.stops.map((pt,i) => `<g class="q-pin" data-pin="${i}" transform="translate(${xy(city.geo(...pt)).join(' ')})">
      <circle r="12"/><text y="4.5" text-anchor="middle">${i+1}</text></g>`).join("")}
    <path d="M18 334h${200*scale}" stroke="currentColor" stroke-width="2"/>
    <text x="18" y="350" font-size="12">200 m</text>
  </svg>`;
}

export function openQueues(report, lines, budget, city) {
  const dialog = document.createElement("dialog");
  dialog.id = "queues";
  dialog.setAttribute("aria-labelledby","q-title");
  dialog.innerHTML = `<header><div><p>EL-NARGES &nbsp; / &nbsp; MORNING SIMULATION &nbsp; / &nbsp; EGP&nbsp;${budget/1e6}M</p>
    <h2 id="q-title">Who waits longer than 10 minutes?</h2></div>
    <button class="q-close" aria-label="Close simulation" autofocus>×</button></header>
    <div class="q-controls"><div class="seg" role="group" aria-label="Morning conditions"></div>
    ${lines.length > 1 ? `<label>Loop <select>${lines.map((_,i)=>`<option value="${i}">${letter(i)}</option>`).join("")}</select></label>` : ""}</div>
    <p class="q-context"></p>
    <div class="q-content"><div class="q-map"></div><div class="q-chart"></div></div>
    <div class="q-bottom"></div>
    <details><summary>How the simulation works</summary><div class="q-method"></div></details>`;
  document.body.appendChild(dialog);
  const get = selector => dialog.querySelector(selector);
  let index = 0, scenario = "scheduled";
  const highlight = i => {
    dialog.querySelectorAll("[data-pin]").forEach(el => el.classList.toggle("current", +el.dataset.pin === i));
  };
  function draw(rebuild) {
    const line = lines[index], trial = report.tiers[budget][line.id];
    if (!trial.scenarios[scenario]) scenario = "scheduled";
    if (rebuild) {
      get(".q-map").innerHTML = mapOf(line, city);
      get(".seg").innerHTML = Object.keys(trial.scenarios).map(k =>
        `<button data-case="${k}">${cases[k][0]}</button>`).join("");
    }
    for (const button of dialog.querySelectorAll("[data-case]")) {
      const on = button.dataset.case === scenario;
      button.classList.toggle("on", on);
      button.setAttribute("aria-pressed", String(on));
    }
    const run = trial.scenarios[scenario], a = run.ordinary, b = run.protected;
    const vans = line.vans - Number(scenario === "outage");
    get(".q-context").textContent = `${vans} ${vans===1?"van":"vans"} · ${report.seats} seats each · ${Math.round(line.loads["08:00"].requested)} expected requests. ${cases[scenario][1]}`;
    const maximum = 100;
    const metric = (value,label,cls) => `<div class="${cls}"><strong>${pct(value)}</strong><span>${label}</span></div>`;
    get(".q-chart").innerHTML = `<div class="q-compare" aria-live="polite">
      ${metric(a.over10_pct,"Board in stop order","q-a")}<span aria-hidden="true">→</span>
      ${metric(b.over10_pct,trial.cap?"Protect later stops":"Keep stop order","q-b")}</div>
      <div class="q-row q-heading"><span>Stop</span><span>Share waiting over 10 min</span><span>Usual</span><span>Test</span></div>
      ${a.stops_pct.map((v,i) => `<button class="q-row" data-pin="${i}" aria-label="Stop ${i+1}, usual ${pct(v)}, test ${pct(b.stops_pct[i])}. Locate on map">
        <b>${i+1}</b><span class="q-bars"><i style="width:${100*v/maximum}%"></i><i style="width:${100*b.stops_pct[i]/maximum}%"></i></span>
        <span>${pct(v)}</span><span>${pct(b.stops_pct[i])}</span></button>`).join("")}`;
    for (const row of dialog.querySelectorAll("button[data-pin]")) {
      row.onpointerenter = row.onfocus = row.onclick = () => highlight(+row.dataset.pin);
    }
    highlight(a.stops_pct.indexOf(a.worst_pct));
    const diff = run.fewer_late_mean;
    const msg = trial.cap ? `${Math.abs(diff).toFixed(1)} ${diff>=0?"fewer":"more"} long waits per simulated morning` :
      "The search kept ordinary boarding for this loop";
    get(".q-bottom").innerHTML = `<b>${msg}</b>
      ${run.fixed ? `<p>Gaps under half the timetable at all stops &nbsp; ${pct(a.all_bunched_pct)} → ${pct(b.all_bunched_pct)}.</p>` : ""}
      <p>Average wait recorded by closing time &nbsp; ${a.observed_wait_mean.toFixed(2)} → ${b.observed_wait_mean.toFixed(2)} min.
      &nbsp; Still queued at closing &nbsp; ${a.waiting_mean.toFixed(1)} → ${b.waiting_mean.toFixed(1)}.</p>`;
    get(".q-method").innerHTML = `<p>${trial.cap ?
      `At each stop, hold up to ${trial.cap} seats for people already waiting${trial.age ? " at least "+trial.age+" minutes" : ""} downstream who will see this van next. Recheck at each stop. Board local riders first if the next van would miss their 10-minute target or arrive after closing. This assumes live queue counts and arrival times.` :
      "The search found no eligible rule that ranked above ordinary boarding. Both columns show the same service."}</p>
      ${trial.cap ? `<p>${trial.spacing ? "Space empty vans by at least "+Math.round(60*trial.spacing*line.cycle_min/line.vans)+" seconds before stop 1. " : ""}If a gap differs from schedule by over 10%, cap seat holds at ${trial.fallback} for the rest of the morning. ${run.fixed ? "With the previous fixed seat rule, "+pct(run.fixed.over10_pct)+" waited over ten minutes." : ""}</p>` : ""}
      <p>WASL assigns requests to stops using the street network. We compared ${1+4*(report.seats-1)} seat rules on ${report.train} mornings per training scenario and tested dispatch settings on ${report.train*3} uneven mornings. We replayed ${report.test.toLocaleString("en")} new mornings per scenario with identical arrivals for both options. Delayed reports were excluded from selection. No field counts were available.</p>
      <p>The 95th percentile of recorded wait was ${a.observed_wait_p95.toFixed(1)} min with ordinary boarding and ${b.observed_wait_p95.toFixed(1)} min with the selected rule. The rule produced fewer long waits on ${pct(run.fewer_late_day_pct)} of mornings and more on ${pct(run.more_late_day_pct)}.</p>
      <p>Long waits include people still in line. We exclude arrivals in the final 10 minutes from that rate. Average wait counts all arrivals up to boarding or closing. This test keeps demand fixed and does not change WASL’s ridership estimate.</p>`;
  }
  get(".seg").onclick = e => { if (e.target.dataset.case) { scenario = e.target.dataset.case; draw(false); } };
  if (get("select")) get("select").onchange = e => { index = Number(e.target.value); draw(true); };
  get(".q-close").onclick = () => dialog.close();
  dialog.onclose = () => dialog.remove();
  dialog.addEventListener("keydown", e => e.stopPropagation());
  draw(true);
  dialog.showModal();
}
