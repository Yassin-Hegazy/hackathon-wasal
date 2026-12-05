# WASL | وصل
**4D Geospatial Infrastructure & Last-Mile Synergy Optimizer for Greater Cairo**  
*GIW26 Geospatial Innovation Hackathon — Track 1: Improving Urban Mobility in Greater Cairo*

---

## 1. The Problem
Egypt has invested billions in Greater Cairo’s transit backbone — Metro Lines 1–4, New Cairo Monorail, LRT, and Ring Road BRT — yet **hundreds of thousands of nearby residents remain cut off in the last 600–2,000 meters**.

In real Cairo, this breakdown happens in two ways:
- **Hard Physical Walls:** Locked compound perimeters, fenced railway tracks, canals, and expressway medians force genuine **1–2 km detours** for stations sitting just 250m away.
- **Hostile, Discontinuous Streets:** On open arterials, captive commuters risk their lives jaywalking across 80 km/h traffic — while car/Uber owners, families, elderly/wheelchair users, and e-scooter riders refuse to cross at all. Existing sidewalks are broken up by parked cars, shop encroachments, steep garage ramps with fast-exiting vehicles, zero afternoon shade, and unlit night corridors.

Instead of building another navigation app for a broken city, **WASL optimizes the city itself** — discovering the exact **0.1% last-mile infrastructure bundle** that unlocks the other **99.9%** of Cairo’s transit investment.

---

## 2. City-Wide Vision + Deep Verified Pilot
WASL is designed as a **repeatable geospatial engine for all of Greater Cairo**, running on standardized city-wide data (**GlobalBuildingAtlas 3D covering Greater Cairo & Giza**, OpenStreetMap, WorldPop, and public transit routes) across all 150+ transit nodes in both urban typologies:
- **Car-Centric New Towns** *(5th Settlement, Sheikh Zayed, 6th of October)*: wide multi-lane highways, walled compounds, extreme afternoon sun, and unsafe e-bike gaps.
- **Dense Older Districts** *(Maadi, Nasr City, Heliopolis, Dokki, Shubra)*: blocked/uneven sidewalks, garage-ramp conflicts, and fenced rail walls.

For GIW26, we execute a **deep, ground-truth-audited pilot** around:
- **Pilot Station:** **Narges Monorail Station** (`30.025453, 31.459884`, South Teseen Street, New Cairo)
- **Study Radius:** `1.5–1.8 km` (`EPSG:32636` — WGS 84 / UTM Zone 36N)

---

## 3. Four Cairo-Real, Safety-First Intervention Types
WASL scores every street segment on **walk time, solar exposure, sidewalk continuity, and Level of Traffic Stress (`LTS 1–4`)**, then deploys budget *only* onto high-flow bottleneck links:

1. **Safe Perpendicular Crossings & Hard-Wall Links:** Signalized HAWK refuge crossings, 1:12 ADA ramps, and compound/station pedestrian gates — simultaneously **cutting lethal jaywalking exposure** for captive commuters and **unlocking trapped neighborhoods** for choice riders.
2. **Smart 3D Shade:** Using **GlobalBuildingAtlas 3D building heights + Cairo sun angles**, places **drought-tolerant urban trees** (where verge space allows) and **modular umbrellas / solar-powered shade canopies** (on tight station approaches) *only* on high-flow exposed bottlenecks. Canopies are modeled as shade only.
3. **Continuous Safe Sidewalk Retrofits:** On the top 2–3 station spine streets, deploys **anti-parking bollards**, **continuous level walkways across garage ramps** (acting as raised speed tables forcing exiting cars to slow and yield), and clear shop-frontage setbacks.
4. **Safe LTS Micro-Mobility Networks (`800m–2.5km`):** Applies **Level of Traffic Stress (`LTS 1–4`)** safety filtering so e-bikes and scooters are **never dumped onto 80 km/h highways**. Routes micro-mobility on quiet internal streets (`LTS 1–2`) and *only* unlocks docks when paired with low-cost **protected pinch-point connectors/delineators and safe crossings**.

---

## 4. Core Technical & Engineering Differentiators

1. **Corridor Sweep & Satellite Audit (Zero Blind Auto-Pins):**
   - Strictly separates ground-level streets from **elevated Monorail viaducts, existing pedestrian overpasses, and construction zones** so we never propose duplicate or impossible crossings.
   - Sweeps **every ~150–160m strictly perpendicular (`90°`)** along South Teseen & compound perimeters, checks every candidate against **Esri satellite imagery + public YouTube driving videos + Colab street-level depth** (33 of 36 pass on real Narges data). Bundles are searched exhaustively when there are few enough; the real Narges run has too many, so it uses greedy + 1-swap local search: a strong bundle, **not a proof of global optimality**.
2. **Intervention Complementarity (`1 + 1 = 3`, where it exists):**
   - Because Cairo’s barriers act **in series**, joint bundle optimization under a nonlinear **mode-shift + crash-risk** objective can beat independent ranking under the same EGP budget. On the synthetic test city it does. On real Narges data the fixes mostly add up (best crossing + dock pair: +16 riders), but neighbouring scooter docks compete for the same homes, so at EGP 1–2 M WASL's joint search beats one-at-a-time ranking by 20–24 %; from 5 M up they tie. WASL reports which case you are in.
3. **4D Time-of-Day Shadows & Inclusive Personas:**
   - Evaluates real moving 3D shadows & street safety across **`8:00 AM` → `1:30 PM` (peak heat) → `7:30 PM` (night safety from social-safety and stray-dog zones)** and three personas (**`Standard`**, **`Elderly / Wheelchair`**, **`Evening Female`**).
4. **Pareto Budget "Knee" & Grounded Cairo Business Model:**
   - Pinpoints optimal spend before diminishing returns, benchmarks **EGP per unlocked daily rider** against new station construction, and pairs every recommended fix with a **Civil Spec, CAPEX, EGP Payback, CO₂ savings, and B2B buyer** (developers/compounds/universities like GUC/GIU, micro-mobility operators like Rabbit/Baddel, and NUCA/transit authorities).

---

## 5. Team Structure & Documentation
Read these before writing any code:
- **[`WORK_SPLIT.md`](WORK_SPLIT.md)** — Clean ownership, tasks, and QA pass tests for **3 teammates**
- **[`ROADMAP.md`](ROADMAP.md)** — Hour-by-hour sprint schedule & sync gates through submission
- **[`docs/DATA_CONTRACTS.md`](docs/DATA_CONTRACTS.md)** — Exact file schemas connecting Teammate 1 → Teammate 2 → Teammate 3
- **[`docs/VISUAL_AND_COLAB_GUIDE.md`](docs/VISUAL_AND_COLAB_GUIDE.md)** — Google Colab metric heightmap / 3D splatting guide + architectural Before/After render prompts
- **[`docs/SURVEY_AND_VIDEO.md`](docs/SURVEY_AND_VIDEO.md)** — 5-question Cairo commuter survey + 10-minute GIW26 video structure
- **[`data/README.md`](data/README.md)** — Data sources, GlobalBuildingAtlas clipping, manual building entry, and licensing

---

## 6. Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

## 7. Repository Layout

```text
data/              raw & processed geospatial files (git-ignored); see data/README.md
src/wasl/          core Python package (graph, 4D shadows, demand, complementarity optimizer)
scripts/           reproducible CLI entry points for each pipeline stage
web/               clean interactive showcase (built from Teammate 2's JSON contract)
colab/             Google Colab notebooks (metric depth/heightmap + optional 3D Gaussian Splat)
docs/              contracts, survey, visual prompts, video storyboard, exported figures
tests/             unit & sanity checks for graph cleanliness, optimality, and robustness
```
