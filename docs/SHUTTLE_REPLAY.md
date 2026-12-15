# Would the van reach the last stop with seats left?

Open [the morning simulation](http://127.0.0.1:8770/index.html?queues=1) with the local demo running. Or choose a budget with a shuttle and click **Test the morning queue**. Select a row to find that stop on the map.

## A 30-second demonstration

1. **Regular service** — Five eight-seat vans give us about 256 seat opportunities for 246 expected requests in two hours. But 152 requests come from the last two stops. Point to stop 6. With ordinary boarding, about one in three riders there waits longer than ten minutes.
2. **Protect later stops** — Reconsider who is already waiting ahead at every pickup. With the same vehicles, we simulate 17 fewer long waits per morning. The average wait barely moves. People at stop 5 give up some of their advantage.
3. **Bunched vans** — The former fixed rule made things worse. Now we space the vans and adapt the seat limit. Show the reduction in very short gaps, then the extra people left in line at closing.

![WASL morning replay](figures/shuttle-queue.jpg)

## EGP 5 million plan

Each row compares ordinary boarding with the same selected rule on 1,000 paired simulated mornings. Percentages count eligible requests waiting over ten minutes. The worst column takes the maximum over stop-level rates, separately for each policy. The closing queue includes all outstanding requests.

| Morning | Whole loop | Worst stop | Mean queue at close |
| --- | ---: | ---: | ---: |
| Regular | 10.97% → 3.44% | 32.75% → 9.27% | 10.81 → 9.48 |
| Half the arrivals in the middle 30 minutes | 33.21% → 31.82% | 69.32% → 57.43% | 29.40 → 27.75 |
| 20% longer laps | 27.34% → 24.52% | 79.95% → 63.83% | 37.84 → 35.94 |
| One van unavailable | 29.59% → 28.58% | 85.07% → 70.52% | 45.53 → 43.89 |
| Uneven spacing | 17.74% → 15.96% | 45.46% → 28.23% | 15.63 → 16.86 |
| Uneven spacing and reporting delay | 17.74% → 15.38% | 45.46% → 30.41% | 15.63 → 16.74 |
| Two-minute reporting delay, held out | 10.97% → 4.03% | 32.75% → 11.51% | 10.81 → 9.93 |

Under regular service, 24,773 of 225,767 eligible requests exceeded ten minutes with ordinary boarding, versus 7,770 with protection. The paired reduction ranged from 0 to 40 at the 5th and 95th percentiles of mornings. Stop 5 rose from 0.08% to 1.20%. Mean recorded wait rose from 4.00 to 4.02 minutes while the 95th percentile fell from 15.28 to 9.52 minutes. These figures describe simulation variability under fixed assumptions. They do not measure uncertainty in the underlying demand forecast.

## How it works

- Trace each selected building exit through WASL's street graph to its boarding stop. Reconcile the sum against the published unserved-plus-served requests for each loop, budget and period. Use the morning vector for this replay.
- Start with empty queues and empty circulating vans, random schedule phase and stop offsets from the route. Draw independent Poisson counts by stop with uniform arrival times except for the rush case. Passengers queue in arrival order at each stop, stay aboard to the terminal and never abandon the queue. Boarding does not change dwell time.
- At each stop, consider downstream queues within one nominal headway. Hold up to the selected cap for reported riders meeting the minimum wait. Recalculate at the next stop. Give local riders priority if their next scheduled pickup would be too late or outside the window. The EGP 5M cap is seven with no minimum age. This is a ceiling, so an empty downstream queue reserves zero seats.
- Compare ordinary boarding and 28 combinations of caps 1–7 and age thresholds 0, 2, 4 and 6 minutes. Choose separately per loop on 150 mornings per training case (seed 74136). Minimize the average of the four worst-stop rates. Reject a rule if any training case loses more than 0.5 mean boardings or adds more than 0.5 percentage points to the whole-loop rate. Break ties by overall rate, cap and age. Some loops keep ordinary boarding.
- On routes using holds, train a second rule on 450 uneven mornings (seed 74148). Space empty vans before pickup 1 by at least 0, 50, 55 or 60 percent of nominal headway. If a gap at any stop deviates by more than 10 percent, switch to a lower or equal cap for the rest of the window. Search all integer fallback caps from zero to the original limit. Exclude settings that increase either long-wait rate or lose more than one boarding per morning in training. Prefer feasible spacing, then minimize overall percentage plus 0.05 times worst-stop percentage minus five times the spacing fraction. These are design preferences. We revised the search after exploratory runs with weaker spacing barely reduced bunching.
- Evaluate with seed 74137 for the original conditions and 75067 for the final uneven runs. Both policies see identical arrivals and per-vehicle travel draws. Each lap independently takes 80–120% of nominal time, uniformly drawn, starting one lap before opening. A held vehicle starts its next lap later. Cases reuse seeds and identical loops reuse results. For delayed counts, new downstream arrivals take two minutes to appear and boardings are known immediately. No delay cases enter training.

At EGP 5M the selected minimum is about 135 seconds, and the fallback cap is six. Across all stops, gaps shorter than half the timetable fell from 32.45% to 9.05%. Each gap between consecutive pickup opportunities at the same stop counts once, even if the van is full. The previous fixed seat policy produced 18.77% long waits on those same draws. Mean wait rose from 5.67 to 6.12 minutes under the new control versus ordinary boarding. The 95th percentile fell from 18.10 to 15.24. The extra 1.23 people left waiting at closing exceeded the training tolerance of one. This is a pilot tradeoff. Check space for holding an empty vehicle, actual time lost, staffing and terminal queues before using this rule.
- Include anyone arriving with at least ten minutes left in the long-wait denominator, including people still queued at close. Boarding exactly at ten minutes is on time. Mean and percentile waits cover all arrivals and stop at boarding or closing, whichever comes first. They understate eventual waits for anyone left behind.

## Before a pilot

Record anonymous pickup times, boarding counts, people left behind, vehicle gaps and accessible seating availability at all six stops. Compare predicted queues with observed ones before acting on the holds. Check the impact on early stops and passengers without phones. Test queue reporting and dispatch costs separately. The model assumes one seat per request, reliable reporting apart from the delay test and fixed demand. It does not price a sensing system, simulate wheelchair-specific dwell or estimate people switching modes after a missed van. The published ridership and financial results are unchanged.

## Reproduce locally

Run from the repository root with the WASL Python dependencies installed.

```sh
python scripts/26_shuttle_replay.py --reuse
python -m pytest tests/test_queues.py tests/test_feeder.py tests/test_demand.py tests/test_design.py -q
python -m http.server 8770 -d web
```

After regenerating the plan, run `python scripts/26_shuttle_replay.py --data data/processed` with matching processed inputs to rebuild both `docs/shuttle_inputs.json` and `web/data/shuttle_replay.json`. The demo hides reports with an older plan timestamp. With Chrome and Playwright installed, run `node tools/check_queues.cjs` while serving the demo. Browser screenshots go to `reference/`.
