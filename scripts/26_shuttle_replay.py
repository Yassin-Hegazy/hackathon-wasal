"""Reconstruct demand by stop and evaluate a fixed fleet against paired rider queues."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
WEB = ROOT / "web" / "data"


def trace(results, data):
    from wasl.demand import assign_buildings, evaluate
    from wasl.graph import CostModel
    spec = importlib.util.spec_from_file_location("network", ROOT / "scripts/20_network_design.py")
    design = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(design)
    p = design.params()
    run = design.load_run03()
    net, buildings, _, _ = run.load_inputs(data, p)
    a = assign_buildings(net, buildings, p)
    chosen = {k for b in results["budgets"] for k in b["wasl_selected"]}
    cm = CostModel(net, p, [c for c in results["candidates"] if c["id"] in chosen])
    if cm.snap_failures:
        raise ValueError(cm.snap_failures)
    tiers = {}
    for b in results["budgets"]:
        key = str(b["budget_egp"])
        lines = results["design"]["tiers"][key]["lines"]
        requests = {}
        result = evaluate(cm, a, b["wasl_selected"], stop_requests=requests)
        if not math.isclose(result.unlocked, b["wasl_unlocked_riders"], abs_tol=.1):
            raise ValueError(f"Plan mismatch at {key}: {result.unlocked} vs {b['wasl_unlocked_riders']}")
        tiers[key] = []
        for line in lines:
            cid = line["id"]
            service = cm.services[cid]
            for hour, amounts in requests[cid].items():
                expected = line["loads"][hour]["requested"]
                if not math.isclose(amounts.sum(), expected, abs_tol=.001):
                    raise ValueError(f"Stop demand mismatch at {key} {cid} {hour}: {amounts.sum()} vs {expected}")
            tiers[key].append(dict(id=cid, vans=line["vans"], cycle=service.cycle_min,
                                   offsets=[service.minutes[0] - m for m in service.minutes],
                                   requests={t: v.tolist() for t, v in requests[cid].items()}))
            print(key, cid, requests[cid]["08:00"].round(2), flush=True)
    return dict(generated_at=results["meta"]["generated_at"], seats=p.shuttle_seats,
                hours=p.shuttle_hours, tiers=tiers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/processed")
    parser.add_argument("--reuse", action="store_true", help="Use the checked-in boarding input")
    args = parser.parse_args()
    results = json.loads((WEB / "wasl_results.json").read_text(encoding="utf8"))
    cache = ROOT / "docs/shuttle_inputs.json"
    if args.reuse:
        frozen = json.loads(cache.read_text())
        if frozen["generated_at"] != results["meta"]["generated_at"]:
            raise ValueError("Rebuild the boarding input for this plan first")
    else:
        frozen = trace(results, args.data)
        cache.write_text(json.dumps(frozen, indent=2, allow_nan=False) + "\n")
    from wasl.queues import experiment
    minutes = frozen["hours"]["08:00"] * 60
    options = dict(train=150, test=1000, seed=74136)
    report = dict(generated_at=frozen["generated_at"], seats=frozen["seats"],
                  minutes=minutes, tiers={}, **options)
    computed = {}
    for key, lines in frozen["tiers"].items():
        report["tiers"][key] = {}
        for line in lines:
            signature = json.dumps({k: v for k, v in line.items() if k != "id"})
            if signature not in computed:
                computed[signature] = experiment(line, frozen["seats"], minutes, **options)
            data = computed[signature]
            report["tiers"][key][line["id"]] = data
            print(key, line["id"], data["cap"], data["age"], flush=True)
            for case, value in data["scenarios"].items():
                print(case, [[round(value[policy][k], 2) for k in
                              ("worst_pct", "over10_pct", "boarded_mean")]
                             for policy in ("ordinary", "protected")], flush=True)
    (WEB / "shuttle_replay.json").write_text(json.dumps(report, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
