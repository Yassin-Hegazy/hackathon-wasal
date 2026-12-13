> **GIW26 archive.** These figures predate the revised feeder model. See the [WFEO review](WFEO.md) for current scenario results.

# WASL on real Narges data (2026-12-05)

This page records the earlier Narges run. The six-minute recording uses the updated `--showcase` exports and the figures in [figures/HEADLINE.md](figures/HEADLINE.md).

The engine now runs on Narges itself, not the synthetic test city. Everything below is reproducible with:

```
python scripts/01_clip_gba_and_osm.py          # GBA buildings + OSM streets  -> data/processed (Contract A)
python scripts/02_corridor_sweep.py sweep      # candidate sites from the real network, priced bottom-up
python scripts/02_corridor_sweep.py crops      # one Esri satellite crop per site (data/raw/sat/cand_*.jpg)
#   audit: data/processed/audit_notes.json  {id: {pass, evidence}}, written by hand from the crops
python scripts/02_corridor_sweep.py merge      # -> audited_candidates.json
python scripts/02_corridor_sweep.py jaywalks   # baseline jaywalk links at every swept crossing site
python scripts/03_run_optimization.py          # real tiers EGP 1-10 M, headline 5 M -> web/data/wasl_results.json
python scripts/05_business_case.py             # -> web/data/business_case.json, docs/BUSINESS_CASE.md
```

## Inputs

| Layer | Source | What we have |
|---|---|---|
| Buildings | GlobalBuildingAtlas (hackathon tiles, `data/raw/gba`) | 4,993 buildings within 1,550 m, median height 7.4 m; 569 non-residential (OSM tags/areas) |
| People | ASSUMED from GBA volume | floors x area x 0.8 / 40 m2 per resident, 33% commute: **17,488 commuters** |
| Streets | OpenStreetMap extract, 2026-12-04 | 2,531 nodes, 3,603 street segments, LTS from the highway type |
| Station | OSM | 4 entrances: the ground ends of the stairs, **on both sides of South 90th**; the concourse is the one existing overpass (FB-01, 103 m, stairs) |
| Compounds | OSM private roads | 8 gated compounds (1,352 buildings) with 26 gates |
| Candidates | `02_corridor_sweep.py` + Esri World Imagery audit | 29 sites, 28 pass |

## The candidates and the audit

Generated from the real network, not placed by hand:

- **Crossings X-01–X-09:** every 150 m along South 90th, curb to curb between the frontage roads, which is 61–68 m. Each is about EGP 4.1 M bottom-up (four HAWK stages, refuges, ramps).
- **Shade SH-01–08 and sidewalks SW-01–08:** the streets most walkers use when every building's commuters walk to the nearest entrance, traced outward 260–360 m.
- **Scooter docks M-01–04:** four clusters of homes 900 m or more from the station, each with a dock and a protected connector routed *off* the arterials. An LTS 4 street costs 8× its length in the routing, which leaves 30–170 m on arterials, only where the route must cross one.

Each site was checked on an Esri World Imagery crop (`data/raw/sat/cand_<id>_osm.jpg`, OSM drawn on top):

- **Rejected, SW-06:** about half of the spine runs past empty desert plots with no sidewalk at all. That needs a new-build sidewalk, which the bollard-and-ramp bill doesn't price.
- **Rejected before the audit, the first G-01:** it sat on the eastern arterial beside a construction yard. After the compound fix below, no gate candidate is left: no compound gains more than 150 m from a new gate.
- **Checked and kept, X-01:** the two dark structures beside it are roadside billboards, not a footbridge.
- **Fixed during the audit:**
  - The first dock connectors ran 600 m along South 90th (M-01) and 1 km along a secondary arterial (M-03). They are now rerouted onto local streets.
  - Public ways were not split where compound roads join them, so 9 of 12 compounds had no gate in the graph. This is fixed in 01.

## Baseline jaywalking

OSM maps one unsignalised crossing of South 90th. People cross it all along. `02 jaywalks` adds a jaywalk link (LTS 4) at each of the 9 swept crossing sites, between the same curb points the crossing fix uses, so a fix replaces a jaywalk that is there today. The links are rebuilt from `ground_graph_osm.graphml` each time. ASSUMED: one jaywalk line every ~150 m.

## Results (web/data/wasl_results.json)

| Budget | WASL picks | New daily riders | One-at-a-time gets | WASL edge |
|---:|---|---:|---:|---:|
| 1 M | M-02 | 209 | 174 (M-11) | **+20 %** |
| 2 M | M-02, M-05 | 405 | 327 (M-01, M-11) | **+24 %** |
| 3 M | M-02, M-04, M-05 | 585 | 536 | +9 % |
| **5 M (headline)** | M-01, M-02, M-04, M-05, M-11 | **861** | 861 | tie |
| 7.5 M (knee) | + M-03, M-06, M-10 | 1,046 | 1,046 | tie |
| 10 M | + SW-04, M-09 | 1,074 | 1,074 | tie |

*Rerun 2026-12-05 evening, two changes:*
1. *The engine scores each scooter connector along its saved street path (`connector_wgs84`), not the straight line
   between its ends (a ChatGPT audit found this; regression test `test_dock_connector_is_scored_along_its_street_path`).
   The straight line was about half as long, so the first figures (340 / 910 / 1,040) were too high.*
2. *Wider dock search (17:00). Dock sites were the 4 k-means centres of the far homes; now the sweep also runs k = 8
   and 12 and keeps every centre at least 350 m from the ones already kept: 7 more sites (M-05 to M-11). Each got a
   satellite crop and an audit note; M-07 (compound gate beside the arterial, 330 m of its connector on arterials) and
   M-08 (South 90th frontage, likely the next station's catchment) are rejected. 33 of 36 candidates pass. M-01 to
   M-04 are the shipped sites, kept as they were: the current sweep no longer reproduces them exactly (its inputs
   changed since), so the new sites are appended to the shipped list rather than re-sweeping everything.*

Baseline: 975 daily riders. 16.9% of commuters reach the station within 15 minutes at 08:00, 8.6% at 13:30, and 0.5% of wheelchair users.
At 5 M: 37.0% at 08:00, 18.0% at 13:30.

**What this says about Narges:**

1. **The road isn't the barrier here. Distance is.**
   - The station lands on both sides of South 90th, so no one needs to cross it to get in.
   - The best crossing, X-06 under the station (step-free instead of the stairs), unlocks about 15 riders. The other eight unlock none.
   - Scooter docks with protected connectors reach the homes 1–2 km out: five docks add about 861 riders (+88 % on 975) for EGP 4.22 M.
2. **Docks compete, so the joint search matters at small budgets.**
   - Neighbouring docks share some homes: the 5 M docks add up to 59 riders fewer together than alone. One-at-a-time
     ranking by riders per pound picks the cheapest good dock first and then can't fit the best pair; WASL scores
     whole bundles and wins by 20–24 % at 1–2 M.
   - From 5 M up there is room for every good dock, and the two methods tie.
   - The "crossing and dock in series" synergy from the synthetic city doesn't show up here (best pair +16 riders,
     `docs/TRANSIT_SCENARIO.md`). We say that plainly.
3. **The 5 M pick is stable.**
   - Every demand input ±25 %, 50 worlds: the same 5 docks in 100 % of them (62 % at 1 M, 58 % at 3 M; WASL ≥ one-at-a-time in all of them up to 3 M).
   - Every price ±25 %, 1,000 draws: the exact bundle holds in 99.7 % at 5 M (34.6 % at 3 M, where several docks cost about the same).

## Business case (bottom-up, each site priced from its own measured bill)

At the 5 M headline:

| Measure | Value |
|---|---|
| Capex | EGP 4.22 M |
| Operator discounted payback | 1.07 years |
| Social benefit per pound (10 y) | 15.1× |
| Cost per new daily rider | EGP 4,904 |
| CO2 avoided | 502 t / year |
| Monorail's own capital cost per design rider | EGP 408,750 |

Smaller tiers pay back a little faster (1 M: 0.96 y, 3 M: 1.09 y); 7.5 M takes 1.6 years and 10 M 2.1 years.

**Read these with the main risk in mind.** Nearly all the riders come from the scooter persona: the model's riders who would ride a shared e-scooter on LTS 1–2 streets. It assumes the operator keeps scooters at the dock, the fare is affordable, and people ride daily. None of this is measured at Narges.

The sensitivity table only moves riders by ±25%. Social benefit scales roughly with riders, so at **a quarter of the modelled riders** the 5 M bundle would still return about 4× its cost, and the 3 M bundle about 6×. A dock pilot with one operator (Rabbit or Baddel) is the cheap way to measure this before the connectors are built.

## Known limits

- **Crossing at a junction node costs nothing beyond the walk.** This is how OSM routing works. Only mapped crosswalks and our swept lines carry a jaywalk penalty, so the model may understate how hard other arterials are to cross.
- **Sidewalk quality is assumed, not surveyed.** Every residential, service and tertiary street is "fragmented_ramps", from our dashcam clips C, G and H.
- **No safety zones yet.** There is no `safety_zones.gpkg`, so the social-safety and stray-dog penalties are off. That is why the evening-female persona barely moves.
- **Unit prices are planning estimates** (marked in `src/wasl/business.py`). Read them as ±50%.

## The 3D concept (concept A in the real street)

`colab/street_depth/concept3d.py` builds the crossing as Gaussians on the fitted road of the v5 splat:

- zebra on a road-coloured base, plus a stop line;
- refuge in the median;
- two HAWK signal poles;
- a green scooter lane with posts.

The road plane comes from opaque Gaussians under the path, and the camera height (1.44 m) is measured locally.

- **Splat renders:** `--stills-only` or the default run.
- **Composite onto the real, AI-inpainted dashcam frames:** `--ar`. It renders the objects from each frame's own pose. Road paint is hidden only by something clearly in front of it; solid objects keep a depth test. Output: `web/media/concept_3d_ar.mp4`.

It is a mock-up, labelled as one, and it shows the step-free crossing the engine ranks low at Narges.

## Other transit: the crossings also serve the bus stops (2026-12-05, `scripts/08_transit_scenario.py`)

The main run sends everyone to the monorail, whose entrances are on both sides of South 90th. But OSM also maps a bus
stop pair right at the station ("Tolip Plaza/Narges Monorail Station Bus Stop", 85–98 m away), **one stop on each side**.
A bus rider whose direction stops on the far side must cross, by the stair bridge or by jaywalking. Same engine, with
the destination switched to each bus stop (`docs/TRANSIT_SCENARIO.md`):

- **X-06 (the crossing under the station): +115 people reach the north bus stop**, against +15 for the monorail alone.
  Counting bus riders at half (each direction), X-06 is worth about +73 riders a day instead of +15. X-07 is about +58.
  At EGP 4.1 M it still trails the docks (EGP 0.7–1.0 M for +100 to +343 each, buses counted at half).
- **Scooter riders can hand back at the station dock** (an opt-in `net.scooter_hubs` in `graph.py`, off in the main
  run) and walk on to the bus stop. With it, the docks also feed the buses: M-04 +184 riders to the north stop and +53 to the
  south one. Without it (`--no-hubs`), dock riders could only return a scooter at the bus stop itself.
- **1+1 > 2, but small at Narges:** the best crossing × dock pair is X-01 + M-01: +1.9 and +265 alone, +283 together
  (**synergy +16 riders**; +13 to +23 for an assumed bus ratio of 0.5–2). Every other pair adds up to its parts. The
  docks and the crossings serve different people here: dock riders come from 1–2 km out, and the crossing's riders
  live within walking distance on the far side.
- **Not modelled:** microbus/Suzuki stops (OSM has a "Suzuki" stand 1.5 km east), bus frequency, and transfer
  waits. The bus ratio (bus trips per monorail trip) is ASSUMED.

**For the pitch:** the honest 1+1=3 at Narges is the crossing under the station, which serves people changing between
the monorail and the buses on the far side. Say "a crossing here serves about five times more riders once you count the buses",
not "synergy" in general. The big synergy result (+51.7) is from the synthetic test city.

## Walk the street in 3D (`web/street3d.html`)

An interactive viewer of the v5 splat: 222k Gaussians cropped to 28 m around the drive, exported by
`colab/street_depth/web_splat.py` (reuses concept3d.py's geometry), drawn by our own WebGL2 splat renderer
(`web/street3d.js`, no library). It has Today/Proposed toggle and flip, chapters, a drive slider, free look, and a
tape measure on the fitted road plane (±10%). It looks best near the drive line; off-path detail is guessed.
