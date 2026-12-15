# A 24-metre change worth checking on foot

**Keep the EGP 5M shuttle loop. Test a second location for its scooter dock.** The proposed site is about 24 metres east of the published location. Open the [GeoJSON](dock_pilot.geojson) in QGIS in WGS84. Filter by `purpose` to compare the two designs. They are alternatives, so only one dock would be built.

| Measure | Published | Alternative |
|---|---:|---:|
| Latitude, longitude | 30.0291530, 31.4687122 | 30.0291277, 31.4689581 |
| Construction and first year, EGP | 4,968,768 | 4,980,135 |
| Protected lane on busy roads | 1,111 m | 1,135 m |
| Scooters / pads | 24 / 2 | 24 / 2 |
| Daily rail riders above baseline | 457.88 | 460.86 |
| Cars displaced per day | 138.18 | 139.17 |
| 15-minute access, morning | 30.82% | 30.93% |
| 15-minute access, midday | 18.40% | 18.44% |
| Women after dark | 29.29% | 29.29% |
| Wheelchair users at midday | 3.12% | 3.12% |

These are demand-model estimates. Cars displaced depend on the assumed fraction of choice riders switching from driving. The five vans, their route, all six pickups and the modelled demand on them stay the same. The [queue experiment](SHUTTLE_REPLAY.md) measures a separate operating decision. Its benefits cannot be added to daily rail riders.

## Why this site

The finer search considers 970 quiet-street nodes for a dock. The initial screen retains 460 affordable pickup layouts on the existing path. It allows up to two replacements and checks spacing of at least 140 m along the route. It interpolates distances between known stops for new sites within four metres of the route. The original layout and eight leading layouts enter a second screen. Each tries three penalties for the cost of protecting busy streets, retaining the current dock and up to three affordable sites per penalty. Of 24 distinct combinations, 16 went through the full routing and capacity model. This is a shortlist search. The baseline reproduced the app result before comparison.

The highest ridership in that shortlist, +463.22, would reduce wheelchair reach from 3.12% to 3.01%. We required unchanged shuttle stops, no decline in any of the four access measures and at least as many cars displaced. The +460.86 alternative passed. The [saved results](infill.json) include both options.

With scooter willingness at 18%, 35% and 60%, the alternative adds respectively 1.53, 2.98 and 5.10 riders per day over the published plan. It improved in 50 of 50 paired behavioural draws (seed 81287). The 5th, 50th and 95th percentiles of the difference were +1.56, +2.65 and +4.84. These draws share the street graph and fixed fleet. They do not test pricing, scooter stockouts, rebalancing failure or map errors. The gain can depend on which network node a person can actually reach.

## The field decision

Walk both approaches at the morning peak and after dark. Confirm permission, crossing continuity, room for the protected alignment and two pads, lighting, clear wheelchair passage, accessible kerbs and space for rebalancing. Count arrivals and failed hires. The estimate leaves EGP 19,865. One additional scooter at EGP 22,000 per year exceeds that balance. Retain the existing site if the alternative fails. The public dashboard retains the established forecast until this check.

Run `python scripts/27_infill.py --data data` with the project inputs, then `python scripts/28_field_map.py`. The latter only needs the saved results.
