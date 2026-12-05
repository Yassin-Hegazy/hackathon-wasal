"""Write the business case (web/data/business_case.json + docs/BUSINESS_CASE.md) from the engine's results.

    python scripts/05_business_case.py                       # web/data/wasl_results.json
    python scripts/05_business_case.py --results web/data/wasl_results_synthetic.json

Reads Contract B, prices every approved fix bottom-up (src/wasl/business.py), and runs a 10-year cost-benefit
analysis for WASL's and naive's bundle in every budget tier, with recipe costs and with the file's cost_egp side
by side. When the results are synthetic, every output says so.
"""

import argparse
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wasl import business as B                     # noqa: E402
from wasl.params import Params                     # noqa: E402


def tier_bundle(tier: dict, side: str, cats: dict) -> B.Bundle:
    ids = tier[f"{side}_selected"]
    return B.Bundle(ids=ids, cost_egp=tier[f"{side}_cost_egp"], riders=tier[f"{side}_unlocked_riders"],
                    choice_riders=tier[f"{side}_unlocked_by_persona"]["choice"], categories=[cats[i] for i in ids])


def sensitivity(bundle, candidates, m) -> dict:
    """Social NPV / BCR when unit prices, discount rate, VSL multiple move to their low / high ends."""
    out = {}
    saved_uc, saved_rate = dict(B.UNIT_COSTS), B.REAL_DISCOUNT
    try:
        for level, col in (("unit_costs_low", 0), ("unit_costs_high", 2)):
            B.UNIT_COSTS.update({k: (v[col], v[col], v[col], v[3], v[4]) for k, v in saved_uc.items()})
            c = B.bundle_case(bundle, candidates, m)
            out[level] = dict(capex=c["capex"], social_bcr=c["social_view"]["bcr"],
                              operator_payback_years=c["operator_view"]["payback_years"])
            B.UNIT_COSTS.clear(); B.UNIT_COSTS.update(saved_uc)
        # the brief's +/-25% robustness: every unit price, then the rider estimate
        for f in (0.75, 1.25):
            B.UNIT_COSTS.update({k: (v[0] * f, v[1] * f, v[2] * f, v[3], v[4]) for k, v in saved_uc.items()})
            c = B.bundle_case(bundle, candidates, m)
            out[f"capex_{'+' if f > 1 else '-'}25pct"] = dict(capex=c["capex"], social_bcr=c["social_view"]["bcr"],
                                                               operator_payback_years=c["operator_view"]["payback_years"])
            B.UNIT_COSTS.clear(); B.UNIT_COSTS.update(saved_uc)
        for f in (0.75, 1.25):
            bf = B.Bundle(ids=bundle.ids, cost_egp=bundle.cost_egp, riders=bundle.riders * f,
                          choice_riders=bundle.choice_riders * f, categories=bundle.categories)
            c = B.bundle_case(bf, candidates, m)
            out[f"riders_{'+' if f > 1 else '-'}25pct"] = dict(social_bcr=c["social_view"]["bcr"],
                                                                operator_payback_years=c["operator_view"]["payback_years"])
        for f_c, f_r in ((1.25, 0.75),):
            B.UNIT_COSTS.update({k: (v[0] * f_c, v[1] * f_c, v[2] * f_c, v[3], v[4]) for k, v in saved_uc.items()})
            bf = B.Bundle(ids=bundle.ids, cost_egp=bundle.cost_egp, riders=bundle.riders * f_r,
                          choice_riders=bundle.choice_riders * f_r, categories=bundle.categories)
            c = B.bundle_case(bf, candidates, m)
            out["worst_case_capex+25_riders-25"] = dict(capex=c["capex"], social_bcr=c["social_view"]["bcr"],
                                                         operator_payback_years=c["operator_view"]["payback_years"])
            B.UNIT_COSTS.clear(); B.UNIT_COSTS.update(saved_uc)
        for rate in (0.06, 0.14):
            B.REAL_DISCOUNT = rate
            c = B.bundle_case(bundle, candidates, m)
            out[f"discount_{int(rate * 100)}pct"] = dict(social_npv=c["social_view"]["npv"],
                                                          social_bcr=c["social_view"]["bcr"])
        B.REAL_DISCOUNT = saved_rate
    finally:
        B.UNIT_COSTS.clear(); B.UNIT_COSTS.update(saved_uc)
        B.REAL_DISCOUNT = saved_rate
    return out


def fmt(x):
    return "–" if x is None else f"{x:,.0f}" if abs(x) >= 100 else f"{x:,.2f}"


def write_md(res: dict, path: Path) -> None:
    h = res["headline"]
    w = h["wasl_recipe"]
    L = []
    if res["synthetic"]:
        L += ["> **SYNTHETIC ENGINE OUTPUT.** Riders come from the 30-building synthetic Narges, not the real one. "
              "The unit prices and method are real; rerun this script once `wasl_results.json` is from real data.", ""]
    L += [f"# WASL business case (budget tier EGP {h['budget_egp']:,})", "",
          f"Generated from `{res['source']}`. Method and every number's source: `src/wasl/business.py`.", "",
          "## 1. What the fixes really cost (bottom-up)", "",
          "| Fix | In the candidates file | Recipe low | **Recipe base** | Recipe high | Base / file |",
          "|---|---:|---:|---:|---:|---:|"]
    for r in res["cost_check"]:
        if r.get("recipe_base") is None:
            continue
        L.append(f"| {r['id']} ({r['category']}) | {fmt(r['cost_egp'])} | {fmt(r['recipe_low'])} | "
                 f"**{fmt(r['recipe_base'])}** | {fmt(r['recipe_high'])} | {r['ratio_recipe_to_file']}x |")
    L += ["", "Recipes (bill of quantities per fix):", ""]
    for (cat, sub), r in B.RECIPES.items():
        L.append(f"- **{cat} / {sub}**: {r['spec']}.")
    L += ["", "## 2. Ten-year cost-benefit, WASL bundle vs naive", "",
          f"Real discount rate {B.REAL_DISCOUNT:.0%}, life {B.LIFE_YEARS} years, upkeep per year "
          f"{', '.join(f'{k} {v:.0%}' for k, v in B.OM_SHARE.items())} of capital.", "",
          "| | WASL (recipe costs) | Naive (recipe costs) | WASL (file costs) |", "|---|---:|---:|---:|"]
    n, wf = h["naive_recipe"], h["wasl_file"]
    rows = [("Fixes", lambda c: " + ".join(c["ids"])), ("Capital cost (EGP)", lambda c: fmt(c["capex"])),
            ("Upkeep / year", lambda c: fmt(c["om_per_year"])), ("Unlocked daily riders", lambda c: fmt(c["riders"])),
            ("Fare money / year (operator)", lambda c: fmt(c["benefits_per_year"]["fare"])),
            ("Car costs avoided / year (riders)", lambda c: fmt(c["benefits_per_year"]["car_costs_avoided"])),
            ("CO2 avoided (t / year)", lambda c: fmt(c["co2_t_per_year"])),
            ("CO2 value / year (society)", lambda c: fmt(c["benefits_per_year"]["co2_value"])),
            ("of which car switchers' fares (transfer, counted once)",
             lambda c: fmt(c["benefits_per_year"]["fare_from_car_switchers"])),
            ("Social benefit / year", lambda c: fmt(c["benefits_per_year"]["social_total"])),
            ("Operator payback (years, discounted)", lambda c: fmt(c["operator_view"]["payback_years"])),
            ("Operator NPV", lambda c: fmt(c["operator_view"]["npv"])),
            ("Social benefit-cost ratio", lambda c: fmt(c["social_view"]["bcr"])),
            ("Social NPV", lambda c: fmt(c["social_view"]["npv"])),
            ("EGP per unlocked daily rider", lambda c: fmt(c["egp_per_daily_rider"]))]
    for name, f in rows:
        L.append(f"| {name} | {f(w)} | {f(n)} | {f(wf)} |")
    L += ["", f"For scale: the two monorail lines cost about EGP {w['monorail_egp_per_daily_rider']:,} per design "
              f"daily rider (USD 4.5 bn / 600,000 riders). WASL's bundle costs EGP {fmt(w['egp_per_daily_rider'])} per "
              "rider it adds.", "",
          "## 3. Safety, as a break-even", "",
          f"Value of a statistical life (iRAP: 70 x GDP per capita) = EGP {w['safety_break_even']['vsl_egp']:,}. "
          f"The WASL bundle pays for itself on safety alone if it prevents **{w['safety_break_even']['deaths_per_year']} "
          f"deaths a year** (one every {fmt(1 / w['safety_break_even']['deaths_per_year'])} years) or "
          f"**{w['safety_break_even']['serious_injuries_per_year']} serious injuries a year**. The engine counts "
          "jaywalking exposure, not crashes, so this is a threshold for a road-safety authority to judge, not a claim.",
          "", "## 4. Sensitivity (WASL bundle)", "", "| Case | Result |", "|---|---|"]
    for k, v in h["wasl_sensitivity"].items():
        L.append(f"| {k} | {', '.join(f'{a} {fmt(b)}' for a, b in v.items())} |")
    L += ["", "## 5. Who pays", ""]
    for k, v in B.BUYERS.items():
        L.append(f"- **{k}**: {v}")
    L += ["", "## 6. Sources and assumptions", ""]
    for k, v in B.FACTS.items():
        L.append(f"- `{k}` = {v['value']:,}: {v['source']}")
    L.append("- Unit prices: see `UNIT_COSTS` in `src/wasl/business.py`; the ones marked PLANNING ESTIMATE need a "
             "local contractor quote before any tender.")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(REPO / "web" / "data" / "wasl_results.json"))
    ap.add_argument("--out", default=str(REPO / "web" / "data" / "business_case.json"))
    ap.add_argument("--md", default=str(REPO / "docs" / "BUSINESS_CASE.md"))
    a = ap.parse_args(argv)
    d = json.load(open(a.results, encoding="utf-8"))
    cands = d["candidates"]
    cats = {c["id"]: c["category"] for c in cands}
    m = Params().metrics
    tiers = []
    for t in d["budgets"]:
        row = dict(budget_egp=t["budget_egp"])
        for side in ("wasl", "naive"):
            if t[f"{side}_selected"]:
                bd = tier_bundle(t, side, cats)
                row[f"{side}_recipe"] = B.bundle_case(bd, cands, m, use_recipe=True)
                row[f"{side}_file"] = B.bundle_case(bd, cands, m, use_recipe=False)
        tiers.append(row)
    hb = d["meta"].get("headline_budget_egp", 750000)
    head = next(r for r in tiers if r["budget_egp"] == hb)
    head["wasl_sensitivity"] = sensitivity(tier_bundle(next(t for t in d["budgets"] if t["budget_egp"] == hb),
                                                       "wasl", cats), cands, m)
    res = dict(source=Path(a.results).name, synthetic=bool(d["meta"].get("synthetic")),
               facts=B.FACTS, unit_costs={k: dict(low=v[0], base=v[1], high=v[2], unit=v[3], source=v[4])
                                          for k, v in B.UNIT_COSTS.items()},
               cost_check=B.cost_check(cands), headline=head, tiers=tiers)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    write_md(res, Path(a.md))
    w = head["wasl_recipe"]
    print(f"headline {hb:,}: capex {w['capex']:,} (file {head['wasl_file']['capex']:,}), operator payback "
          f"{w['operator_view']['payback_years']} y, social BCR {w['social_view']['bcr']}, "
          f"break-even {w['safety_break_even']['deaths_per_year']} deaths/yr -> {a.out}, {a.md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
