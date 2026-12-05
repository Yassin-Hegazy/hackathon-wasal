"""Who earns the riders? Exact Shapley credit per fix, and pairwise overlap.

For each budget tier whose WASL bundle has at most --max-n fixes, every subset of the
bundle is scored with the same engine as 03 (same network, demand and cost model), so
the Shapley value of each fix is exact, not sampled:

    phi_i = sum over T in S \\ {i} of |T|! (n - |T| - 1)! / n! * (v(T + i) - v(T))

v = new daily riders the subset unlocks over today. The Shapley values add up to the
bundle's riders exactly. The pair table is v(a + b) - v(a) - v(b): positive means the
two fixes reinforce each other (1 + 1 > 2), negative means they compete for the same
homes, which is what one-at-a-time ranking cannot see.

Reads the bundles from web/data/wasl_results.json (run 03 first) and writes
web/data/attribution.json for the app.

    .venv/Scripts/python.exe scripts/09_attribution.py
"""
from __future__ import annotations

import argparse
import importlib.util
from itertools import combinations
from math import factorial
import json
from pathlib import Path
import sys
import time

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wasl.demand import assign_buildings                        # noqa: E402
from wasl.graph import CostModel                                 # noqa: E402
from wasl.optimizer import Optimizer                             # noqa: E402
from wasl.params import Params                                   # noqa: E402

_spec = importlib.util.spec_from_file_location("run03", REPO / "scripts" / "03_run_optimization.py")
run03 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run03)


def shapley(v, items: list) -> dict:
    n = len(items)
    out = {}
    for i in items:
        rest = [j for j in items if j != i]
        phi = 0.0
        for k in range(n):
            w = factorial(k) * factorial(n - k - 1) / factorial(n)
            for T in combinations(rest, k):
                phi += w * (v(T + (i,)) - v(T))
        out[i] = phi
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", type=Path, default=REPO / "data" / "processed")
    ap.add_argument("--results", type=Path, default=REPO / "web" / "data" / "wasl_results.json")
    ap.add_argument("--out", type=Path, default=REPO / "web" / "data" / "attribution.json")
    ap.add_argument("--max-n", type=int, default=6, help="largest bundle to attribute exactly")
    ap.add_argument("--exact-up-to", type=float, default=5e6,
                    help="score every affordable bundle for tiers up to this budget (optimality check)")
    ap.add_argument("--max-bundles", type=int, default=40000, help="skip the exact check above this many bundles")
    args = ap.parse_args(argv)

    t0 = time.perf_counter()
    R = json.loads(args.results.read_text(encoding="utf-8"))
    tiers = tuple(b["budget_egp"] for b in R["budgets"])
    p = Params(budget_tiers=tiers, headline_budget=R["meta"].get("headline_budget_egp") or tiers[len(tiers) // 2],
               scooter_willing=R["meta"].get("scooter_willing", 1.0))
    modular = bool(R["meta"].get("modular"))           # 03 --showcase: sections + shared connectors
    try:
        net, buildings, candidates, _ = run03.load_inputs(args.data_dir, p, modular)
    except TypeError:                                   # older 03 without the showcase flag
        net, buildings, candidates, _ = run03.load_inputs(args.data_dir, p)
    opt = Optimizer(CostModel(net, p, candidates), assign_buildings(net, buildings, p), candidates, p)
    v = lambda ids: opt.score(ids).unlocked
    base = opt.score(())
    print(f"loaded in {time.perf_counter() - t0:.0f} s; baseline {base.riders:.1f} riders")

    out = dict(meta=dict(note="Exact Shapley credit (new daily riders) per fix of each WASL bundle, and "
                              "pairwise interaction v(a+b) - v(a) - v(b). Same engine and inputs as "
                              "wasl_results.json.", baseline_riders=round(base.riders, 1)),
               tiers=[], pairs=None)
    pool = set()
    for b in R["budgets"]:
        ids = sorted(b["wasl_selected"])
        naive = sorted(b["naive_selected"])
        pool.update(ids if len(ids) <= args.max_n else [])
        if not ids or len(ids) > args.max_n:
            continue
        phi = shapley(v, tuple(ids))
        alone = {i: v((i,)) for i in ids}
        row = dict(budget_egp=b["budget_egp"], ids=ids, joint=round(v(tuple(ids)), 1),
                   shapley={i: round(x, 1) for i, x in phi.items()},
                   alone={i: round(x, 1) for i, x in alone.items()},
                   sum_alone=round(sum(alone.values()), 1),
                   naive_ids=naive, naive_joint=round(v(tuple(naive)), 1) if naive else 0.0,
                   naive_sum_alone=round(sum(v((i,)) for i in naive), 1))
        out["tiers"].append(row)
        print(f"{b['budget_egp']:>10,}: {ids} joint {row['joint']} vs sum alone {row['sum_alone']}  "
              f"shapley {row['shapley']}")

    out["certificate"] = []
    for b in R["budgets"]:
        t = b["budget_egp"]
        if t > args.exact_up_to:
            continue
        t1 = time.perf_counter()
        bundles = opt.feasible_bundles(t, limit=args.max_bundles)
        if bundles is None:
            print(f"exact {t:>10,}: more than {args.max_bundles:,} affordable bundles, skipped")
            continue
        bundles = list(bundles)
        js = sorted((opt.J(x) for x in bundles), reverse=True)
        top = opt.best(bundles)
        wasl, naive = frozenset(b["wasl_selected"]), frozenset(b["naive_selected"])
        j_w, j_n = opt.J(wasl), opt.J(naive)
        row = dict(budget_egp=t, n_bundles=len(bundles), best=opt.sorted(top), best_J=round(opt.J(top), 1),
                   wasl_J=round(j_w, 1), wasl_is_optimal=abs(j_w - opt.J(top)) < 1e-6,
                   naive_J=round(j_n, 1), naive_rank=1 + sum(j > j_n + 1e-6 for j in js),
                   seconds=round(time.perf_counter() - t1, 1))
        out["certificate"].append(row)
        print(f"exact {t:>10,}: {len(bundles):,} bundles, best {row['best']} J {row['best_J']}, "
              f"WASL optimal: {row['wasl_is_optimal']}, naive rank {row['naive_rank']} ({row['seconds']} s)")

    ids = sorted(pool, key=lambda i: -v((i,)))
    pairs = {}
    for a, c in combinations(ids, 2):
        pairs[f"{a}|{c}"] = round(v((a, c)) - v((a,)) - v((c,)), 1)
    out["pairs"] = dict(ids=ids, alone={i: round(v((i,)), 1) for i in ids}, interaction=pairs)
    print("pairs:", pairs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(opt.cache)} bundles scored in {time.perf_counter() - t0:.0f} s; wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
