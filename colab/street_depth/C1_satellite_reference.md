# C1 reference: satellite width of the eastbound carriageway at Narges (2026-12-04)

## Google Maps satellite (used)

- **Source and resolution:** imagery © 2026 Airbus / Maxar, viewed at about 0.166 m/px. Two measurements agree on that scale: the Google measure tool gave 9.42 m for 57 px, and the 10 m scale bar is about 60 px.
- **Up to date:** it shows the station, the finished eastbound carriageway and the parked-car row beyond the separator, all as they look in the 2026 footage.
- **At the station:** about 9.4 m of road shows south of the roof. The station building (≈28 m wide) overhangs the inner lanes, and clip F shows those lanes running under it. So the satellite cannot measure the station section itself.
- **Just west of the station** (the stretch clip F crosses at t ≈ 5–11 s): the visible road runs from the guideway's south edge to the separator curb, 119 px ≈ **19.7 m (±1 m)**. The guideway overhangs the inner lane, so the carriageway is **at least 19.7 m**.

## Comparison (C1 rule: within ±15%)

| Source | Eastbound carriageway near Narges station |
|---|---|
| Google satellite, just west of the station | ≥ 19.7 m |
| Depth Pro 2, same stretch (F, t 10–11 s) | ≈ 16 m, which is **19% short: C1 FAIL** |
| Depth Pro 2, beside the station (F, t 11–21 s) | 16.6 m (p10–p90 15.4–17.8) |
| MoGe-2, beside the station | 18.0 m, which is **within ~9% of the satellite** |
| Lane count | **5 lanes**: lane markings in Google satellite (checked by Amro, 2026-12-04). OSM says 4, which is outdated |

Notes:
- MoGe-2's depth is about 20% deeper than Depth Pro 2's on the same road pixels (median ratio 0.83).
- The car-width check (1.93 m, very noisy) argues against scaling Depth Pro 2 up by a full 20%.
- The truth is most likely **between 16 and 20 m**.
- **C2 (lane width), with 5 lanes:** Depth Pro 2 gives 3.3 m per lane, MoGe-2 3.6 m, satellite ≥ 3.9 m. All three are within 3.0–4.0 m, so C2 **PASS**.

**What we show (updated after clip B, 2026-12-04):** "Carriageway ≈ 20 m · 5 lanes to cross", the number from this
satellite lower bound plus the lane count. Clip B (other camera, same stretch) reads 20.8 m (Depth Pro 2) / 23.6 m (MoGe-2),
so across both clips the depth models span 16.6–23.6 m (C8 FAIL); they bracket the satellite figure but are not shown alone.

## Esri World Imagery (rejected)

Zoom 19 (0.2585 m/px) is outdated at the station: it shows a construction site south of it. The 26 m reading west of the station included a barrier-separated slip road, so it does not measure the same thing.

## Update: lane-line calibration and a second satellite spot (2026-12-04, evening)

- Second spot, ~150 m west of the station (30.02539 N, 31.45828 E): the right-click coordinates of two points 300 px
  apart give 0.113 m per screenshot px; guideway edge (row 162) to separator curb (row 326) = 164 px ≈ **18.6 m**
  (lower bound, same overhang caveat). Screenshot kept as `sat_google_west_of_station_z65m.jpg`.
- Lane lines are too faint on this imagery to measure their spacing, so they are used only in the depth data (`calib.py`).
- Depth Pro 2, rescaled to a common painted lane spacing across clips F and B: 17.9 and 19.4 m (8.4% apart, C8c PASS).
- DA3 bird's-eye fusion of clip F (`measure4d.py`, curvilinear frame along the camera track): 16.5 m (80–120 m) and
  15.6 m (120–160 m); DA3's metric scale reads small (camera height 1.13 m vs 1.31 m for Depth Pro 2).
- Claim range = floor of the median over the depth estimates (16) to ceil of the max over satellite + calibrated (20).
- **What we show now: "Carriageway ≈ 16–20 m · 5 lanes to cross".** (Superseded the earlier 18–20 m wording.)
