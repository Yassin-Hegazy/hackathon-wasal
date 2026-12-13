"""Test the selected EGP 5M plan against alternate scooter uptake and compare
old and revised picks under the same assumptions. No new optimization here.
"""
from pathlib import Path
import json
import runpy
from dataclasses import replace

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web/data"


def main():
    loader = runpy.run_path(str(ROOT / "scripts/16_replay_narges.py"))
    from wasl.demand import evaluate, assign_buildings
    from wasl.graph import CostModel
    from wasl.metrics import bundle_metrics
    from wasl.params import Params
    from wasl.business import SharedConnectorCosts

    net, buildings, options, old = loader["replay"]()
    new = json.loads((DATA / "narges_replay.json").read_text())
    head = lambda results: next(t for t in results["budgets"] if t["budget_egp"] == 5_000_000)
    if new["meta"]["source_timestamp"] != old["meta"]["generated_at"]:
        raise ValueError("Mixed data vintages")
    assignment = assign_buildings(net, buildings)
    p = Params(scooter_willing=.35)
    old_plan = head(old)["wasl_selected"]
    new_plan = head(new)["wasl_selected"]

    def score(params, ids):
        model = CostModel(net, params, options)
        if model.snap_failures:
            raise ValueError(model.snap_failures)
        result = evaluate(model, assignment, ids)
        chosen = [c for c in options if c["id"] in ids]
        cost = sum(c["cost_egp"] for c in chosen) - sum(SharedConnectorCosts(chosen).savings(ids).values())
        metrics = bundle_metrics(result.unlocked, result.unlocked_by_persona["choice"], cost, params, chosen)
        payback = metrics["payback_months"]
        return dict(added_riders=round(result.unlocked, 2), annual_fares=round(12*metrics["monthly_fare_revenue_egp"]),
                    annual_expenses=round(metrics["annual_expenses_egp"]),
                    discounted_months=round(payback, 1) if payback is not None else None,
                    access_wheelchair_pct=round(result.access_15m_pct["whl_13"], 3))

    out = dict(scope="Narges map reconstruction. Fixed plans, no reoptimization.",
               original_ids=old_plan, revised_ids=new_plan,
               by_scooter_share={str(share): dict(original=score(replace(p, scooter_willing=share), old_plan),
                                                  revised=score(replace(p, scooter_willing=share), new_plan))
                                 for share in (0, .18, .35, .6)},
               inferred_gaps_blocked=score(replace(p, sidewalk_block={"wheelchair": ("fragmented_ramps", "stairs_blocked")}), []),
               inferred_gaps_penalized=score(p, []),
               ev01_by_dwell_seconds={str(d): score(replace(p, shuttle_dwell_min=d/60), ["EV-01"])
                                      for d in (10, 20, 30)})
    (DATA / "wfeo_checks.json").write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
