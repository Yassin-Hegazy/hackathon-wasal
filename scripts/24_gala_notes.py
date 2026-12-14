"""Write docs/GALA.md from the published results, so the document and the page can't disagree.

    python scripts/24_gala_notes.py
"""
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WEB = REPO / "web" / "data"
load = lambda f: json.loads((WEB / f).read_text(encoding="utf-8"))


def n(x, k=0):
    return f"{Decimal(str(x)).quantize(Decimal(1).scaleb(-k), ROUND_HALF_UP):,}"


def many(k, word):
    return f"{k} {word}" if k == 1 else f"{k or 'no'} {word}s"


def main():
    R, L, BC = load("wasl_results.json"), load("line.json"), load("business_case.json")
    D, H = R["design"], R["design"]["history"]
    P = D["pilot"]
    t5 = next(t for t in R["budgets"] if t["budget_egp"] == 5_000_000)
    d5, s5 = D["tiers"]["5000000"], D["stress"]["5000000"]
    soc = next(t for t in BC["tiers"] if t["budget_egp"] == 5_000_000)["wasl_file"]
    a0, a1 = R["baseline"]["access_15m_pct"], t5["access_15m_pct"]
    line = d5["lines"][0]
    load08 = line["loads"]["08:00"]
    will = {w["share"]: w["plans"]["5000000"] for w in D["willing"]}
    narges = next(x for x in L["stations"] if x["slug"] == "narges")
    rows = "\n".join(
        f"| {t['budget_egp'] / 1e6:g}M | **+{n(t['wasl_unlocked_riders'])}** | +{n(t['naive_unlocked_riders'])} | +{n(D['tiers'][str(t['budget_egp'])]['best_old']['riders'])} | "
        f"{many(sum(x['vans'] for x in D['tiers'][str(t['budget_egp'])]['lines']), 'van')}, {many(D['tiers'][str(t['budget_egp'])]['docks'], 'dock')} | "
        f"{n(D['tiers'][str(t['budget_egp'])]['fares_cover_pct'])}% | {n(D['stress'][str(t['budget_egp'])]['new_p5'])} to {n(D['stress'][str(t['budget_egp'])]['new_p95'])} |"
        for t in R["budgets"])
    stations = "\n".join(f"| {k} | {x['name']} | +{n(x['riders'])} | {n(x['commuters'])} | {many(x['vans'], 'van')}, {many(x['docks'], 'dock')} |"
                         for k, x in enumerate(L["stations"], 1))
    text = f"""# WASL at the gala: the numbers and what they mean

Written by `scripts/24_gala_notes.py` from the published results. Do not edit by hand.
Everything is **modelled**. Nobody has published ridership for Narges station.

## The plan

For **EGP 5M**, Narges gets one shuttle loop and {D['tiers']['5000000']['docks']} scooter dock: **+{n(t5['wasl_unlocked_riders'])} riders a day** on top of {n(R['baseline']['riders'])}.

* Loop: {line['vans']} accessible vans, {len(line['stops'])} stops, {n(line['loop_km'], 1)} km, one van every {n(line['every_min'])} minutes all day. On its own it brings +{n(d5['lines_only_riders'])}.
* Dock: {d5['scooters']} scooters and {n(d5['lane_m'] / 1000, 1)} km of protected lane, for homes the loop cannot reach.
* Cost: EGP {n(d5['capital_egp'] / 1e6, 1)}M to build and EGP {n(d5['running_egp_year'] / 1e6, 1)}M a year to run. The EGP 5M covers building and the first year.
* New train fares: EGP {n(d5['fares_egp_year'] / 1e6, 1)}M a year, {n(d5['fares_cover_pct'])}% of the running cost. **It does not pay for itself.** It needs a yearly feeder budget.
* Over ten years, society gets about EGP {n(soc['social_view']['bcr'], 1)} back per pound, counting car costs and CO₂.

| Reach the station in 15 minutes | Today | With the plan |
|---|---:|---:|
| Commuters, 08:00 | {n(a0['std_08'], 1)}% | {n(a1['std_08'], 1)}% |
| Commuters, 13:30 heat | {n(a0['std_13'], 1)}% | {n(a1['std_13'], 1)}% |
| Women after dark, 19:30 | {n(a0['fem_19'], 1)}% | {n(a1['fem_19'], 1)}% |
| Wheelchair users, 13:30 | {n(a0['whl_13'], 1)}% | {n(a1['whl_13'], 1)}% |

## Every budget

"One by one" buys the best single projects from our first site list. "Best of the first list" is the best mix that list allows.
All three follow the same rules and pay every cost. The last column holds 9 of 10 test worlds.

| Budget | Designed network | One by one | Best of the first list | Buys | Fares cover | Range |
|---|---:|---:|---:|---|---:|---:|
{rows}

## Why the number changed

| | Riders a day |
|---|---:|
| The plan we submitted on 6 December | +{n(H['submitted'])} |
| The same plan once vans have seats and a timetable | +{n(H['seats_and_waiting'])} |
| And once vans keep to legal, public streets | +{n(H['legal_streets'])} |
| Redesigned under those rules | **+{n(H['redesigned'])}** |

The first correction is Yassin's audit (`docs/WFEO.md`). It worked from a rebuilt map; these numbers use the original data.
The other corrections are listed in `docs/DESIGN_RULES.md`.

## How sure are we

* In {D['n_worlds']} worlds where every behaviour number is up to 25% wrong, the plan adds {n(s5['new_p5'])} to {n(s5['new_p95'])} riders in 9 of 10. It beats the
  best of the first list in {n(s5['beats_best_old_pct'])}% of them.
* If only 18% of people would use a scooter: +{n(will[0.18]['new'])}. If 60% would: +{n(will[0.6]['new'])}. The loop does not depend on it.
* The vans are nearly full in the morning: {n(load08['requested'])} people want {n(load08['seats'])} seats in the two peak hours.
* The whole loop and every stop were checked on satellite images. Nobody has checked them on site.

## The pilot

{P['vans']} vans{' at peak hours' if P['peak_only'] else ''}, {P['stops']} stops, the same {n(P['loop_km'], 1)} km loop, {P['months']} months, about EGP {n(P['three_months_egp'] / 1e3)}k. Forecast +{n(P['riders'])} riders a day.
**Go** at {n(P['go_riders'])} new riders a day (half the forecast). Below that, correct the model with the counts first.

## The whole line

The same EGP 5M, designed the same way at {len(L['stations'])} of 22 stations. A ranking of where to look next, not a plan.

| | Station | New riders a day | Commuters nearby | Buys |
|---|---|---:|---:|---|
{stations}

Narges reads +{n(narges['riders'])} here, not +{n(t5['wasl_unlocked_riders'])}: in this table a home belongs to its nearest station, so a few of its homes go to its neighbours.
Nobody has checked these sites. Most station entrances are assumed, and Metro line 3 near Cairo Stadium is not counted.

## Hard questions

* **Who pays every year?** A feeder budget. The full cost is about EGP {n(d5['egp_per_new_trip'])} per new trip; the rider's fare covers EGP 10 of it.
* **Why not scooters?** With every cost on the bill, vans win, and a wheelchair user can board one. If a company brought its own
  {d5['operator']['scooters']} scooters, the best plan would have {d5['operator']['docks']} docks and reach +{n(d5['operator']['riders'])}.
* **Is 1,179 riders a day real?** It is the model's estimate for homes within 1.5 km. We have no count to compare it with.
* **What could still be wrong?** How many people switch to rail, the one-way map, traffic at the station, and kerb space at the stops.
* **The crossing and green lane in the 3D view?** A concept drawing. They are not in this plan.
* **How accurate is the 3D station?** Fitted to dashcam frames. On two frames it never saw, named points were off by about 0.45% of the
  image width and outlines by 1.8% on average (worst 4.9%). Real heights could be off by 15% or more. It is not a survey.
"""
    (REPO / "docs" / "GALA.md").write_text(text, encoding="utf-8")
    print("docs/GALA.md", len(text), "characters;", f"Narges is number {1 + [x['slug'] for x in L['stations']].index('narges')} of {len(L['stations'])}, top {L['stations'][0]['riders'] / narges['riders']:.2f}x")


if __name__ == "__main__":
    main()
