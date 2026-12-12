"""The fare lever next to the street fixes, at Narges station.

The monorail's best-known barrier is its fare. WASL doesn't change the fare, so this
script puts the two levers side by side with a published fare elasticity:

    riders(fare) = riders(today's fare) x (fare / today's fare) ** elasticity

Elasticities (ASSUMED, from Paulley et al. 2006, "The demand for public transport",
Transport Policy 13(4); TRL593): metro about -0.3 in the short run, up to about -0.6
in the long run. They apply to the riders around this one station only; a real fare
cut applies to the whole line, so its lost revenue is far bigger than shown here.

Reads web/data/wasl_results.json, writes web/data/fare_lever.json and docs/FARE_LEVER.md.

    python scripts/10_fare_lever.py
"""

import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wasl.params import Params  # noqa: E402

WEB = REPO / "web" / "data"
ELASTICITIES = {"short_run": -0.3, "long_run": -0.6}
FARE_CUTS = (0.25, 0.5)


def main():
    R = json.loads((WEB / "wasl_results.json").read_text(encoding="utf-8"))
    m = Params().metrics
    fare, trips, days = m["fare_egp_per_trip"], m["trips_per_rider_per_day"], m["working_days_per_year"]
    year = lambda riders, f: riders * trips * f * days          # fare money a year
    base = R["baseline"]["riders"]
    hl = next(b for b in R["budgets"] if b["budget_egp"] == R["meta"]["headline_budget_egp"])
    wasl = hl["wasl_unlocked_riders"]

    rows = []
    for name, e in ELASTICITIES.items():
        for cut in FARE_CUTS:
            k = (1 - cut) ** e
            new_fare = fare * (1 - cut)
            added = base * (k - 1)
            lost = year(base, fare) - year(base * k, new_fare)            # a year, this station only
            both = (base + wasl) * k - base
            rows.append(dict(
                elasticity=name, elasticity_value=e, fare_cut_pct=round(100 * cut),
                fare_egp=new_fare, riders_factor=round(k, 3),
                fare_cut_alone_added_riders=round(added, 1),
                fare_cut_alone_lost_revenue_egp_year=round(lost),
                lost_revenue_per_added_rider_egp_year=round(lost / added) if added > 0 else None,
                wasl_plus_fare_cut_added_riders=round(both, 1),
                stacking_bonus_riders=round(both - wasl - added, 1)))

    out = dict(
        note="Fare cut vs WASL street fixes at Narges. Elasticities ASSUMED (Paulley et al. 2006: "
             "metro about -0.3 short run, -0.6 long run). Station-area riders only: a real fare cut "
             "applies to the whole line, so its lost revenue is far larger.",
        fare_egp_today=fare, baseline_riders=round(base, 1),
        headline_budget_egp=hl["budget_egp"], wasl_selected=hl["wasl_selected"],
        wasl_added_riders=round(wasl, 1), wasl_cost_egp=round(hl["wasl_cost_egp"]),
        wasl_added_fare_revenue_egp_year=round(year(wasl, fare)),
        scenarios=rows)
    (WEB / "fare_lever.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    lines = [
        "# The fare lever next to WASL (Narges station)",
        "",
        f"Generated from `web/data/wasl_results.json` ({R['meta']['generated_at']}) by `scripts/10_fare_lever.py`.",
        "",
        "The monorail's best-known barrier is its fare. WASL does not change the fare. This puts the two levers "
        "side by side, using published fare elasticities (ASSUMED: Paulley et al. 2006, *Transport Policy* 13(4): "
        "metro about -0.3 in the short run, about -0.6 in the long run).",
        "",
        f"Today: about **{base:,.0f}** daily riders around Narges at **EGP {fare:g}** a trip (half the cheapest "
        f"ticket, the subscription price). WASL at EGP {hl['budget_egp'] / 1e6:g}M ({', '.join(hl['wasl_selected'])}) "
        f"adds **{wasl:,.0f}** riders for a first-year budget of EGP {hl['wasl_cost_egp'] / 1e6:.2f}M, and those riders bring "
        f"**EGP {year(wasl, fare) / 1e6:.2f}M** of fares a year.",
        "",
        "| Elasticity | Fare cut | Riders added by the cut alone | Fares lost a year (this station only) | "
        "Lost fares per added rider, a year | WASL + the cut, riders added |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['elasticity_value']} | {r['fare_cut_pct']}% (EGP {r['fare_egp']:g}) | "
                     f"{r['fare_cut_alone_added_riders']:,.0f} | EGP {r['fare_cut_alone_lost_revenue_egp_year']:,} | "
                     f"EGP {r['lost_revenue_per_added_rider_egp_year']:,} | {r['wasl_plus_fare_cut_added_riders']:,.0f} |")
    lines += [
        "",
        "**How to read it.** A fare cut adds riders but costs fares every year, and on the real line it costs them "
        "at every station, not just this one. WASL's fixes are paid once and bring fares in. The two stack: the "
        "riders WASL brings within reach also respond to a cheaper fare.",
        "",
        "**Limits.** The elasticities come from UK and European studies, not Cairo. A fare cut also draws riders "
        "from further away than our 1-2 km catchment, which this per-station view doesn't count.",
    ]
    (REPO / "docs" / "FARE_LEVER.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "scenarios"}, indent=1))
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
