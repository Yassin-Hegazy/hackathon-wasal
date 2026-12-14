# Rules for the overnight network design (written 2026-12-14, before any search ran)

The search may change **what we build and where**. It may not change how people behave or what things cost.

## Fixed before the search

| Item | Value | Why |
|---|---|---|
| Demand curve, walking speeds, heat, safety, personas | `Params()` as in `wfeo/model-validation` | Same model as the audit |
| People willing to use a shared scooter | 35% (stress: 18%, 60%) | Same as the audit |
| Scooter speed, unlock time | 14 km/h, 1.5 min | Same as the audit |
| Protected lane | EGP 900 per post every 2.5 m, +32% design and contingency | `business.py` unit costs |
| Dock site | Pad EGP 80k + 2 signs, +32% | `business.py` unit costs |
| Dock size | 15 scooters per pad. A dock that needs more pays for another pad | Closes a gap in the audit: docks had no limit |
| Scooters needed | One scooter serves 2 inbound trips in the 2-hour morning peak, with rebalancing | ASSUMED |
| Scooter running cost | EGP 22,000 a year each (EGP 30k scooter over 3 years, plus charging, repairs, rebalancing) | ASSUMED, stress ±50% |
| Shuttle van | EGP 650,000 a year for a full day (lease 300k, two shifts of drivers 288k, energy and upkeep 62k), 8 seats | The team's EGP 1.3M for 2 vans |
| Peak-only van | EGP 475,000 a year (one driver shift, half the energy), no midday service | Same source, scaled |
| Van speed, stop time | 15 km/h, 20 s per stop | Same as the audit |
| Van routes | Real one-way streets from OpenStreetMap | Closes a gap in the audit: routes ignored one-way streets |

## Who pays for the scooters

Two accounts, always reported together:

1. **Operator supplies the scooters** (the team's original rule, and the audit's).
2. **Everything on the bill**: the plan also pays for the scooters' first year, exactly as it already does for shuttles.

## Where scooters may go

* On quiet streets (LTS 1-2): no lane needed. The engine already lets them ride there.
* On busy streets (LTS 3-4): only inside a protected lane that the plan pays for.
* Arterials (LTS 4) count four times their length when choosing a route, so the design avoids them.

## What counts as a success

* Every headline number comes from the full engine, not from the fast search model.
* The design is compared with the audit's plan at the same budget, under the same assumptions, in both accounts.
* The plan is re-tested in 50 demand worlds (every behaviour input ±25%).
* New dock sites and shortcuts are desk designs. They stay labelled "not site-checked".
* If a result is worse or no better, it is reported that way.

## Corrections made after the first search

Three things turned out to be wrong. All were found by checking results against real images. Behaviour
numbers and prices did not change, and every plan (new and old) was scored again afterwards.

1. **The south stairs were not joined to the street.** OpenStreetMap ends them 3 m from the frontage road. The model
   sent everyone living south of the station on a detour of up to 4 minutes. Dashcam clip F shows the entrance
   standing at street level on the strip between the two roads, with no fence. `scripts/19_join_entrances.py` joins every entrance to the street it stands on. Today's modelled
   ridership rises from about 975 to 1,179 a day, and every plan's gain was measured again from there.
2. **A van route ran through a private club.** The first designed loop passed the club's swimming pool. The map has no
   access tag on that road; the satellite check (`scripts/23_satellite_check.py`) caught it. Vans and scooters are now
   kept off service roads inside clubs, hotels, schools, malls and similar grounds, and off roads marked permissive.
   This makes loops longer and gains smaller.
3. **Vans were allowed to turn round in the street.** At the busiest station the loops came back the way they went, which
   needs a U-turn inside a junction in Nasr City. A van that would leave a stop by the street it came in on now drives
   250 m round the block. The Narges loop in the EGP 2M, 3M and 5M plans never turns round, so those plans stayed the same.
   The EGP 7.5M and 10M plans and all 12 station designs were searched again with this rule.
