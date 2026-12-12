# WASL | وصل · Getting to Narges Station

**WFEO technical review · December 2026**
[Offline budget explorer](../web/wfeo.html) · [Scenario results](../web/data/narges_replay.json) · [Fixed-plan checks](../web/data/wfeo_checks.json)

### Suggested presentation

> At Narges Station, the last kilometer can decide whether someone takes the monorail. WASL compares street projects under the same budget, including the time spent walking, waiting and riding. It also tests how much a decision costs in missed riders when demand changes.
>
> At EGP 1 million, choosing the M-02 scooter corridor adds an estimated 74 daily riders. Ranking individual fixes by riders per pound adds 68. At EGP 10 million, the estimates are 416 and 401. The larger plan adds riders but its rail fare income falls short of the annual running costs. That distinction matters to a planner.
>
> Our first step would be to test M-02 with a temporary service and measure who actually switches to rail. The larger plan depends on residents being willing to ride scooters. For people who cannot use them, a separate step-free access pilot is essential.

**Evidence status.** These are modeled scenarios reconstructed from the December 5 map exports. They have no observed passenger calibration. Use the technical findings to motivate a pilot. The original hackathon dashboard and video remain historical records.

## Demo sequence

Open the downloaded HTML file in a browser. No server or external map service is needed.

1. **EGP 1M** — Compare M-02, a dock and a proposed 1.632 km protected connector, against the one-at-a-time choice of M-11 plus ADA-04-1. All 155 affordable combinations were evaluated.
2. **EGP 10M** — Show the additional coverage and explain the unrecovered capital. The search at this budget is bounded.
3. **EGP 5M** — Explain why the feeder proposal changed. Keep the six scooter sites fixed and vary willingness. At 18%, the gain drops to 157 riders and the investment fails to recover within ten years.
4. Show the EGP 2M and 3M ties. A coordinated search can confirm the simpler choice.

| Budget cap | WASL added riders/day | One at a time | Advantage | Discounted operator payback | Mean riders lost | 95th percentile lost |
|---:|---:|---:|---:|---:|---:|---:|
| EGP 1M | 73.9 | 67.7 | 9.1% | 37.9 months | 2.5 | 13.8 |
| EGP 2M | 147.0 | 147.0 | 0.0% | 41.5 months | 5.8 | 28.7 |
| EGP 3M | 217.6 | 217.6 | 0.0% | 42.4 months | 6.7 | 35.2 |
| EGP 5M | 305.4 | 290.8 | 5.0% | 51.4 months | 9.8 | 43.5 |
| EGP 7.5M | 360.0 | 341.9 | 5.3% | Unrecovered in 10 years | 25.0 | 89.3 |
| EGP 10M | 415.9 | 401.1 | 3.7% | Unrecovered in 10 years | 18.6 | 56.2 |

The optimizer rewards added daily riders and gives extra weight to wheelchair users, older adults and women traveling in the evening. The comparison rule ranks projects by standalone riders per pound. Percentage differences use unrounded values. Both methods respect the same spending limit and shared connector costs.

### Why the EGP 5M recommendation changed

The [archived attribution](../web/data/attribution.json) credits EV-01 and EV-03 with 380.9 and 369.0 riders, respectively. Their combined 749.9 represents 91.6% of the 818.9-rider gain. The 386.6 figure came from EV-01 operating alone.

The old engine routed people from each stop over the fastest available path, allowed a fixed 2.5-minute wait and shared the feeder network across lines. The revised model prices the rest of a scheduled ride from each stop. It gives each proposed line its own fleet and keeps its connector separate from scooter routes.

| Proposed service | Pickups | Full cycle | Cycle time | Expected wait | Inbound seats/hour | Additional riders/day alone |
|---|---:|---:|---:|---:|---:|---:|
| EV-01 | 14 | 6.32 km | 30.3 min | 7.6 min | 31.7 | 46.9 |
| EV-02 | 4 | 4.05 km | 17.9 min | 4.5 min | 53.7 | 51.9 |
| EV-03 | 14 | 5.88 km | 28.5 min | 7.1 min | 33.7 | 57.6 |
| EV-04 | 4 | 3.01 km | 13.7 min | 3.4 min | 70.1 | 35.8 |

EV-01's 1.865 km is the station leg. The inferred service leaves the station, follows that leg to the bay, visits the closest remaining stop by local street distance, returns to the bay for the last pickup and then returns to the station. The connector is a proposed alignment inherited from the scooter design. Vehicle legality, one-way restrictions, turning space, curb access and traffic delays need field verification.

- **Schedule.** Assume 15 km/h, 20 seconds per pickup and station stop, two evenly spaced eight-seat vans per line and random arrivals. Cycle minutes equal distance divided by 250 m/min plus dwell. Average wait is one quarter of cycle time. Inbound capacity is 960 divided by cycle minutes. EV-01 alone adds 64.8, 46.9 or 34.0 riders when dwell is 10, 20 or 30 seconds.
- **Seats.** Allocate expected inbound boardings across the morning, midday and evening using daily weights of 50%, 20% and 30% over assumed windows of two, four and three hours. Existing rail riders use seats too. When a line fills, each group receives the same served proportion. Unserved passengers reconsider rail via their best non-feeder route. This average-flow approximation omits queues, uneven arrivals, return demand and space lost to mobility devices.
- **What drove the reduction.** In the original plan under revised assumptions, EV-01 attracts 31.9 expected morning boardings for 63.4 seat equivalents across two hours. EV-03 attracts 37.2 for 67.3. Longer waits and rides are decisive in this scenario. Neither line reaches capacity.

### Funding and access

Using the same reconstructed geography and 35% scooter willingness, the original two-feeder package adds **173.5** riders. It generates EGP 902,229 annually against EGP 2,811,360 in modeled annual expenses. The revised package selects **M-02, M-04, M-05, M-09, M-10 and M-11** for EGP 4,831,702. It adds **305.4** riders, with EGP 1,588,083 in annual rail fares and EGP 144,951 in upkeep.

**Discounted payback** deducts annual service and upkeep from incremental fare revenue, discounts the net cash flow at 10% real over ten years, and interpolates the first break-even year. The first-year service reservation counts toward the budget. Remove that reservation from construction capital and expense it every year starting in year one. Holding the archived 818.9 riders fixed gives 22.7 months, consistent with the existing 1.89-year business report. The archived 13.8-month gross figure omitted recurring expenses.

The scenario combines rail receipts and access-project expenses. It assumes the rail timetable has spare capacity and a separate operator provides the scooter fleet. Verify concession charges, replacement costs, operating responsibilities and revenue sharing before using these figures for funding.

| Willing to use scooters | Same six sites, added riders/day | Payback |
|---:|---:|---:|
| 0% | 0 | Unrecovered |
| 18% | 157.1 | Unrecovered |
| 35% | 305.4 | 51.4 months |
| 60% | 523.5 | 26.2 months |

The original street import inferred fragmented ramps from road class. The revised model assigns an extra 1.5 times free-flow wheelchair time on top of the ordinary sidewalk penalty, with a total penalty cap of 2.5. Stairs, prohibited crossings and active steep-grade exclusions remain blocked. Baseline midday access within 15 minutes increases from **0.526% to 0.846%** on this reconstruction. The six scooter sites leave that measure unchanged. Access measures reaching the station approach. Step-free platform access still requires an audit.

### How reliable is the choice?

Across 50 seeded demand scenarios, each search compares the fixed plan with feasible alternatives evaluated in that scenario, the original shortlist and one-at-a-time picks. Loss is the highest evaluated daily rider gain less the fixed plan's gain. The exact-match statistic separately tracks which bundle maximizes the weighted objective. Each scenario varies behavioral and travel inputs by up to 25%, including feeder speed and dwell. The number of vans, service windows and construction prices stay fixed. A separate 1,000-draw test varies prices.

At EGP 5M the same bundle won in 32% of scenarios. Holding the original choice fixed cost 9.8 riders per day on average. The 95th percentile was 43.5, and the largest shortfall reached 121.2. A plan can remain competitive on average yet perform poorly in some scenarios.

These percentiles describe stress scenarios. They are not a confidence interval for observed ridership. Beyond EGP 1M, bounded search can miss better bundles and understate loss.

### Published context

[Al Jazeera, 1 June 2026](https://www.aljazeera.com/features/2026/6/1/egypts-new-monorail-offers-a-modern-ride-but-cairo-is-still-not-convinced) reported a lightly used early service and interviews describing both affordability and station access barriers. It listed single fares of EGP 20, 40, 55 and 80 and a 50% subscription discount. [Masrawy, 11 May 2026](https://www.masrawy.com/news/news_egypt/details/2026/5/11/2986263) also reported discounts of up to 50%. EGP 10 per rail trip is a conservative short-trip revenue assumption. The model uses two trips per day over 260 working days. Neither report measures the average fare collected at Narges or establishes a local causal effect.

### Technical audit and reproducibility

The archived score for jaywalking exposure was zero through EGP 5M. It was negative at EGP 7.5M and 10M. The engine retains the original 0.5 penalty weight, and the pitch makes no claim of crash reduction.

The source exports preserve 4,993 centroids, 17,488 modeled commuters, 3,641 street features, shade samples and the intervention geometry. The original graph, building polygons and gate assignments are absent. The replay merges rounded street endpoints, infers the four entrances from the footbridge and route endpoints, excludes the final 14 inferred split nodes from nearest-node assignments, treats unverified social and dog scores as neutral and reuses the existing candidates. It cannot recreate gated access for the 1,352 buildings identified as inside compounds in the original data notes.

Before changing the model, the reconstructed baseline was 978.7 versus 974.6 in the archive. The original 5M package produced 826.4 versus 818.9. The original 7.5M package produced 942.4 versus 1,031.8. That larger difference is a reason to treat the revised rankings as provisional. The archived margins at 1M and 10M were 19.3% and 9.4%. At 2M, 3M and 5M they were 0%, 0.5% and 0.2%.

Run from the repository root with Python 3.12. Set the worker count to match available memory. One worker gives the same seeded scenarios.

```bash
python -m pip install -r requirements-dev.txt
python scripts/16_replay_narges.py --workers 4
python scripts/18_wfeo_checks.py
python scripts/17_wfeo_demo.py
python -m pytest -q -rs
```

The replay reads the December 5 versions of `web/data/streets.geojson`, `catchment.json` and `wasl_results.json`. It never replaces them. If the full inputs become available, run `python scripts/03_run_optimization.py --showcase --draws 50 --workers 4` in a separate checkout, then regenerate downstream outputs. Keep full-input and reconstructed results separate.

Street geometry © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Building-derived inputs from GlobalBuildingAtlas, CC BY-NC 4.0 per the project [data notes](../data/README.md). Verify local imagery and dataset reuse terms before distributing the original media.
