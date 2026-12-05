# WASL | وصل · final video, 6:00, voice-over only

Due **today, 7 PM**. No faces: one narrator (or two voices, marked **V1** / **V2**) over real footage, the app and the 3D
scene. About 750 spoken words at a calm 135 words a minute, leaving room for the footage to breathe.

**Recording order (so you don't wait on anything):**
1. Screen recordings and footage cuts (list at the bottom): start now.
2. Voice-over: the numbers below are CONFIRMED (engine rerun with street-following routes and the wider dock search, 2026-12-05 17:00).
3. Edit to the voice-over, add captions and the credits card.

**Rules for every frame**
- Footage is not ours: put its credit line in a corner caption whenever it's on screen (table at the bottom). Never
  say "our dashcam" or "we drove it".
- AI images carry *"Proposed Civil Concept · AI-generated"*; the 3D street carries *"3D mock-up · rebuilt from a
  public dashcam video"*.
- Rider numbers are **modelled**, not counted: say "our model estimates", never "today 975 people ride".
- Guidelines ask for "team members explaining in real time". With no faces, the voices must be **the team's own
  voices**, not text-to-speech; say the team name and track in the first card.

## Numbers ⟦status: CONFIRMED 2026-12-05 17:00, wider dock search⟧

| Key | Value | Where it's from |
|---|---|---|
| Buildings in the catchment | 4,993 (within 1.55 km) | GlobalBuildingAtlas |
| Commuters | 17,488 (modelled from building volume) | `docs/REAL_DATA_RUN.md` |
| Within a 15-min walk at 08:00 | 16.9 % | engine baseline |
| Riders a day today (model) | 975 | engine baseline |
| Carriageway | 16–20 m, 5 lanes, 80 km/h | depth from video + satellite |
| Mapped crossings of South 90th near the station | 1, unsignalised | OpenStreetMap |
| Candidate fixes / passed satellite check | 36 / 33 (11 dock sites, 2 rejected) | `02_corridor_sweep.py` + audit |
| EGP 1 M tier | dock M-02, EGP 0.92 M, **+209** riders/day; one-at-a-time gets **+174** (WASL **+20 %**) | `web/data/wasl_results.json` |
| EGP 2 M tier | docks M-02 + M-05, **+405**; one-at-a-time gets **+327** (WASL **+24 %**) | same |
| EGP 3 M tier | 3 docks, **+585**; one-at-a-time **+536** (WASL +9 %) | same |
| EGP 5 M tier (headline) | 5 docks (M-01, M-02, M-04, M-05, M-11), EGP 4.22 M, **+861** riders/day (+88 % on 975) | same |
| Within a 15-min trip at 08:00, 5 M tier | 16.9 % → **37 %** of commuters (13:30: 8.6 → 18 %) | app block "Who can reach the station in 15 minutes" |
| Robustness, 5 M tier | same 5 docks in **100 %** of 50 demand worlds (±25 %) and **99.7 %** of 1,000 cost worlds (±25 %) | same |
| Past 5 M | 7.5 M adds 185 riders for 3.1 M more; payback goes from 1.1 to 1.6 years | same |
| Crossing X-06 under the station | +15 (monorail only) → **+73** with the far-side bus stop | `docs/TRANSIT_SCENARIO.md` |
| Best crossing + dock pair, extra from combining | **+16** riders | same |
| Operator payback, 5 M tier | **~1 year** (1.07, discounted); society gets ~15 pounds back per pound (15.1) | `docs/BUSINESS_CASE.md` |
| CO2 avoided, 5 M tier | **~500 t/year** (502) | same |
| Cost per added daily rider, 5 M tier | **~EGP 4,900** (4,904) vs ~EGP 409,000 per design rider for the monorail itself | same |

---

## 0:00–0:25 · Cold open: people in the road (V1)

**Screen:**
- `data/raw/footage/cuts/A2_median_pedestrian_0950-1002.mp4` ~0:04–0:08: a pedestrian stranded at the median.
- Hard cut to `cuts/F_arterial_eastbound_2026-09_0840-0910.mp4` 0:02–0:05: someone standing in the road at the median.
- Hard cut to `cuts/H_aziz_masry_pedestrians_in_road_0005-0030.mp4` ~0:03–0:12: people walking in the carriageway between parked cars.

**On screen, small:** each clip's credit line.

> V1: "This is South 90th Street, New Cairo, beside the new Narges monorail station. Five lanes, eighty kilometres an
> hour, and people crossing it on foot. One street in, the sidewalks are parked over, so people walk in the road."
> *(42 words)*

## 0:25–1:05 · The problem in numbers (V1)

**Screen:**
- App (`index.html`), Map view zoomed on the station. The street colour is set to *Shade at 13:30*.
- Then click **3D** → *Catchment* chip: the camera flies over the 4,993 buildings.
- Text cards pop in, one at a time, while the narrator says them: **17,488 commuters · 16.9 % within a 15-min walk · 975 riders a day (model)**.

> V1: "Cairo is spending around four and a half billion dollars on its monorail. But a station only works for people
> who can reach it. Around Narges, our model counts about seventeen and a half thousand commuters. Only seventeen
> percent of them live within a fifteen-minute walk at eight in the morning. Our model estimates fewer than a
> thousand ride each day. And the station's two bus stops sit on opposite sides of the road: half of all bus riders
> have to cross it." *(80 words)*

## 1:05–2:05 · WASL: from real data to candidate fixes (V2)

**Screen, in order:**
1. **Buildings (~10 s):** the QGIS 3D buildings, if T1 recorded them. Otherwise the 3D view, *What WASL buys* chip.
2. **Map lenses (~15 s):** in the app, switch *Street colour* through Shade 08:00 → 13:30 → 19:30, then *Scooter stress (LTS)*.
3. **Satellite check (~15 s):** flick through `data/raw/sat/cand_*_osm.jpg`, about 1 s each. Show the rejected one with its reason.
4. **Candidates (~10 s):** the map's Satellite basemap with all the candidates on it.

> V2: "WASL, Arabic for 'connect', starts from the real place. Every building and its height from the Global
> Building Atlas. The walking network from OpenStreetMap. Real building shadows at three times of day, because
> walking at noon in Cairo is not walking at eight. Each traveller type gets its own cost: a commuter, a wheelchair
> user, a woman going home after dark, a scooter rider. The engine then sweeps the real network for fixes:
> crossings, shaded routes, sidewalks, and scooter docks with protected lanes. We checked every site on satellite.
> Thirty-three of thirty-six pass, and each is priced bottom-up from its own measured length." *(100 words)*

## 2:05–3:15 · The app: what a budget buys (V2)

**Screen (one continuous screen recording of `index.html`, mouse slow):**
1. **Budget 1M:** the fix list shows M-02 and +209.
2. **Budget 2M:** pause on the WASL vs *Best one at a time* duel (+405 vs +327) and the purple connector routes on the map.
3. **Budget 5M:** +861, then scroll to the *Who can reach the station in 15 minutes* block (16.9 → 37 %).
4. Click a dock on the map to open its popup.
5. **"Count the buses too" table:** scroll to it and highlight the X-06 row.

> V2: "Pick a budget and WASL picks the bundle. Docks compete for the same homes, so ranking them one at a time
> double-counts riders and wastes budget. WASL scores every bundle together: with two million pounds it gets
> about four hundred riders a day, a quarter more than the best one-at-a-time list. At five million, five docks:
> about eight hundred and sixty more riders a day, close to double today's. Past that, each pound buys far less,
> so that's where we'd stop. The surprise: the eight-lane road isn't the main barrier. Distance is. Most homes are one to two
> kilometres out, too far to walk in the heat. But count the buses too, and a crossing under the station goes from
> fifteen extra riders to seventy-three, because bus riders on the far side cross on foot today." *(122 words)*

## 3:15–4:20 · What it looks like (V1)

**Screen:**
1. **3D, today (~15 s):** live screen recording of the app's **3D** tab, *South 90th today* chip. Drag the view slowly; keep the camera looking forward along the street.
2. **3D, proposed (~15 s):** the *Proposed crossing* chip shows the zebra, refuge, HAWK signals and green scooter lane. Then press **Measure** and click across the road.
3. **3D concept on the real drive (~9 s):** `web/media/concept_3d_ar.mp4`.
4. **Before/after concepts (~25 s):** `docs/concepts/A_pair.jpg`, `B_pair.jpg`, `C_pair.jpg`, about 8 s each with a slow push-in, each captioned *AI-generated*.

> V1: "This is South 90th rebuilt in 3D from a public dashcam video, placed among the real buildings at real
> scale. You can measure it: about nineteen metres kerb to kerb. Here is the proposal at the station: a crossing in
> two stages with a refuge in the median, signals that stay dark until someone presses, and a protected scooter lane
> to the dock. And around the neighbourhood: bollards so the sidewalk stays a sidewalk, level driveways, shade.
> These are concepts, not engineering drawings; the bill of quantities behind each one is in our repository."
> *(90 words)*

## 4:20–5:30 · Impact and money (V2)

**Screen:**
1. **Money block (~25 s):** the app's money block at the 5 M tier.
2. **Impact card (~25 s), animated in four lines:**
   - **+861 riders a day for EGP 4.2 M** · **15-min reach 17 % → 37 % of commuters**
   - **~EGP 4,900 per new rider vs ~409,000 for the monorail**
   - **payback ≈ 1 year** · same 5 docks in 100 % of demand scenarios
   - **~500 t CO2 a year**
3. **Pilot card (~20 s):** **Pilot: 1 dock (M-02), EGP 0.92 M, measure for 3 months**.

> V2: "Five docks and their lanes cost four point two million pounds, and the share of commuters who can reach the
> station in fifteen minutes goes from seventeen to thirty-seven percent. That's about forty-nine hundred pounds for each
> new daily rider. The monorail itself cost around four hundred thousand per rider it was designed for. New fares
> pay the operator back in about a year, and the cars left at home save around five hundred tonnes of CO2 a year.
> We shook every assumption by a quarter, fifty times: WASL picked the same five docks every time.
> The big unknown is how many people really switch to scooters, so we wouldn't build all five at once. Start with
> one dock, M-02, for under a million pounds, and measure the riders for three months. The scooter operator funds
> the dock and fleet, the city funds the lanes. If the pilot holds, build the other four." *(135 words)*

## 5:30–6:00 · Close + credits (V1, then text)

**Screen:** the 3D view, *Catchment* chip, slowly rotating. Then the credits card (about 8 s, no voice).

> V1: "Cairo has already built the stations. WASL finds the few street fixes that let people reach them: checked on
> the real street, priced from the ground up, and cheap enough to pilot this year." *(35 words)*

**Credits card:**
- Footage: خروجة 5roga · يوميات مصري مغترب · Gawla / جولة (YouTube)
- Data: GlobalBuildingAtlas · OpenStreetMap contributors · Esri World Imagery (Esri, Maxar, Earthstar Geographics)
- AI: Depth Anything 3 (street 3D) · Qwen-Image-Edit (concept images, labelled AI-generated)
- Team WASL | وصل · GIW26 Track 1

---

## Shot list to record now

| # | What | How |
|---|---|---|
| S1 | Footage cuts for 0:00–0:25 | From `data/raw/footage/cuts/` (A2, F, H). Scrub to the moment the person is in the road. |
| S2 | App, map lenses | `python -m http.server 8765 -d web`, Chrome full screen at 1920×1080, open `http://localhost:8765/`. Run Shade 08:00 → 13:30 → 19:30 → LTS, ~4 s each. |
| S3 | App, budget walk | 1M → 2M (duel and routes) → 5M (access block) → dock popup → bus table. Pull the latest `main` first (corrected numbers, street-following scooter routes). |
| S4 | App, 3D tab | Click **3D**. Record each chip: Catchment, What WASL buys, South 90th today, Proposed crossing (plus Measure across the road), Bus stops. Keep the camera looking forward on the street: looking back switches to the drawn street on purpose. |
| S5 | Satellite audit flick | `data/raw/sat/cand_*_osm.jpg` |
| S6 | Concepts | `docs/concepts/A_pair.jpg`, `B_pair.jpg`, `C_pair.jpg`, `web/media/concept_3d_ar.mp4` |
| S7 | Cards | Numbers cards (0:25), impact and pilot cards (4:20), credits card |
| S8 | QGIS 3D buildings (optional) | T1's project, if already done; skip otherwise |

Footage credits for corner captions (from `data/raw/footage/CREDITS.md`):
- **A2:** يوميات مصري مغترب في مصر و الخارج (YouTube)
- **F:** خروجة 5roga (YouTube)
- **H:** Gawla / جولة (YouTube)
