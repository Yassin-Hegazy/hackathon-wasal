# WASL | وصل — 24-Hour Execution Roadmap & Sync Gates

**Target:** Finish core engineering, audit, and visuals **today**; finalize recording, editing, and submission **tomorrow morning**.

---

## Gate 0 — Kickoff & Contract Lock (20 min · All 3 Teammates)
- [ ] Confirm pilot coordinates: **Narges Monorail Station (`30.025453, 31.459884`)**, `1.55 km` radius, `EPSG:32636`.
- [ ] Confirm JSON/GeoPackage contracts in [`docs/DATA_CONTRACTS.md`](docs/DATA_CONTRACTS.md).
- [ ] Lock published **TOD behavioral parameters + `±25%` sensitivity bounds** (`docs/SURVEY_AND_VIDEO.md`) so Teammate 2 has zero external survey dependency.

---

## Phase 1 — Parallel Foundation Build (Hours 1–3)

| Teammate 1 (GIS & Audit) | Teammate 2 (Engine & Math) | Teammate 3 (Colab, Visuals & Biz) |
|---|---|---|
| Clip GlobalBuildingAtlas (`1.shp`/`2.shp`) to Narges 1.55 km in `EPSG:32636` | Build `shadows.py` (`8:00 AM`, `1:30 PM`, `7:30 PM` 3D shadow casting) | Download 1–2 recent YouTube driving clips of South Teseen / Narges (note exact URLs for credit) |
| Extract **ground-only** OSM graph; separate Monorail viaduct & existing pedestrian overpasses | Build `graph.py` & `demand.py` (LTS 1–4 safety, 3 personas, hard-wall vs jaywalk dual model) | Run Colab notebook: **Depth Anything V2 (Metric) + YOLOv8** on 15–20s South Teseen clip → export heightmap/obstruction video |
| Run perpendicular `160m` corridor sweep along South Teseen + compound perimeters | Write unit tests in `tests/` using synthetic/mock data from `DATA_CONTRACTS.md` | Draft EGP unit-cost sheet & start clean minimal `web/` UI shell against mock JSON |

### Sync Gate 1 (End of Hour 3 — Critical Handoff!)
- **Teammate 1** delivers verified `data/processed/buildings_3d.gpkg`, `ground_graph.graphml`, `existing_overpasses.gpkg`, and **`audited_candidates.json`** (every site checked on Google Satellite + YouTube video, plus any manually digitized 2025/2026 buildings).
- **Teammate 2** plugs in Teammate 1's real files immediately (already calibrated on TOD literature parameters + `±25%` robustness).

---

## Phase 2 — Audited Optimization, Visuals & Integration (Hours 3–6)

| Teammate 1 (GIS & Audit) | Teammate 2 (Engine & Math) | Teammate 3 (Colab, Visuals & Biz) |
|---|---|---|
| Build clean **QGIS 3D** project (`buildings_3d` extruded by `height`, LTS roads, existing overpasses, winning bundle) | Run `03_run_optimization.py` strictly on audited `YES` candidates + real GBA buildings + TOD parameters | Generate 2–3 **Before/After Civil Redesign Concepts** anchored on real Narges/South Teseen screenshots |
| Record 3–4 crisp **QGIS 3D camera flythrough clips** & Satellite comparison captures | Export **Full Corridor Optimality Table**, `web/data/wasl_results.json`, & clean `docs/figures/` charts | *(Optional)* Run static **3D Gaussian Splat** on Colab T4 for 1 clean street corner if time permits |
| Double-check winning bundle pins on Satellite one final time (zero pillar/wall clashes!) | Run full `pytest tests/` + **`±25%` Cost & Demand Robustness** check | Wire `web/` UI to real `wasl_results.json` & finalize EGP ROI / Payback / CO₂ / B2B slides |

### Sync Gate 2 (End of Hour 6 — Feature Freeze!)
- **Freeze all code and numbers.** No new features after Gate 2.
- All 3 teammates verify the exact same headline numbers (unlocked riders, synergy bonus, vs. naive %, optimality rank #1 vs. #2–#N, EGP payback, CO₂ saved, and `±25%` robustness %).

---

## Phase 3 — 10-Minute Video Recording & Polish (Tonight → Tomorrow Morning, 3–4 Hours)
- **Tonight (1.5–2 hrs):**
  - Finalize tight speaking script following [`docs/SURVEY_AND_VIDEO.md`](docs/SURVEY_AND_VIDEO.md) (no long intro — hook in first 15 seconds).
  - Record live screen demos (QGIS 3D + clean web showcase + Colab metric heightmap video) and live camera segments for all 3 teammates.
- **Tomorrow Morning (1.5–2 hrs):**
  - Edit cleanly to **`9:00–9:55`** (strictly under 10:00).
  - Verify audio clarity, readable map labels, credited YouTube clips, *"Proposed Civil Concept"* labels on redesign visuals, and zero broken charts.
  - Export MP4, watch once end-to-end as a team, and submit!
