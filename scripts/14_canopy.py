"""Existing shade from trees and the monorail viaduct: does the plan hold when it is counted?

The headline model casts shade from buildings only, so a street under a tree or the viaduct counts as full sun at
13:30 (params.known_limitations). This run adds both (wasl.canopy: ESA WorldCover 2021 tree cover, OSM monorail
deck), then asks:
  1. how much more of the walking network is shaded at 13:30
  2. what that does to access and to the plan: the frozen plan scored with canopy on, every tier re-picked with
     canopy on (a shade fix is worth less where trees already shade the street)

Canopy stays off by default (Params.canopy), so every number in the video and the app is unchanged.
Writes web/data/canopy.json, web/data/canopy_1330.geojson (the extra shade, for the map) and docs/CANOPY.md.

    python scripts/14_canopy.py
"""

import dataclasses
import importlib.util
import json
from pathlib import Path
import sys
import time

import numpy as np
import shapely

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wasl.canopy import WC_FILE, canopy_shadows, tree_blocks, viaduct_lines  # noqa: E402
from wasl.demand import assign_buildings  # noqa: E402
from wasl.graph import CostModel  # noqa: E402
from wasl.optimizer import Optimizer  # noqa: E402
from wasl.params import REAL_SCOOTER_WILLING, Params  # noqa: E402
from wasl.shadows import shadows_geojson  # noqa: E402

TIERS = (1_000_000, 2_000_000, 3_000_000, 5_000_000)


def run(net, buildings, candidates, p):
    opt = Optimizer(CostModel(net, p, candidates), assign_buildings(net, buildings, p), candidates, p)
    winners, _, _ = opt.search()
    return opt, winners


def row(opt, ids):
    s = opt.score(ids)
    return dict(selected=opt.sorted(ids), riders=round(s.riders, 1), unlocked=round(s.unlocked, 1),
                std_13_access_pct=round(s.access_15m_pct["std_13"], 1),
                whl_13_access_pct=round(s.access_15m_pct["whl_13"], 1),
                std_08_access_pct=round(s.access_15m_pct["std_08"], 1))


def main():
    spec = importlib.util.spec_from_file_location("run03", REPO / "scripts" / "03_run_optimization.py")
    run03 = importlib.util.module_from_spec(spec); spec.loader.exec_module(run03)
    p0 = Params(budget_tiers=TIERS, headline_budget=5_000_000, scooter_willing=REAL_SCOOTER_WILLING)   # as the real run
    p1 = dataclasses.replace(p0, canopy=True)
    net0, buildings, candidates, _ = run03.load_inputs(REPO / "data" / "processed", p0, True)
    net1, _, _, _ = run03.load_inputs(REPO / "data" / "processed", p1, True)

    L = np.asarray(net0.length, float)
    s0, s1 = np.asarray(net0.sigma["13:30"]), np.asarray(net1.sigma["13:30"])
    gain = s1 - s0
    shade = dict(buildings_only_pct=round(100 * float((s0 * L).sum() / L.sum()), 1),
                 with_trees_viaduct_pct=round(100 * float((s1 * L).sum() / L.sum()), 1),
                 street_km=round(float(L.sum()) / 1000, 1),
                 km_gaining_20pts=round(float(L[gain >= 0.2].sum()) / 1000, 2),
                 km_mostly_shaded_before=round(float(L[s0 >= 0.5].sum()) / 1000, 2),
                 km_mostly_shaded_after=round(float(L[s1 >= 0.5].sum()) / 1000, 2))
    trees = tree_blocks(REPO / WC_FILE)
    sources = dict(tree_cover_km2=round(float(shapely.area(trees).sum()) / 1e6, 3),
                   viaduct_track_km=round(float(shapely.length(viaduct_lines()).sum()) / 1000, 2))
    print("shade 13:30:", shade, sources, flush=True)

    sun = net1.suns["13:30"]
    extra = canopy_shadows(sun, p1, REPO)
    extra = shapely.simplify(extra, 1.0)
    (REPO / "web" / "data" / "canopy_1330.geojson").write_text(json.dumps(shadows_geojson(extra, "13:30")),
                                                               encoding="utf-8")

    t0 = time.perf_counter()
    opt0, win0 = run(net0, buildings, candidates, p0)
    print(f"buildings-only search {time.perf_counter() - t0:.0f} s", flush=True)
    t0 = time.perf_counter()
    opt1, win1 = run(net1, buildings, candidates, p1)
    print(f"canopy search {time.perf_counter() - t0:.0f} s", flush=True)
    tiers = []
    for t in TIERS:
        tiers.append(dict(budget_egp=t, buildings_only=row(opt0, win0[t]), frozen_plan_with_canopy=row(opt1, win0[t]),
                          repicked_with_canopy=row(opt1, win1[t])))
        print(t // 10**6, "M:", tiers[-1], flush=True)
    base = dict(buildings_only=row(opt0, ()), with_canopy=row(opt1, ()))
    shade_ids = [c["id"] for c in (candidates or []) if isinstance(c, dict) and c.get("category") == "shade"]

    out = dict(
        note="Extra 13:30 shade from trees (ESA WorldCover 2021, 10 m tree cover, as 6 m canopy blocks) and the "
             "monorail viaduct (OSM tracks, deck 10-13 m) on top of building shadows. Off by default: the headline "
             "numbers count building shade only.",
        sources=sources, shade_1330=shade, baseline=base, tiers=tiers, shade_candidates=shade_ids)
    (REPO / "web" / "data" / "canopy.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    f = lambda r: f"+{r['unlocked']:,.0f} riders a day, {', '.join(r['selected']) or 'nothing'}"
    lines = ["# Trees, the viaduct and the 13:30 heat", "",
             "Generated by `scripts/14_canopy.py`. The headline model casts shade from buildings only, so a street "
             "under a tree or under the monorail counts as full sun at 13:30. This check adds both: tree cover from "
             "ESA WorldCover 2021 (10 m pixels, class 'tree cover', drawn as 6 m canopy blocks) and the monorail deck "
             "from the OSM track lines (1.5 m either side of each track, 10-13 m up), lit by the same sun as the "
             "buildings (pvlib, 15 July, 13:30 Cairo time). It stays **off by default**, so every number in the "
             "video and the app is unchanged.", "",
             f"Sources in the window: {sources['tree_cover_km2']} km2 of tree cover, "
             f"{sources['viaduct_track_km']} km of monorail track.", "",
             "| 13:30 shade, length-weighted over the walking network | Share |", "|---|---|",
             f"| Buildings only (headline) | {shade['buildings_only_pct']} % |",
             f"| Buildings + trees + viaduct | {shade['with_trees_viaduct_pct']} % |", "",
             f"{shade['km_gaining_20pts']} km of {shade['street_km']} km of streets gain at least 20 points of shade; "
             f"streets more than half shaded go from {shade['km_mostly_shaded_before']} km to "
             f"{shade['km_mostly_shaded_after']} km.", "",
             "Access to the station within 15 min at 13:30 (std_13 / whl_13):", "",
             f"* today, buildings only: {base['buildings_only']['std_13_access_pct']} % / "
             f"{base['buildings_only']['whl_13_access_pct']} %; with trees + viaduct: "
             f"{base['with_canopy']['std_13_access_pct']} % / {base['with_canopy']['whl_13_access_pct']} %", "",
             "| Budget | Buildings only (headline) | Same plan, canopy on | Re-picked with canopy |", "|---|---|---|---|"]
    for t in tiers:
        lines.append(f"| EGP {t['budget_egp'] // 10**6}M | {f(t['buildings_only'])} | "
                     f"{f(t['frozen_plan_with_canopy'])} | {f(t['repicked_with_canopy'])} |")
    moved = [t["budget_egp"] // 10**6 for t in tiers
             if t["buildings_only"]["selected"] != t["repicked_with_canopy"]["selected"]]
    lines += ["", ("No tier's pick changes: the existing shade is real but does not sit on the trips that decide "
                   "who reaches the station, so the plan holds." if not moved else
                   f"The pick changes at EGP {', '.join(map(str, moved))}M (table above): with the existing shade "
                   "counted, the money goes elsewhere.")]
    lines += ["", "Limits: 10 m pixels miss single thin street trees and smear a tree into the next pixel; tree "
              "heights are one assumed value; the viaduct deck is drawn from the track lines, not surveyed; a train "
              "on the beam adds shade that is not counted. A screening layer for the site audit, not a tree survey."]
    (REPO / "docs" / "CANOPY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
