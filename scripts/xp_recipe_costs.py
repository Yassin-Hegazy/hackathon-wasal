"""Experiment: does WASL's pick change when fixes cost what they really cost?

Builds the synthetic test city, replaces every approved candidate's cost_egp with its bottom-up recipe cost
(src/wasl/business.py, base prices), rescales the budget tiers to match, and reruns the optimizer through
scripts/03_run_optimization.py. Writes docs/xp_recipe_costs.json (Contract B) and prints WASL vs one-at-a-time per
tier. Synthetic city: this tests the method's sensitivity to prices, not Narges.

    .venv/Scripts/python scripts/xp_recipe_costs.py
"""

import functools
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from wasl import business as B                  # noqa: E402
from wasl.params import Params                  # noqa: E402
from wasl.synthetic import build_city, write_contract_files   # noqa: E402

TIERS = (1_000_000, 2_500_000, 4_000_000, 5_000_000, 7_000_000, 10_000_000)
HEADLINE = 5_000_000

spec = importlib.util.spec_from_file_location("run03", REPO / "scripts" / "03_run_optimization.py")
run03 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run03)
run03.Params = functools.partial(Params, budget_tiers=TIERS, headline_budget=HEADLINE)

with tempfile.TemporaryDirectory() as td:
    d = Path(td)
    write_contract_files(build_city(), d)
    cf = json.loads((d / "audited_candidates.json").read_text())
    for c in cf["candidates"]:
        rc = B.recipe_cost(c["category"], c.get("subtype"))
        if rc and c.get("audit_pass"):
            c["cost_egp_file"] = c["cost_egp"]
            c["cost_egp"] = round(rc["total"], -3)
    (d / "audited_candidates.json").write_text(json.dumps(cf))
    out = REPO / "docs" / "xp_recipe_costs.json"
    run03.main(["--data-dir", str(d), "--out", str(out), "--streets-out", str(d / "streets.geojson"),
                "--draws", "20", "--cost-draws", "300"])

R = json.loads(out.read_text())
print("\ncosts:", {c["id"]: c["cost_egp"] for c in R["candidates"] if c.get("audit_pass")})
print(f"{'tier':>12} {'WASL':<28} {'riders':>7} {'one-at-a-time':<28} {'riders':>7} {'vs':>6}")
for t in R["budgets"]:
    print(f"{t['budget_egp']:>12,} {'+'.join(t['wasl_selected']) or '-':<28} {t['wasl_unlocked_riders']:>7} "
          f"{'+'.join(t['naive_selected']) or '-':<28} {t['naive_unlocked_riders']:>7} {t['vs_naive_pct'] or 0:>6.1f}")
