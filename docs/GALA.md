# WASL at the gala: the numbers and what they mean

Written by `scripts/24_gala_notes.py` from the published results. Do not edit by hand.
Everything is **modelled**. Nobody has published ridership for Narges station.

## The plan

For **EGP 5M**, Narges gets one shuttle loop and 1 scooter dock: **+458 riders a day** on top of 1,179.

* Loop: 5 accessible vans, 6 stops, 4.1 km, one van every 4 minutes all day. On its own it brings +396.
* Dock: 24 scooters and 1.1 km of protected lane, for homes the loop cannot reach.
* Cost: EGP 1.2M to build and EGP 3.9M a year to run. The EGP 5M covers building and the first year.
* New train fares: EGP 2.4M a year, 62% of the running cost. **It does not pay for itself.** It needs a yearly feeder budget.
* Over ten years, society gets about EGP 1.5 back per pound, counting car costs and CO₂.

| Reach the station in 15 minutes | Today | With the plan |
|---|---:|---:|
| Commuters, 08:00 | 19.5% | 30.8% |
| Commuters, 13:30 heat | 11.8% | 18.4% |
| Women after dark, 19:30 | 19.5% | 29.3% |
| Wheelchair users, 13:30 | 1.4% | 3.1% |

## Every budget

"One by one" buys the best single projects from our first site list. "Best of the first list" is the best mix that list allows.
All three follow the same rules and pay every cost. The last column holds 9 of 10 test worlds.

| Budget | Designed network | One by one | Best of the first list | Buys | Fares cover | Range |
|---|---:|---:|---:|---|---:|---:|
| 1M | **+69** | +7 | +7 | no vans, 1 dock | 63% | 24 to 123 |
| 2M | **+216** | +75 | +75 | 3 vans, no docks | 75% | 77 to 296 |
| 3M | **+332** | +129 | +135 | 4 vans, no docks | 65% | 139 to 447 |
| 5M | **+458** | +196 | +205 | 5 vans, 1 dock | 62% | 227 to 604 |
| 7.5M | **+624** | +296 | +308 | 9 vans, 1 dock | 55% | 276 to 884 |
| 10M | **+755** | +355 | +354 | 11 vans, 3 docks | 49% | 336 to 1,085 |

## Why the number changed

| | Riders a day |
|---|---:|
| The plan we submitted on 6 December | +819 |
| The same plan once vans have seats and a timetable | +161 |
| And once vans keep to legal, public streets | +64 |
| Redesigned under those rules | **+458** |

The first correction is Yassin's audit (`docs/WFEO.md`). It worked from a rebuilt map; these numbers use the original data.
The other corrections are listed in `docs/DESIGN_RULES.md`.

## How sure are we

* In 50 worlds where every behaviour number is up to 25% wrong, the plan adds 227 to 604 riders in 9 of 10. It beats the
  best of the first list in 100% of them.
* If only 18% of people would use a scooter: +428. If 60% would: +502. The loop does not depend on it.
* The vans are nearly full in the morning: 246 people want 256 seats in the two peak hours.
* The whole loop and every stop were checked on satellite images. Nobody has checked them on site.

## The pilot

3 vans at peak hours, 4 stops, the same 4.1 km loop, 3 months, about EGP 765k. Forecast +216 riders a day.
**Go** at 108 new riders a day (half the forecast). Below that, correct the model with the counts first.

## The whole line

The same EGP 5M, designed the same way at 12 of 22 stations. A ranking of where to look next, not a plan.

| | Station | New riders a day | Commuters nearby | Buys |
|---|---|---:|---:|---|
| 1 | El Musheer Ahmed Ismail | +1,152 | 33,716 | 6 vans, 1 dock |
| 2 | Hesham Barakat | +912 | 17,247 | 7 vans, no docks |
| 3 | El Azhar University | +874 | 20,641 | 7 vans, no docks |
| 4 | Cairo Stadium | +701 | 27,180 | 6 vans, 1 dock |
| 5 | Air Force Hospital | +666 | 20,476 | 7 vans, no docks |
| 6 | The Seventh District | +642 | 16,576 | 6 vans, no docks |
| 7 | Jehan el Sadat | +580 | 16,259 | 4 vans, 3 docks |
| 8 | Al Lotus | +571 | 12,491 | 4 vans, 4 docks |
| 9 | Investors | +485 | 17,246 | 7 vans, no docks |
| 10 | Narges | +449 | 17,065 | 7 vans, no docks |
| 11 | One Ninety | +403 | 10,775 | 4 vans, 3 docks |
| 12 | Golden Square | +378 | 12,177 | 4 vans, 3 docks |

Narges reads +449 here, not +458: in this table a home belongs to its nearest station, so a few of its homes go to its neighbours.
Nobody has checked these sites. Most station entrances are assumed, and Metro line 3 near Cairo Stadium is not counted.

## Hard questions

* **Who pays every year?** A feeder budget. The full cost is about EGP 17 per new trip; the rider's fare covers EGP 10 of it.
* **Why not scooters?** With every cost on the bill, vans win, and a wheelchair user can board one. If a company brought its own
  134 scooters, the best plan would have 8 docks and reach +585.
* **Is 1,179 riders a day real?** It is the model's estimate for homes within 1.5 km. We have no count to compare it with.
* **What could still be wrong?** How many people switch to rail, the one-way map, traffic at the station, and kerb space at the stops.
* **The crossing and green lane in the 3D view?** A concept drawing. They are not in this plan.
* **How accurate is the 3D station?** Fitted to dashcam frames. On two frames it never saw, named points were off by about 0.45% of the
  image width and outlines by 1.8% on average (worst 4.9%). Real heights could be off by 15% or more. It is not a survey.
