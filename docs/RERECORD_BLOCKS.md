# Re-record blocks for the extended deadline (6 Dec, 4 PM)

Numbers frozen at main `c8cb363` (35% scooter uptake, EV-01 shuttle pilot). Keep audio 01, 02, 03, 05 and 07
as recorded. Record each block as its own voice note with about a second of silence at the start and end.

## Block A: replaces all of audio 04 (the result), about 85 s

> Pick a budget and WASL picks the bundle. It weighs every fix against the others, because two fixes that serve
> the same homes don't add up. At one and two million pounds we checked every possible bundle, more than ten
> thousand of them, and WASL's pick is the best. At two million, that's one accessible electric shuttle loop:
> about three hundred and ninety new riders a day. At five million: two shuttle loops, a scooter dock and a ramp
> kit, about eight hundred and twenty more riders a day, close to double today's. And we tested our own biggest
> assumption: how many people would actually ride a scooter. Whether it's a fifth of them or more than half, the
> plan barely moves, because it's built on shuttles. The surprise: the five-lane road isn't the main barrier.
> Distance is. Most homes are one to two kilometres out, too far to walk in the heat. Count the buses too, and a
> crossing under the station goes from fifteen extra riders to seventy-three, because bus riders on the far side
> cross on foot today.

## Block B: replaces all of audio 06 (impact and pilot), about 90 s

> Two shuttle loops, a scooter dock, a ramp kit and their lanes cost just under five million pounds, including
> the shuttles' first year of running. Access to the station within fifteen minutes goes from seventeen to
> thirty-five percent of commuters. For women walking after dark, from seventeen to thirty-three percent, almost
> double. For wheelchair users, from under one percent to almost eight. Counting the shuttles' running costs, the
> operator earns it back in about two years, and it saves about four hundred and thirty tonnes of CO2 a year, around two hundred and forty cars off the road every
> day. What about the fare? Cutting it in half would add two to five hundred riders here, and lose up to two
> million pounds of fares a year at this station alone. WASL adds more riders, once, and brings fares in. And the
> two stack. We wouldn't build it all at once. Start with one shuttle loop, EV-01: six hundred thousand pounds to
> build, and its new fares cover its running cost. Run it for three months and count every boarding. If it
> carries at least half of what the model says, about two hundred riders a day, build the rest. If not, we fix
> the model before spending more.

## Where each number comes from

| Said | Value | File |
|---|---|---|
| more than ten thousand bundles, WASL's pick is the best | 10,792 at 2M, certified | `web/data/attribution.json` |
| about 390 at 2M | +386.6 (EV-01) | `web/data/wasl_results.json` |
| about 820 at 5M, close to double | +818.9 on 974.6 | same |
| a fifth to more than half, barely moves | 18% → +788, 60% → +868 | `web/data/scooter_willingness.json` |
| fifteen to seventy-three | X-06: +14.9 → +72.5 | `web/data/transit_scenario.json` |
| just under five million | EGP 4.98M | `web/data/wasl_results.json` |
| 17 → 35%, women 17 → 33%, wheelchair under 1 → almost 8 | 16.9 → 34.7, 16.9 → 33.0, 0.5 → 7.6 | same |
| about two years (operator, after running costs) | 1.89 y discounted | `web/data/business_case.json` (app tile "1.9 y") |
| 430 t, 240 cars | 429.8 t, 243.1 | `web/data/wasl_results.json` |
| half fare: 200–500 riders, up to 2M a year lost | +225 / +503, EGP 1.95M / 1.23M | `web/data/fare_lever.json` |
| 600k to build, fares cover running, about 200 a day | 605k, 2.04M vs 1.3M, 193 | `web/data/pilot.json` |
