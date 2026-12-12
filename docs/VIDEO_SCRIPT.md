> **GIW26 archive.** These figures predate the revised feeder model. See the [WFEO review](WFEO.md) for current scenario results.

> **Superseded** by [`VIDEO_SCRIPT_6MIN.md`](VIDEO_SCRIPT_6MIN.md) (final 6-minute cut, corrected numbers, footage credited, no "our dashcam").

# WASL — 10-minute video, shot by shot

Draft 2026-12-05, built on the storyboard in `SURVEY_AND_VIDEO.md` §2 with these changes:

| Storyboard said | Changed to | Why |
|---|---|---|
| 50 s hook on a satellite/QGIS view | 20 s cold open on dashcam: two people walking in the traffic lane | A judge decides in the first 15 s; real people in a real road beat a map |
| "Ticket payback (months)" | "The monorail operator gets its money back in about 5 years; society gets ~5 pounds per pound" | The months figure comes from candidate costs 7–11× below a bottom-up price (`docs/BUSINESS_CASE.md` §1). A judge who knows what a signalised crossing costs would stop trusting everything else |
| "Exact 0.1% bundle that unlocks the 99.9%" | Closing line without the percentages | No source for either number |
| "WASL beats naive by ~20 %" / "1 + 1 = 3" | Lead with what the real map found: at Narges the road isn't the barrier, distance is; scooter docks double the riders | On real Narges data (`docs/REAL_DATA_RUN.md`) the station lands on both sides of South 90th, the fixes simply add up (synergy −0.6 riders) and WASL ties the one-at-a-time rule. The synergy story was the synthetic city's |
| "Proof no better site exists" | "Every candidate came from the real network and was checked on satellite; 28 of 29 pass" | Real run uses local search (too many bundles to list), so no exhaustiveness claim |

**Speakers.** **T1** = data & GIS (buildings, graph, audit). **T2** = engine (routing, optimizer, proofs).
**T3** = street vision, concepts, web, business. All three on camera at least once (rule), face cam in a corner
over screen capture is fine.

**Pace.** ~140 spoken words a minute; each block's word budget is given. Numbers in ⟦brackets⟧ come from the
real Narges run of 2026-12-05 (`web/data/wasl_results.json`, `business_case.json`, `docs/REAL_DATA_RUN.md`):
re-check them if the data or the engine changes.

---

### 0:00–0:20 · Cold open (T3 voice-over, no face yet)

**Screen:** `data/raw/footage/cuts/H_aziz_masry_pedestrians_in_road_0005-0030.mp4`, 0:13–0:18 (two people walking in
the lane because cars own the sidewalk). Hard cut to `F_…0840-0910.mp4` 0:17–0:20, the monorail station ahead.

> "This is the street around a brand-new monorail station in New Cairo. The sidewalk is a car park, so people walk
> in the road, and it is forty degrees at noon. Most homes around it are too far to walk at all." *(45 words)*

### 0:20–0:50 · The problem in one number (T1 on camera)

**Screen:** web page (`web/`, `python -m http.server 8765 -d web`), map at Narges station, street colour = shade at 13:30.

> "Cairo is spending about four and a half billion dollars on two monorail lines. That is roughly four hundred
> thousand pounds for every rider they're designed to carry. But a station only works for people who can reach
> it. We built WASL to answer one question: with a small street budget, which fixes get the most people to the
> station?" *(62 words)*

### 0:50–2:00 · Ground truth (T1)

**Screen, in order:** QGIS 3D of the GlobalBuildingAtlas heights around Narges → the 3D street splat
(`web/media/street_raised_ai_enhanced.mp4`, label on screen: *"3D from one dashcam pass · AI-enhanced frames"*) →
bird's-eye with measured carriageway width (`colab/out4d/F_v2/…/birdseye_rgb.png`).

> "Everything starts from the real place. Building heights come from the Global Building Atlas, checked against
> satellite. For the street itself we drove it with a phone. From that one video we rebuilt the street in 3D:
> the viaduct, the station, the curbs. We removed the moving traffic with AI video inpainting, so what's left is
> the street and the cars parked on it. That gives us widths, lanes and where a crossing can physically go: about
> sixteen to twenty metres of carriageway each way, which matches the satellite." *(88 words)*

*Honesty line, on screen as a caption:* "Depth from one camera: ±10–20 % on absolute scale; checked against satellite."

### 2:00–3:30 · Every fix from the real map, checked on satellite (T2)

**Screen:** web map, satellite basemap, all candidates; then the satellite crops `data/raw/sat/cand_*_osm.jpg`
flicking past, the rejected one greyed with its reason.

> "We didn't place fixes by hand. The engine sweeps the real street network: a crossing every hundred and fifty
> metres along South 90th, the streets most people walk to the station for shade and sidewalks, and scooter docks
> for the homes more than a kilometre out, each with a protected lane kept off the highways. Then we checked every
> site on satellite: ⟦28 of 29⟧ pass. One sidewalk runs past empty desert plots with no sidewalk at all, so it's out.
> Each one is priced bottom-up from its own measured length." *(90 words)*

### 3:30–5:45 · Heat, night, personas, and what Narges actually needs (T2, then T1)

**Screen:** web map street colour 08:00 → 13:30 → 19:30 (shade), then LTS; then the budget buttons 1M → 3M → 5M,
the WASL / one-at-a-time duel, and the connector routes lighting up.

> T2: "Walking at eight in the morning is not walking at half past one. We cast real building shadows at three
> times of day, so a street in full sun costs more to walk. Each person type, a commuter, a wheelchair user, a
> woman going home after dark, a scooter rider, gets their own cost for heat, sidewalks, crossings and traffic stress."
>
> T1: "Here's what surprised us. We expected the eight-lane road to be the problem. It isn't: Narges station has
> stairs on both sides, so nobody has to cross it. The problem is distance. Today about ⟦975⟧ people a day ride from
> this neighbourhood; only ⟦17 %⟧ of commuters live within a fifteen-minute walk. Three scooter docks with protected
> lanes, ⟦2.6 million⟧ pounds, add ⟦910⟧ riders a day. That's where the curve bends: past it, each extra pound buys
> far less." *(150 words)*

> T1 (20 s, on screen: the "Count the buses too" table): "But the monorail isn't the only transit here. The station's bus
> stops sit one per direction, on opposite sides of the road, so half the bus riders have to cross, and they jaywalk
> rather than climb the bridge. Count them and the crossing under the station goes from ⟦15⟧ riders to ⟦73⟧. And a
> crossing next to a dock is worth more than the two apart: one plus one is more than two, by ⟦21⟧ riders, for the
> crossing and dock in series." *(70 words)*

*Say it straight if asked: at Narges most fixes add up rather than multiply (synergy +21 riders for the best pair,
`docs/TRANSIT_SCENARIO.md`; −0.6 for the monorail-only headline bundle), so a one-at-a-time ranking does nearly as well.
The bus ratio is assumed. WASL's job is to tell you which case you're in; the big 1+1=3 (+51.7) is the test city.*

**Robustness, 15 s, on screen:** "Every demand input ±25 %, 50 reruns: same bundle ⟦100 %⟧ of the time. Every price
±25 %, 1,000 draws: the docks are always in it; the exact bundle ⟦33 %⟧."

### 5:45–7:30 · What it looks like (T3 on camera)

**Screen:** `docs/concepts/A_pair.jpg`, `B_pair.jpg`, `C_pair.jpg`, 15–20 s each, slow push-in. Every "after"
carries *"Proposed Civil Concept · AI-generated"*. Then the specs from `src/wasl/business.py` RECIPES as text overlay.

**Then, the strongest shot:** `web/media/concept_3d_ar.mp4` (9 s): our real dashcam drive, today | proposed, with the
crossing, refuge, signals and scooter lane added as 3D objects seen from the car's own camera path. Captioned
*"Proposed Civil Concept · 3D mock-up"*; moving traffic removed by AI inpainting. Optional bird's-eye cut:
`colab/out4d/c3d/concept_crane.mp4` (splat render, smeary off the road: keep it to 2–3 s).

**Then, live (screen-record, 20 s):** `web/street3d.html`. Drag around the reconstructed street, press *Flip*, and use
*Measure* across the carriageway. Line: "It's not a picture: it's the street, rebuilt in 3D from our own dashcam, at
real scale. You can walk it and measure it."

> "This is the same street, today and proposed. A two-stage signalised crossing with a refuge in the median,
> ramps and tactile paving, and a protected scooter lane to the dock. On the residential side: bollards so the
> sidewalk stays a sidewalk, driveways levelled so you never step down into the road, and shade. And at half past
> seven: a lit canopy and the scooter dock under the station. These images are concepts generated from our own
> dashcam frames, not engineering drawings; the bill of quantities behind each one is in our repository."
> *(95 words)*

### 7:30–9:30 · Money (T3)

**Screen:** web page "Money" block at 3M and 5M, then the sensitivity table.

> "We priced every fix bottom-up from its own measured length: signals, paving, delineators, labour, design, twenty
> percent contingency. At the knee, three docks and their protected lanes cost ⟦2.6 million⟧ pounds. New fares
> pay that back to the monorail operator in under a year, and society gets about ⟦twenty-five⟧ pounds back per pound
> over ten years. Per new daily rider it costs ⟦2,900⟧ pounds; the monorail itself cost about ⟦four hundred
> thousand⟧ per rider. The big uncertainty is how many people really ride the scooters. Even at a quarter of our
> estimate, it's still about ⟦six⟧ to one. So the first step is a cheap pilot dock with one operator, to measure it.
> Who pays: the scooter operators for docks and fleet, NUCA for the lanes, frontage owners for the sidewalks."
> *(130 words)*

**Licence line, caption:** "Building Atlas is CC BY-NC: fine for this study; a commercial product moves to Overture
buildings + a commercial DSM."

### 9:30–10:00 · Close (all three on camera)

> T1: "Cairo already built the stations." T2: "WASL finds the few street fixes that let people reach them." T3:
> "Cheap enough for a district budget, checked against the real street, and it pays back." *(35 words)*

---

## Assets checklist

| Asset | Path | Status |
|---|---|---|
| Dashcam clips | `data/raw/footage/cuts/*.mp4` | have |
| 3D street fly-over (AI-enhanced) | `web/media/street_raised_ai_enhanced.mp4` (from `colab/out4d/v3/F_v2/gs3/renders/raised_difix.mp4`) | have |
| Traffic-free street fly-over (v5: moving traffic removed, parked cars kept) | `colab/out4d/v4/gs5/F_v5/gs4/renders/raised_difix.mp4` | have; parked cars smear off-path, so the web keeps the v3 clip |
| Car-removal side-by-side | `colab/out4d/v4/pp_side.mp4` (all cars) or `pp5_side.mp4` (moving only) | have |
| Before / after concepts | `docs/concepts/*_pair.jpg` (Qwen-Image-Edit-2509; A, C seed 11; B seed 23, redone without the invented viaduct) | have |
| 3D concept on real footage | `web/media/concept_3d_ar.mp4` (from `colab/out4d/c3d/concept_ar.mp4`, `street_depth/concept3d.py --ar`) | have |
| 3D concept fly-throughs (splat) | `colab/out4d/c3d/concept_{drive,raised,high,crane}.mp4` | have |
| Web demo screen capture | `web/` | have (real Narges data, 2026-12-05) |
| QGIS 3D buildings | T1 | to record |
| Business numbers | `docs/BUSINESS_CASE.md`, `docs/REAL_DATA_RUN.md` | have (real run) |
| Satellite audit crops | `data/raw/sat/cand_*_osm.jpg`, `area_1600m_osm.jpg` (Imagery © Esri, Maxar, Earthstar Geographics) | have |
| Face cam, 3 people | all | to record |

**Before recording:** if the data changed, rerun the chain in `docs/REAL_DATA_RUN.md` and re-check every ⟦number⟧;
read the script aloud once with a stopwatch (target 9:40).
