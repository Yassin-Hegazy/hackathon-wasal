"""Transit scenario: the crossings also serve the BUS stops, not only the monorail.

Narges has a bus stop pair right at the station (OSM "Tolip Plaza/Narges Monorail Station Bus Stop"), one on each
side of South 90th, 85-98 m from the station. A bus rider whose direction stops on the far side must cross South 90th:
by the station's stair bridge, or by jaywalking (which the captive persona does today, at a time penalty).
The monorail itself has entrances on both sides, so the main run (03) found crossings worth ~nothing; this run asks
the same engine about the bus stops.

For each destination set (monorail entrances; north bus stop; south bus stop) we score, with the same CostModel,
personas and logit as 03:
  * every audited crossing and dock alone, and every crossing x dock pair
  * synergy of a pair = R(X+M) - R(X) - R(M) + R(none)  ("1+1=3" when > 0)
Bus riders = BUS_RATIO x (R_north + R_south) / 2: half the bus commuters ride each direction. BUS_RATIO is
ASSUMED (bus trips per monorail-access trip); we report 0.5 / 1 / 2.

    python scripts/08_transit_scenario.py            # -> data/processed/transit_scenario.json, docs/TRANSIT_SCENARIO.md
"""
import argparse
import json
import shutil
import sys
import tempfile
import time
from itertools import product
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("run03", REPO / "scripts" / "03_run_optimization.py")
run03 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run03)

from wasl.demand import assign_buildings  # noqa: E402
from wasl.graph import CostModel  # noqa: E402
from wasl.optimizer import Optimizer  # noqa: E402
from wasl.params import REAL_SCOOTER_WILLING, Params  # noqa: E402
from wasl.planning import NARGES_BUS_STOPS, bus_networks  # noqa: E402

# OSM node 13922646260 (north) / 13922646266 (south): [lon, lat]
STOPS = NARGES_BUS_STOPS
RATIOS = (0.5, 1.0, 2.0)


def world(src: Path, entrances, p, n_dest=None):
    """An Optimizer whose routes end at `entrances`. With n_dest, only the first n_dest are destinations; the rest
    become scooter hubs (the monorail station's dock: hand the scooter back there and walk on to the bus stop)."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for f in src.iterdir():
            if f.is_file():
                shutil.copy(f, tmp / f.name)
        if entrances is not None:
            d = json.loads((tmp / "audited_candidates.json").read_text())
            d["station"]["entrances"] = entrances
            (tmp / "audited_candidates.json").write_text(json.dumps(d))
        net, buildings, candidates, _ = run03.load_inputs(tmp, p)
    if n_dest is not None:
        net.scooter_hubs = [int(x) for x in net.entrances[n_dest:]]
        net.entrances = net.entrances[:n_dest]
        net.station = int(net.entrances[0])
    return Optimizer(CostModel(net, p, candidates), assign_buildings(net, buildings, p), candidates, p)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Score crossings and docks at the Narges bus stops")
    parser.add_argument("--showcase", action="store_true", help="use the same planning inputs as 03 --showcase")
    parser.add_argument("--no-hubs", action="store_true")
    parser.add_argument("--out", type=Path, default=REPO / "web/data/transit_scenario.json")
    parser.add_argument("--md", type=Path, default=REPO / "docs/TRANSIT_SCENARIO.md")
    args = parser.parse_args(argv)
    t0 = time.perf_counter()
    p = Params(budget_tiers=run03.REAL_TIERS, headline_budget=run03.REAL_HEADLINE, scooter_willing=REAL_SCOOTER_WILLING)
    src = REPO / "data" / "processed"
    mono = json.loads((src / "audited_candidates.json").read_text())["station"]["entrances"]
    hubs = not args.no_hubs
    if args.showcase:
        net, buildings, candidates, _ = run03.load_inputs(src, p, showcase=True)
        assignment = assign_buildings(net, buildings, p)
        W = {"monorail": Optimizer(CostModel(net, p, candidates), assignment, candidates, p)}
        for key, destination in zip(STOPS, bus_networks(net)):
            if not hubs:
                destination.scooter_hubs = ()
            W[key] = Optimizer(CostModel(destination, p, candidates), assignment, candidates, p)
    else:
        W = {"monorail": world(src, None, p)}
        for k in STOPS:
            W[k] = world(src, [STOPS[k]] + (mono if hubs else []), p, n_dest=1 if hubs else None)
    o = W["monorail"]
    X = [i for i in o.audited if o.category[i] == "crossing"]
    M = [i for i in o.audited if o.category[i] == "micromobility"]
    bundles = [()] + [(x,) for x in X] + [(m,) for m in M] + [(x, m) for x, m in product(X, M)]
    R = {k: {b: w.score(b).riders for b in bundles} for k, w in W.items()}
    print(f"scored {len(bundles)} bundles x {len(W)} destinations in {time.perf_counter() - t0:.0f} s", flush=True)

    def bus(b, ratio):
        return ratio * (R["bus_north"][b] + R["bus_south"][b]) / 2

    def syn(series, x, m):
        return series[(x, m)] - series[(x,)] - series[(m,)] + series[()]

    rows = []
    for x, m in product(X, M):
        row = dict(crossing=x, dock=m, cost_egp=o.cost[x] + o.cost[m],
                   mono_gain=R["monorail"][(x, m)] - R["monorail"][()],
                   mono_synergy=syn(R["monorail"], x, m),
                   north_synergy=syn(R["bus_north"], x, m), south_synergy=syn(R["bus_south"], x, m))
        for r in RATIOS:
            tot = {b: R["monorail"][b] + bus(b, r) for b in bundles}
            row[f"total_gain_r{r}"] = tot[(x, m)] - tot[()]
            row[f"total_synergy_r{r}"] = syn(tot, x, m)
            row[f"x_alone_r{r}"] = tot[(x,)] - tot[()]
            row[f"m_alone_r{r}"] = tot[(m,)] - tot[()]
        rows.append(row)
    rows.sort(key=lambda r: -r["total_synergy_r1.0"])
    singles = {i: {k: R[k][(i,)] - R[k][()] for k in R} for i in X + M}
    out = dict(scooter_hubs=hubs, stops=STOPS, ratios=RATIOS, baseline={k: R[k][()] for k in R}, singles=singles, pairs=rows,
               costs={i: o.cost[i] for i in X + M},
               note="bus riders = ratio x mean(north, south) riders from the same logit; ratio ASSUMED")
    if args.out == REPO / "web/data/transit_scenario.json":
        (src / "transit_scenario.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    args.out.write_text(json.dumps(out), encoding="utf-8")

    f1 = lambda v: f"{v:+.1f}"
    L = ["# Transit scenario: crossings also serve the bus stops", "",
         "Generated by `scripts/08_transit_scenario.py`. Same engine, personas and logit as the main run; the",
         "destination is the bus stop for your direction (OSM \"Tolip Plaza/Narges Monorail Station Bus Stop\", one",
         "stop on each side of South 90th) instead of the monorail entrances. Bus riders = ratio x mean of the",
         "two directions; the ratio (bus trips per monorail trip) is ASSUMED.",
         ("Scooter riders may hand the scooter back at the station dock (any monorail entrance) and walk on to the bus "
          "stop." if hubs else "Scooter riders can hand the scooter back only at the bus stop itself (--no-hubs)."), "",
         f"Baseline riders reaching: monorail {R['monorail'][()]:.0f}, north bus stop {R['bus_north'][()]:.0f}, "
         f"south bus stop {R['bus_south'][()]:.0f}.", "",
         "## Each fix alone (new riders)", "", "| Fix | Monorail | Bus stop N | Bus stop S | Cost EGP |", "|---|---:|---:|---:|---:|"]
    for i in X + M:
        s = singles[i]
        L.append(f"| {i} | {f1(s['monorail'])} | {f1(s['bus_north'])} | {f1(s['bus_south'])} | {o.cost[i]:,.0f} |")
    L += ["", "## Crossing x dock pairs, best synergy first (ratio 1)", "",
          "| Pair | Crossing alone | Dock alone | Together | 1+1 = ? (synergy) | Monorail-only synergy |",
          "|---|---:|---:|---:|---:|---:|"]
    for r in rows[:12]:
        L.append(f"| {r['crossing']} + {r['dock']} | {f1(r['x_alone_r1.0'])} | {f1(r['m_alone_r1.0'])} | "
                 f"{f1(r['total_gain_r1.0'])} | {f1(r['total_synergy_r1.0'])} | {f1(r['mono_synergy'])} |")
    L += ["", "Synergy by assumed bus ratio, best pair:", ""]
    for rr in RATIOS:
        b = max(rows, key=lambda r: r[f"total_synergy_r{rr}"])
        L.append(f"- ratio {rr}: {b['crossing']} + {b['dock']}, synergy {f1(b[f'total_synergy_r{rr}'])} riders, "
                 f"together {f1(b[f'total_gain_r{rr}'])}")
    args.md.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"done in {time.perf_counter() - t0:.0f} s")


if __name__ == "__main__":
    main()
