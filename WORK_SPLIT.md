# WASL | وصل — 3-Teammate Clean Work Split

Each teammate owns an **independent, testable module** connected by explicit file contracts in [`docs/DATA_CONTRACTS.md`](docs/DATA_CONTRACTS.md). Nobody writes monolithic code or merges unverified outputs.

---

## Teammate 1 — Geospatial Data, QGIS 3D & Ground-Truth Audit Lead
**Primary Focus:** Make sure the map, buildings, road graph, and candidate interventions reflect **100% real Narges / South Teseen ground truth** — zero OSM artifacts.

### Owns
- `data/README.md` & local `data/raw/`, `data/processed/`
- `scripts/01_clip_gba_and_osm.py` (data ingestion & cleaning)
- `scripts/02_corridor_sweep.py` (exhaustive perpendicular crossing & barrier candidate generator)
- QGIS 3D project & high-res QGIS 3D maps/flythroughs

### Concrete Deliverables
1. **Complete 3D Building Layer (`EPSG:32636`):**
   - Clip the hackathon's **GlobalBuildingAtlas (`1.shp`, `2.shp`)** to the `1.55 km` radius around **Narges Monorail Station (`30.025453, 31.459884`)**.
   - Cross-check against current Google Satellite in QGIS and manually digitize any newly built 2025/2026 buildings into `data/processed/manual_buildings.geojson`, then merge cleanly.
2. **Ground-Level-Only Street Graph + Existing Infrastructure Separation:**
   - Parse OSM strictly separating:
     - **Ground roads & walkways** (tagged with `LTS 1–4` and Cairo sidewalk quality)
     - **Elevated Monorail viaduct** (excluded from ground routing)
     - **Existing Monorail pedestrian overpasses / footbridges** (exported separately so WASL never proposes a duplicate crossing!)
     - **Construction ways** (excluded)
3. **Exhaustive Candidate Audit (`Satellite + YouTube Driving Videos`):**
   - Generate perpendicular (`90°`) candidate crossing spots every `~150–160m` along South Teseen & major compound boundaries (excluding `<110m` from existing overpasses and building clashes).
   - Inspect **every** candidate on **Google Satellite + 2025/2026 YouTube South Teseen driving videos**.
   - Reject spots blocked by Monorail pillars, compound walls, or parked-car dead ends; record pass/fail notes in `data/processed/audited_candidates.json` (covering Crossings/Gates, Shade Corridors, Sidewalk/Bollard Spines, and Safe-LTS E-Scooter Hubs).
4. **QGIS 3D Visuals:** Render crisp 3D before/after views of Narges using the clipped GlobalBuildingAtlas heights.

### Mandatory QA / Pass Tests (Before Handing Off)
- [ ] All real Narges villas/apartments/compounds are present (GlobalBuildingAtlas + manual additions, not patchy OSM).
- [ ] Zero candidate crossings are diagonal, hit a Monorail pillar, land on a compound wall, or sit within `110m` of an existing pedestrian bridge.
- [ ] Every `YES`-audited intervention has a verified GPS coordinate, satellite check note, and YouTube/Street View timestamp or check.

---

## Teammate 2 — 4D Shadows, Behavioral Model & Complementarity Optimizer Lead
**Primary Focus:** Build rigorous, unit-tested Python math proving **4D accessibility**, **Safe-LTS micro-mobility**, **Intervention Complementarity (`1+1=3`)**, and **Corridor Optimality** (proving no better feasible site exists).

### Owns
- `src/wasl/` (`shadows.py`, `graph.py`, `demand.py`, `optimizer.py`, `metrics.py`)
- `scripts/03_run_optimization.py` & `scripts/04_export_charts.py`
- `tests/` (automated pytest sanity checks)

### Concrete Deliverables
1. **4D 3D-Shadow Engine (`shadows.py`):**
   - Project real 3D shadows from GlobalBuildingAtlas measured `height` for Cairo summer sun at **`8:00 AM`**, **`1:30 PM`**, and **`7:30 PM`** (night safety mode) using `pvlib` + `shapely`.
   - Compute exact `% shaded` per street segment at each hour.
2. **Cairo-Realistic Persona & Dual-Objective Demand Model (`demand.py`):**
   - Model **Hard Walls** (true detours) vs. **High-Speed Jaywalk Arterials** (captive pedestrian crash-risk exposure vs. choice-rider/elderly/e-scooter exclusion).
   - Model 3 inclusive personas: **`Standard`**, **`Wheelchair / Elderly`** (blocked by broken/garage-ramp sidewalks & stairs), and **`Evening Female`** (penalizes social-safety and stray-dog zones at `7:30 PM`).
   - Model **Safe-LTS Micro-Mobility** strictly on `LTS 1–2` quiet streets + active protected arterial connectors (`LTS 4` highways blocked without a safe crossing).
   - Calibrate the **Nonlinear Logistic Mode-Shift S-Curve** using published **Transit-Oriented Development (TOD)** walk-decay & hot-arid thermal impedance parameters, verified under **`±25%` cost & demand sensitivity**.
3. **Exhaustive Corridor Ranking + Joint Bundle Optimizer (`optimizer.py`):**
   - Score **every** `YES`-audited crossing location individually and in combination to produce the **Full Corridor Optimality Table** (proving why the winning crossing outperforms all other feasible South Teseen sites).
   - Solve budget-constrained bundle optimization across budget tiers (`150k` → `1.5M EGP`) and benchmark **WASL Joint Bundles vs. Naive Independent Ranking**.
   - Precompute the **Live `1+1=3` Synergy Trio** (all 8 on/off subsets) and run **`±25%` Cost & Demand Monte Carlo Robustness**.
4. **Clean Outputs:** Export `web/data/wasl_results.json` (matching `docs/DATA_CONTRACTS.md`) and clean figures in `docs/figures/`.

### Mandatory QA / Pass Tests (`pytest tests/`)
- [ ] **No highway-scooter leakage:** E-scooter hubs disconnected from the station across `LTS 4` South Teseen must return `0` micro-mobility riders until paired with a safe crossing/connector.
- [ ] **Wheelchair sanity:** Steep stairs/broken garage-ramp spines must block `wheelchair_elderly` until continuous sidewalk + ramp crossing fixes are active.
- [ ] **Shadow physics:** Mean street shade at `1:30 PM` must be strictly lower than at `8:00 AM`.
- [ ] **Optimality & Robustness:** WASL bundle gain ≥ Naive independent ranking at every budget tier; `±25%` sensitivity logged transparently.

---

## Teammate 3 — Street-Level Colab Vision, Redesign Visuals, Clean UI & Business/Video Lead
**Primary Focus:** Deliver real street-level visual proof (Colab metric heightmap + architectural Before/After concepts), a clean non-slop interactive demo, real Cairo survey & EGP ROI, and the **10-minute GIW26 video**.

### Owns
- `colab/` (Google Colab metric depth/heightmap notebook + optional static 3D Gaussian Splat)
- `web/` (clean, minimal engineering showcase — built from mock JSON first, then wired to Teammate 2's final `wasl_results.json`)
- `docs/` (Commuter Survey analysis, EGP Business & ROI Model, Before/After visual renders, 10-Minute Video)

### Concrete Deliverables
1. **Street-Level 4D Metric Depth / Heightmap Proof on Google Colab (`colab/`):**
   - Run **Depth Anything V2 (Metric Outdoor) + YOLOv8** on a short credited YouTube South Teseen / Narges driving or walking clip to quantify curb heights, garage-ramp elevation drops, sidewalk-parked cars, and road widths that satellite imagery cannot see.
   - *(Optional stretch if time allows)*: Static **3D Gaussian Splat (`gsplat` / `nerfstudio`)** on one slow, clean walking pan of a Narges street corner (see `docs/VISUAL_AND_COLAB_GUIDE.md`).
2. **Before/After Civil Engineering Redesign Concepts:**
   - Anchor real Narges / South Teseen frames with clean architectural concept renders (prompts in `docs/VISUAL_AND_COLAB_GUIDE.md`), clearly labeled *"Proposed Civil Concept"* (showing bollards, level garage exits, HAWK refuge crossing + ADA ramps, solar shade pergolas, and delineated safe e-scooter lanes).
3. **Clean Interactive Showcase (`web/`) & Business/Video Assembly:**
   - Keep UI crisp, minimal, and cartographically legible (clear labels, glowing `Dock → Crossing → Station` connector routes, clean light/satellite toggle, zero neon clutter).
   - Finalize the **EGP CAPEX, Payback, CO₂, and B2B Buyer Model** (Developers/Compounds/GUC-GIU, Rabbit/Baddel, NUCA + GlobalBuildingAtlas `CC BY-NC 4.0` → Overture/commercial DSM commercial roadmap).
   - Direct and edit the **10-minute video** featuring live team narration, QGIS 3D + web simulator, Colab metric heightmap clip, Before/After visuals, and verified ROI.

### Mandatory QA / Pass Tests
- [ ] Every street-level video/YouTube clip is credited and matches the exact Narges / South Teseen pilot area.
- [ ] Every AI redesign image is anchored on a real site screenshot and explicitly labeled *"Proposed Civil Concept"* (respecting GIW26's anti-AI-slop rule).
- [ ] Business model cites realistic Cairo EGP unit costs, published TOD parameters + `±25%` robustness, and dataset license transition plan.
- [ ] Final video is `≤ 10:00`, starts with the hook (no long intro), and includes all 3 teammates explaining live on camera.
