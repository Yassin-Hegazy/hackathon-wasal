> **GIW26 archive.** These figures predate the revised feeder model. See the [WFEO review](WFEO.md) for current scenario results.

# WASL finals (16 Dec): what changed since the video, the pitch, and the hard questions

Branch `t3/finals`. Every number below comes from `web/data/*.json` after the 2026-12-05 evening rerun
(`09 prep → 03 --showcase --draws 12 → 05 → 08 → 04 → 09 post → 09_attribution → 10 → 11 → 12`).

## What changed since the submitted video

1. **Scooter uptake is no longer assumed to be 100%.** The video's model let every commuter whose scooter
   route was faster take a scooter. Now only **35%** of commuters are counted as willing to use a shared
   e-scooter at all (`scooter_willing`, ASSUMED from US pilot surveys: 34% of San Francisco e-scooter users
   and 18% in Arlington, VA rode to or from transit). `docs/SCOOTER_WILLINGNESS.md` re-picks every budget at
   18% / 35% / 60% / 100%.
2. **The plan became shuttle-first.** At EGP 5M WASL now buys one dock (M-05), one ramp kit (ADA-02-1) and two
   accessible EV shuttle loops (EV-01, EV-03): **+819 riders a day** (video: +1,058 with four docks). Between 18%
   and 60% scooter uptake the 5M result only moves between +788 and +868, so the plan no longer rests on the
   number nobody has measured.
3. **The pilot is the EV-01 shuttle, not the M-02 dock** (`web/data/pilot.json`, app block "Start here").
4. **The optimizer checks every bundle where it can.** A budget with at most 3,000 affordable bundles is now
   searched exhaustively, and the best single fixes are extra starting points for local search. In the video,
   the 1M and 2M picks were not the best possible; now both are certified best of every affordable bundle
   (155 at 1M, 10,792 at 2M; certificate in the app's "Who earns the riders").
5. **The fare, side by side** (`docs/FARE_LEVER.md`, app block "The fare, next to the street fixes").

## Headline numbers (EGP 5M, 35% scooter uptake)

| | Today | With WASL |
|---|---|---|
| New daily monorail riders | 975 | **+819** |
| Commuters within 15 min, 08:00 | 16.9% | **34.7%** |
| Women within 15 min, 19:30 | 16.9% | **33.0%** |
| Wheelchair users within 15 min, 13:30 | 0.5% | **7.6%** |
| Cost (incl. the shuttles' first year of running) | | EGP 4.98M |
| Cars off the road / CO2 | | ~243 a day / ~430 t a year |
| Operator payback (after the shuttles' running costs, discounted) | | ~1.9 years |

Robustness at 5M: in 12 demand worlds (every input ±25%) WASL picked the exact same bundle in 6 and was never
worse than ranking fixes one at a time; the two shuttle loops are the stable core.

## The pilot: EV-01 accessible shuttle loop

- 14 hail-and-ride stops on a 1.9 km quiet-street loop to the station (desk estimate: **not site-checked yet**).
- EGP 0.6M to build, EGP 1.3M a year to run (two vans and drivers, ASSUMED).
- **+387 new riders a day** (modelled), including ~13 wheelchair users and ~27 women after dark.
- Access within 15 min: commuters 16.9 → 25.7%, women at night 16.9 → 25.7%, wheelchair 0.5 → 3.7%.
- New fares about EGP 2.0M a year: more than its running cost.
- It is the best single fix at EGP 2M at **every** scooter-uptake share we tried, and it sits at the knee of the
  budget curve (2M): after it, each extra 100k buys about a quarter as many riders.
- **Go / no-go after three months:** 193+ new riders a day (half the model) → build the rest; below that, re-fit
  the model to the counts before spending more. Count boardings per stop and hour, wheelchair and walker
  boardings, women boarding after 18:00, and run a short exit survey (where from, what they did before).

## 60-second pitch (English; say it in Arabic where it's natural)

> Cairo built the monorail. Around Narges, about seventeen and a half thousand people commute, and fewer than a
> thousand ride. The five-lane road isn't the main reason: distance and heat are. WASL rebuilds the area from
> real data, every building, every street, real shade, and searches every affordable bundle of street fixes for
> the one that brings the most people to the station, counting wheelchair users and women after dark.
> With five million pounds it adds about eight hundred riders a day and doubles access for women at night. It
> doesn't bet on scooters: the plan holds whether a fifth or more than half of people would ride one. We'd start
> with one accessible shuttle loop for under two million pounds, count riders for three months, and only then
> build the rest.

## Hard questions and honest answers

**"How do you know people will ride scooters in 40 °C heat?"**
We don't, and that's why the plan no longer depends on it. We count only 35% as willing (US pilot surveys) and
re-ran the plan from 18% to 100%. Below 60%, WASL moves the money into shuttles and the 5M result stays between
+788 and +868 riders. The pilot is a shuttle, not a scooter dock.

**"The monorail's real problem is the fare, not the walk."**
Both are. WASL doesn't change the fare, so we put the two side by side (`docs/FARE_LEVER.md`). With published
elasticities (UK/European, -0.3 short run to -0.6 long run), a 50% fare cut adds about 225–500 riders around this
station and loses EGP 1.2–1.9M of fares a year here, and far more across the whole line. WASL adds +819 for a
one-off EGP 5M and brings about EGP 4.3M of fares a year. They stack: with both, about +1,230 to +1,740.

**"Are these riders real?"**
They are modelled: real buildings (Global Building Atlas), real streets (OSM), real shade; the choice curve and the
persona shares are published or team assumptions, each listed in the app's assumptions table. That is exactly
what the three-month pilot measures before more money is spent.

**"Is WASL's pick really the best?"**
At 1M and 2M, yes, proved: we scored every affordable bundle (155 at 1M, 10,792 at 2M) and WASL's pick is the best
of them (the app's certificate). Above ~40,000 bundles (3M and up) it uses local search and the app says that too. At 2–5M, ranking fixes one at a
time happens to land close to WASL; WASL's value there is the equity weighting, the uncertainty checks and the
proof, not a big margin.

**"Why should a developer or HOA pay for a shuttle?"**
The loop runs inside and between compounds that today have no walkable route to the station; the shuttle sells
their units ("15 minutes to the monorail"). The candidate's funder field names compound HOAs/developers with a
NUCA boarding bay, following the shuttle model the big New Cairo developments already run.

**"What's not done?"**
The shuttle loops and ramp kits are desk estimates, not site-checked. The 35% scooter share and the fare
elasticities come from outside Egypt. No Cairo field counts yet: that's the pilot.
