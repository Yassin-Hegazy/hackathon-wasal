# WASL | وصل — TOD Parameter Calibration & 10-Minute Video Guide

## 1. Literature-Backed TOD & Cairo Behavioral Parameters (Zero Survey Dependency)

Instead of ad-hoc guesses, WASL anchors its behavioral mode-shift and impedance parameters to **published Transit-Oriented Development (TOD)** and hot-arid walkability standards, then verifies recommendation stability under **`±25%` cost & demand perturbation**:

| Parameter | Baseline Value | Literature / Engineering Justification | Sensitivity Tested |
|---|---|---|---|
| **Transit Walk-Decay Inflection (`T₀`)** | `11.5–12.0` gen. min (~800–900m) | Standard TOD rapid-transit catchment threshold (Calthorpe / ITDP TOD Standard; Greater Cairo Metro TOD literature) | `±25%` |
| **Walking Speed** | `4.5 km/h` (Standard), `3.1 km/h` (Elderly/Wheelchair) | HCM (Highway Capacity Manual) pedestrian design speeds | `±25%` |
| **1:30 PM Hot-Arid Sun Penalty** | `+60%` to `+65%` unshaded impedance | Hot-arid urban thermal comfort & shade-walkability literature (~38–42°C Cairo summer) | `±25%` |
| **Safe Micro-Mobility Speed (`LTS 1–2`)** | `14 km/h` (blocked on `LTS 4` highways) | Mekuria/Mineta Level of Traffic Stress (`LTS 1–4`) framework | `±25%` |
| **Night Lighting Safety Penalty (`7:30 PM`)** | `+115%` unlit arterial shoulder (Evening Female) | Gendered transit-access & CPTED lighting literature | `±25%` |
| **Choice-Rider Car Shift Share** | `55%` of newly unlocked choice riders | Conservative car/ride-hailing mode-shift estimate for New Cairo / 5th Settlement | `±25%` |

---

## 2. 10-Minute GIW26 Video Structure (Aligned to 30 / 25 / 25 / 20 Rubric)
> **GIW26 Guidelines:** Skip long introductions. Feature all 3 teammates explaining live on camera alongside QGIS 3D maps, real Satellite/YouTube clips, Colab metric heightmap video, live optimization results, and clear EGP/CO₂ ROI.

| Time | Segment | What Appears on Screen | Rubric Target |
|---|---|---|---|
| **0:00 – 0:50** | **The Hook** | Real South Teseen / Narges Satellite + QGIS 3D view showing stranded villas 250m from Narges Monorail Station; explain Hard Walls vs. Lethal Jaywalking | Impact & Clarity |
| **0:50 – 2:00** | **Greater Cairo Scale + Ground-Truth Audit** | City-wide 150+ transit node framework → zoom into Narges (`GlobalBuildingAtlas` 3D heights + manual additions, separated Monorail viaduct & existing pedestrian bridges, Satellite + YouTube audit + Colab metric heightmap video showing garage ramps & parked cars) | Technical Precision (30%) |
| **2:00 – 3:30** | **Proof of Optimality (Why No Better Site Exists)** | Show the **Exhaustive 160m Perpendicular Corridor Sweep** along South Teseen, rejected pillar/bridge clashes, and the ranked comparison proving Site #1 beats all other feasible spots | Technical Precision (30%) |
| **3:30 – 5:45** | **4D Shadows, Personas & Live `1+1=3` Synergy** | Sweep `8:00 AM → 1:30 PM → 7:30 PM` 3D shadows; toggle `Standard` / `Wheelchair` / `Evening Female`; demonstrate **Safe-LTS e-scooter safety** + **Live Complementarity (`1+1=3`)** + **Pareto Frontier (WASL vs. Naive Ranking + ±25% robustness)** | Technical (30%) + Design (25%) |
| **5:45 – 7:30** | **Urban Design & Civil Engineering Concepts** | Before (real street frames) vs. After (*Proposed Civil Concepts*): perpendicular HAWK refuge crossing + ADA ramps, bollards + continuous level garage exits, trees + solar shade/LED pergolas, protected e-scooter connectors | Design (25%) + Interdisciplinary (20%) |
| **7:30 – 9:30** | **TOD Robustness, EGP Business Model & ROI** | TOD parameter calibration + `±25%` stability proof; EGP CAPEX, ticket payback (months), cars removed/day, CO₂ avoided/yr, capital efficiency vs. new station; B2B buyers (Developers/Compounds/GUC-GIU, Rabbit/Baddel, NUCA); GlobalBuildingAtlas `CC BY-NC 4.0` → Overture/commercial DSM path | Business Feasibility (25%) |
| **9:30 – 10:00** | **Closing Punchline** | All 3 teammates: *"Don't only spend billions building more transit — use WASL to find the exact 0.1% safe, shaded, connected bundle that unlocks the 99.9% Greater Cairo already built."* | Interdisciplinary (20%) |
