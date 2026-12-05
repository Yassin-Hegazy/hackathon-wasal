# Video extras (branch `t3/video-extras`)

Added on top of `main` 7a580ab, in new files so they merge cleanly with other work on `app.js` / `scene.js`.
New files: `web/video.js`, `web/video.css`, `web/scene_video.js`, `scripts/09_attribution.py`,
`web/data/attribution.json`. Changed: one `<link>` + one `<script>` line in `index.html`, one `<script>` line in
`scene.html`, the Drive button in `street3d.html` is hidden.

| What | Where | Show it in the video |
|---|---|---|
| KPI ribbon: +riders, 15-min access, payback, CO2, cars/day for the chosen budget | top of the map (bottom in 3D) | always on: changes when you click a budget |
| "Compare with one-at-a-time": teal halo on fixes only WASL buys, dashed amber on fixes one-at-a-time would buy instead, plus the money it leaves unspent | map button, on by default | 2M tier: one-at-a-time spends EGP 1.31 M and is stuck with 0.69 M |
| Flowing dashes along the scooter routes into the station | map | any tier |
| "Who earns the riders": exact Shapley credit per dock, pair overlap matrix (red = docks sharing homes), optimality check | panel, under the synergy block | 5M: alone the 6 docks claim 1,036 riders, together 967 (69 shared). Pair M-05 + M-11: −35 |
| Optimality check: every affordable bundle scored | same block | 1M and 2M: WASL's pick is the global best (2M: all 2,147 bundles checked); one-at-a-time ranks #21 at 2M. 3M+ has over 40,000 bundles (modular sidewalk sections), so no exact check there |
| Orbit button (slow auto-orbit, drag stops it) and a 0.65 s cross-fade between Today and Proposed | 3D toolbar | aerial B-roll; Today ⇄ Proposed |

Rerun after any engine change (needs `wasl_results.json` from 03 first, ~2 min):

    .venv/Scripts/python.exe scripts/09_attribution.py

**After the inclusive merge (EV shuttles + ramp sections), the exact check is a warning, not a boast:** at 1M the
best bundle is M-02 alone (209 riders) and at 2M one shuttle loop EV-01 (427), both better than the local search's
pick. Don't claim "global best" in the voice-over until the search is fixed; the app shows this honestly.
