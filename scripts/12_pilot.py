"""The pilot: one accessible EV shuttle loop (EV-01), run for three months and measured.

Why EV-01: it is the best single fix at EGP 2M at every scooter-uptake share we tried
(docs/SCOOTER_WILLINGNESS.md), so the pilot doesn't rest on the number nobody has
measured for Cairo. It serves wheelchair users and women after dark, whom the scooter
docks don't.

Writes web/data/pilot.json.

    python scripts/12_pilot.py
"""

import importlib.util
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wasl.demand import assign_buildings  # noqa: E402
from wasl.graph import CostModel  # noqa: E402
from wasl.metrics import bundle_metrics  # noqa: E402
from wasl.optimizer import Optimizer  # noqa: E402
from wasl.params import REAL_SCOOTER_WILLING, Params  # noqa: E402

PILOT = "EV-01"
GO_SHARE = 0.5          # go on if the shuttle carries at least half the modelled riders


def main():
    spec = importlib.util.spec_from_file_location("run03", REPO / "scripts" / "03_run_optimization.py")
    run03 = importlib.util.module_from_spec(spec); spec.loader.exec_module(run03)
    p = Params(budget_tiers=run03.REAL_TIERS, headline_budget=run03.REAL_HEADLINE,
               scooter_willing=REAL_SCOOTER_WILLING)
    net, buildings, candidates, _ = run03.load_inputs(REPO / "data" / "processed", p, True)
    opt = Optimizer(CostModel(net, p, candidates), assign_buildings(net, buildings, p), candidates, p)
    c = next(x for x in candidates if x["id"] == PILOT)
    s, base = opt.score({PILOT}), opt.score(())
    cost = opt.bundle_cost({PILOT})
    running = float(c.get("first_year_service_egp") or 0)
    m = bundle_metrics(s.unlocked, s.unlocked_by_persona["choice"], cost, p)
    fares_year = 12 * m["monthly_fare_revenue_egp"]

    sens = json.loads((REPO / "web" / "data" / "scooter_willingness.json").read_text(encoding="utf-8"))
    same_everywhere = all(PILOT in next(t for t in sc["tiers"] if t["budget_egp"] == 2_000_000)["selected"]
                          for sc in sens["scenarios"])
    out = dict(
        id=PILOT, title=c["title"], target_funder=c.get("target_funder"),
        site_checked=bool(c.get("site_checked")), audit_evidence=c.get("audit_evidence"),
        cost_first_year_egp=round(cost), build_egp=round(cost - running), running_egp_year=round(running),
        added_riders=round(s.unlocked, 1),
        added_by_persona={k: round(v, 1) for k, v in s.unlocked_by_persona.items()},
        access_15m_pct=dict(today={k: round(v, 1) for k, v in base.access_15m_pct.items()},
                            pilot={k: round(v, 1) for k, v in s.access_15m_pct.items()}),
        new_fares_egp_year=round(fares_year), fares_cover_running=fares_year >= running,
        cars_removed_day=round(m["cars_removed_day"], 1), co2_tons_year=round(m["co2_tons_year"], 1),
        egp_per_rider=round(cost / s.unlocked) if s.unlocked else None,
        best_at_2m_for_every_scooter_share=same_everywhere,
        go_rule=dict(months=3, min_daily_riders=round(GO_SHARE * s.unlocked),
                     text=f"Count boardings for three months. At {round(GO_SHARE * s.unlocked)}+ new riders a day "
                          f"(half the modelled {round(s.unlocked)}), build the rest of the plan; below that, "
                          "re-fit the model to what was counted before spending more."),
        measure=["daily boardings at each of the loop's stops, by hour",
                 "wheelchair and walker boardings", "women boarding after 18:00",
                 "a 10-question exit survey: where from, what they did before, why"])
    (REPO / "web" / "data" / "pilot.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k not in ("audit_evidence",)}, indent=1))


if __name__ == "__main__":
    main()
