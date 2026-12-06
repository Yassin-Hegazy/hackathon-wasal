# Re-record blocks for the extended deadline (6 Dec, 4 PM)

Numbers frozen at main `c8cb363` (35% scooter uptake, EV-01 shuttle pilot). Keep audio 01, 02, 03 and 07
as recorded. Record each block as its own voice note with about a second of silence at the start and end. v2 (6 Dec, noon): adds
the New Cairo feeder gap and Doha's feeder routes (A), a realism check and the scaling line (B), trimmed elsewhere so
the video stays under 6:00 at a normal pace (about 2.3 words a second). v3 (12:40): clearer wording, and segment 05
re-recorded so the 3D crossing is framed as the fix that matters once far-side bus riders count (it is not in the 5M plan).

## Block A: replaces all of audio 04 (the result), 196 words, about 85 s

> Pick a budget and WASL picks the bundle. A fix earns riders when it brings homes within fifteen minutes of the
> station, and two fixes that serve the same homes don't add up. At one and two million pounds we checked every
> bundle, over ten thousand, and WASL's pick is the best. At two million, that's one accessible electric shuttle
> loop: about three hundred and ninety new riders a day. At five million: two shuttle loops, a scooter dock and a
> ramp kit, about eight hundred and twenty more riders a day, close to double today's. Our biggest unknown: how many
> would ride a scooter. From a fifth to more than half, the plan barely moves, because it's built on shuttles. The
> surprise: the five-lane road isn't the main barrier. Distance is. Most homes are one to two kilometres out, too far
> to walk in the heat. Reporters found the same gap: in New Cairo, no lines feed the monorail. Doha runs seventy-six
> feeder routes for exactly this. Count the buses too, and a crossing under the station goes from fifteen extra
> riders to seventy-three, because bus riders on the far side cross on foot today.

## Segment 05: replaces all of audio 05 (the 3D street), 93 words, about 40 s

> This is South 90th rebuilt in 3D from a public dashcam video, placed among the real buildings at real scale. You
> can measure it: about nineteen metres kerb to kerb. Here is the station crossing, which matters once far-side bus
> riders are counted: two stages with a refuge in the median, signals that stay dark until someone presses, and a
> protected scooter lane to the dock. And around the neighbourhood: bollards so the sidewalk stays a sidewalk, level
> driveways, shade. These are concepts, not engineering drawings; each one is priced in our repository.

## Block B: replaces all of audio 06 (impact and pilot), 221 words, about 95 s

> Two shuttle loops, a scooter dock, a ramp kit and their lanes cost just under five million pounds, including the
> shuttles' first year of running. Commuters reaching the station in fifteen minutes go from seventeen to thirty-five
> percent. For women walking after dark, from seventeen to thirty-three percent, almost double. For wheelchair users,
> from under one percent to almost eight. Counting the shuttles' running costs, the operator earns it back in about
> two years, and it takes about two hundred and forty cars off the road every day. What about the fare? Halving it
> would add two to five hundred riders, but lose up to two million pounds a year. WASL adds more riders and brings
> fares in. And you can do both. We wouldn't build it all at once. Start with one shuttle loop: six hundred thousand
> pounds to build, and its new fares cover its running cost. Is its forecast realistic? It's about four people per
> loop on eight-seat vans, in a city where two in three vehicle trips are already public transport. Run it for three
> months and count every boarding. If it carries two hundred a day, half the forecast, build the rest. If not, we fix
> the model before spending more. This data covers all twenty-two monorail stations, so the next one runs the same
> way.

Build: `python final/build_blocks.py --a04 A --a05 C --a06 B`, then `bash final/finish.sh --new-blocks OUTNAME`.

## Where each number comes from

| Said | Value | File |
|---|---|---|
| over ten thousand bundles, WASL's pick is the best | 10,792 at 2M, certified | `web/data/attribution.json` |
| about 390 at 2M | +386.6 (EV-01) | `web/data/wasl_results.json` |
| about 820 at 5M, close to double | +818.9 on 974.6 | same |
| a fifth to more than half, barely moves | 18% → +788, 60% → +868 | `web/data/scooter_willingness.json` |
| fifteen to seventy-three; the 3D crossing matters once far-side bus riders count | X-06: +14.9 → +72.5 | `web/data/transit_scenario.json` |
| just under five million | EGP 4.98M | `web/data/wasl_results.json` |
| 17 → 35%, women 17 → 33%, wheelchair under 1 → almost 8 | 16.9 → 34.7, 16.9 → 33.0, 0.5 → 7.6 | same |
| about two years (operator, after running costs) | 1.89 y discounted | `web/data/business_case.json` (app tile "1.9 y") |
| 240 cars off the road (CO2 430 t now app-only) | 243.1 | `web/data/wasl_results.json` |
| halving the fare: two to five hundred riders, up to 2M a year lost | +225 / +503, EGP 1.95M / 1.23M | `web/data/fare_lever.json` |
| 600k to build, fares cover running, two hundred a day = half the forecast | 605k, 2.04M vs 1.3M, 193 | `web/data/pilot.json` |
| four people per loop on eight-seat vans | 387 riders x 2 trips over 2 vans x 15 h (6am-9pm) on a 10-min loop = 4.3 a loop | `src/wasl/business.py` (2 leased 8-seat vans), `params.py` shuttle_wait_min (5-min headway) |
| two in three vehicle trips are public transport | "Around 63 percent of the 22 million motorized trips" | [World Bank, 29 Aug 2023](https://www.worldbank.org/en/news/feature/2023/08/29/electric-buses-will-help-cairo-move-toward-a-greener-future) |
| in New Cairo, no lines feed the monorail | "in New Cairo, there are no connecting lines to the monorail" (feature, author's assertion) | [The New Arab, 9 Oct 2026](https://www.newarab.com/features/cairo-commuters-give-their-verdict-citys-new-monorail) |
| Doha runs 76 feeder routes | "taking the total metrolink feeder routes to 76" (first/last-mile) | [Qatar News Agency, 15 Nov 2026](https://qna.org.qa/en/News-Area/News/2026-11/15/mot-introduces-new-metrolink-feeder-routes) |
| data covers all 22 monorail stations | GBA buildings, OpenStreetMap, ESA WorldCover and Copernicus DEM are global; 22 stations per Ahram | `docs/CANOPY.md`, `docs/TERRAIN.md` |
