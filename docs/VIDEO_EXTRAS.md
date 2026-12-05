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
| "Who earns the riders": exact Shapley credit per dock, pair overlap matrix (red = docks sharing homes), optimality check | panel, under "Do they work together?" | 5M: alone they claim 920 riders, together 861 (59 shared). Pair M-05 + M-11: −34 |
| Optimality check: every affordable bundle scored | same block | 1M–5M: WASL's pick is the global best (5M: all 3,457 bundles checked). At 2M one-at-a-time's pick ranks #10 of 46 |
| Orbit button (slow auto-orbit, drag stops it) and a 0.65 s cross-fade between Today and Proposed | 3D toolbar | aerial B-roll; Today ⇄ Proposed |

Rerun after any engine change (needs `wasl_results.json` from 03 first, ~2 min):

    .venv/Scripts/python.exe scripts/09_attribution.py

Voice-over line it supports: *"We didn't just search: we checked every one of the 3,457 bundles five million pounds can
buy. WASL's pick is the best of all of them. Buying the best fixes one at a time ranks tenth at two million: it
counts riders twice where docks share homes, and it leaves money on the table."*
