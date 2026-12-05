# WASL on real Narges data (2026-12-05)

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

| Budget | WASL picks | New daily riders | Same as one-at-a-time? |
|---:|---|---:|---|
| 1 M | M-02 | 209 | no: one-at-a-time gets 155 (WASL +34 %) |
| 2 M | M-02, M-04 | 390 | no: one-at-a-time gets 364 (+7 %) |
| **3 M (knee)** | M-01, M-02, M-04 | **545** | yes |
| 5 M (headline) | SW-04, M-01–M-04 | 607 | yes |
| 7.5 M | SW-02, SW-03, M-01–M-04 | 627 | yes |
| 10 M | SH-02, SW-02, SW-03, M-01–M-04 | 647 | yes |

*Rerun 2026-12-05 evening: the engine now scores each scooter connector along its saved street path
(`connector_wgs84`), not the straight line between its ends. The straight line cut across blocks and was about half as
long (M-04: 1.02 km straight vs 1.86 km on the street), so the shipped figures (340 / 910 / 1,040) were too high.
Same docks win at the knee; 3 M gives ~90 % of the 5 M gain for 54 % of the spend.*

Baseline: 975 daily riders. 16.9% of commuters reach the station within 15 minutes at 08:00, 8.6% at 13:30, and 0.5% of wheelchair users.

**What this says about Narges:**

1. **The road isn't the barrier here. Distance is.**
   - The station lands on both sides of South 90th, so no one needs to cross it to get in.
   - The best crossing, X-06 under the station (step-free instead of the stairs), unlocks about 15 riders. The other eight unlock none.
   - Scooter docks with protected connectors reach the homes 1–2 km out: three docks add about 545 riders (+56 % on 975) for EGP 2.62 M.
2. **Little synergy at Narges.**
   - Each dock serves its own cluster of homes, so from 3 M up buying the best fix one at a time ties WASL. At 1 M and 2 M WASL wins (+34 %, +7 %): the best rider-per-pound fix isn't the best use of a small budget.
   - The "WASL beats the simple rule" story from the synthetic city doesn't hold on this station. It needs a station where a crossing and a dock are in series: a dock on the far side of an arterial from every entrance. We should say that plainly.
3. **The pick is stable.**
   - Every demand input ±25 %, 50 worlds: the same bundle in 100 % of them at 3 M and 98 % at 5 M.
   - Every price ±25 %: the exact bundle holds in 93 % of draws at 3 M and 33 % at 5 M. The docks are always in it; the 5th fix swaps.

## Business case (bottom-up, each site priced from its own measured bill)

At the 3 M knee:

| Measure | Value |
|---|---|
| Capex | EGP 2.62 M |
| Operator discounted payback | 1.05 years |
| Social benefit per pound (10 y) | 15.4× |
| Cost per new daily rider | EGP 4,809 |
| CO2 avoided | 318 t / year |
| Monorail's own capital cost per design rider | EGP 408,750 |

At the 5 M headline:

| Measure | Value |
|---|---|
| Capex | EGP 4.82 M |
| Operator payback | 1.0 year |
| Social benefit per pound (10 y) | 16.2× |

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
