"""Search for safer first-mile connections along the published loop, without rerouting it."""
import argparse
from dataclasses import replace
import importlib.util
from itertools import combinations
import json
import sys
from pathlib import Path

import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Point
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from wasl.metrics import bundle_metrics
spec = importlib.util.spec_from_file_location("network", ROOT / "scripts/20_network_design.py")
network = importlib.util.module_from_spec(spec)
spec.loader.exec_module(network)
D = network.D


def search(data):
    network.DATA = data / "processed"
    network.OSM = data / "raw/narges.osm"
    report = json.loads((ROOT / "web/data/wasl_results.json").read_text(encoding="utf8"))
    budget = report["meta"]["headline_budget_egp"]
    tier = next(x for x in report["budgets"] if x["budget_egp"] == budget)
    selected = [c for c in report["candidates"] if c["id"] in tier["wasl_selected"]]
    van, = [x for x in selected if x["category"] == "shuttle"]
    dock, = [x for x in selected if x["category"] == "micromobility"]
    service = van["service"]
    p = network.params()
    _, net, _, _, _, _, assignment, world = network.world(p, spacing=0.)
    xy = net.xy[world.stops]
    utm = Transformer.from_crs(4326, 32636, always_xy=True).transform
    tree = cKDTree(xy)

    def nearest(pt):
        delta, i = tree.query(utm(*pt))
        assert delta < 1
        return int(i)

    initial = tuple(map(nearest, van["hub_coords_wgs84"]))
    original = nearest((dock["lon"], dock["lat"]))
    path = LineString([utm(*pt) for pt in service["path"]])
    legs = service["legs_m"]
    distance = dict(zip(initial, np.cumsum(legs)))
    # Interpolate between existing pickup chainages to retain all charged detours.
    anchors = [0, *[path.project(Point(xy[i])) for i in initial], path.length]
    assert np.all(np.diff(anchors) > 0)
    for i, coord in enumerate(xy):
        point = Point(coord)
        if i not in initial and path.distance(point) <= 4:
            distance[i] = float(np.interp(path.project(point), anchors, np.cumsum([0, *legs])))
    print("Stops on existing loop", len(distance), "dock sites", len(xy), flush=True)

    def line(stops):
        stamps = np.array([distance[i] for i in stops])
        dwell, speed = p.shuttle_dwell_min, p.shuttle_speed_m_per_min
        cycle = sum(legs)/speed + (len(stops)+1)*dwell
        times = cycle/2/service["vans"] + (sum(legs)-stamps)/speed
        times += np.arange(len(stops), 0, -1)*dwell + service["station_walk_min"]
        return D.Line(stops, times, cycle, sum(legs), service["vans"], service["peak_only"],
                      0, legs=tuple(np.diff([0, *stamps, sum(legs)])))

    def score(items):
        model = network.CostModel(net, p, items)
        assert not model.snap_failures
        e = network.evaluate(model, assignment, [x["id"] for x in items])
        cost = sum(x["cost_egp"] for x in items)
        metrics = bundle_metrics(e.unlocked, e.unlocked_by_persona["choice"], cost, p, items)
        return dict(riders=e.unlocked, cars=metrics["cars_removed_day"], access=e.access_15m_pct,
                    cost=cost, scooters=e.scooter_riders, loads=e.shuttle_loads)

    base = score(selected)
    assert abs(base["riders"] - tier["wasl_unlocked_riders"]) < .1
    pool = {}
    for drop in [(), *combinations(initial, 1), *combinations(initial, 2)]:
        keep = set(initial) - set(drop)
        extra = set(distance) - set(initial)
        for n in range(min(len(drop)+1, 2)+1):
            for add in combinations(sorted(extra), n):
                stops = tuple(sorted(keep.union(add), key=distance.get))
                ln = line(stops)
                if min(ln.legs) < 140:
                    continue
                if world.cost([original], [ln], True) <= budget:
                    pool[stops] = world.score([original], [ln], False)
    print("Screened", len(pool), flush=True)
    candidates = {}
    for stops in sorted(pool, key=pool.get, reverse=True)[:8] + [initial]:
        ln = line(stops)
        for tradeoff in (.002, .006, .015):
            world.set_routes(tradeoff)
            gains, _ = world.dock_gains(*world.state([], [ln]))
            affordable = []
            for i in np.argsort(-gains):
                if world.lane_edges[i] is None or gains[i] <= 0:
                    continue
                if world.cost([int(i)], [ln], True) <= budget:
                    affordable.append(int(i))
                    if len(affordable) == 3:
                        break
            for site in set(affordable + [original]):
                if world.cost([site], [ln], True) > budget:
                    continue
                items = D.to_candidates(world, [site], [ln], Routes(service), full=True, tag="I")
                key = (stops, site, world.lane_edges[site])
                candidates[key] = (world.score([site], [ln], False), items)
    print("Dock alternatives", len(candidates), flush=True)
    checked = []
    for _, items in sorted(candidates.values(), key=lambda x: -x[0])[:16]:
        result = score(items)
        if result["cost"] <= budget:
            print(round(result["riders"],2), round(result["cars"],2), result["cost"], result["access"], flush=True)
            checked.append(dict(result, candidates=items))
    ranked = sorted(checked, key=lambda x: -x["riders"])
    pilot = next((x for x in ranked if x["cars"] >= base["cars"] and x["riders"] > base["riders"]
                  and all(x["access"][k] >= v for k, v in base["access"].items())
                  and x["candidates"][-1]["hub_coords_wgs84"] == van["hub_coords_wgs84"]), None)
    return dict(generated_at=report["meta"]["generated_at"], base=base, layouts=len(pool),
                sites=len(xy), combinations=len(candidates), pilot=pilot, best=ranked[0],
                checked=[{k:v for k,v in row.items() if k not in ("loads","candidates")} for row in ranked])


def validate(result, data):
    report = json.loads((ROOT / "web/data/wasl_results.json").read_text(encoding="utf8"))
    assert result["generated_at"] == report["meta"]["generated_at"]
    tier = next(b for b in report["budgets"] if b["budget_egp"] == report["meta"]["headline_budget_egp"])
    original = [c for c in report["candidates"] if c["id"] in tier["wasl_selected"]]
    pilot = result["pilot"]["candidates"]
    p = network.params()
    net, buildings, _, _ = network.load_run03().load_inputs(data / "processed", p)
    rng = np.random.default_rng(81287)
    def paired(params):
        a = network.assign_buildings(net, buildings, params)
        model = network.CostModel(net, params, original + pilot)
        assert not model.snap_failures
        return [network.evaluate(model, a, [c["id"] for c in items]).unlocked for items in (original, pilot)]
    result["willingness"] = {str(x):paired(replace(p, scooter_willing=x)) for x in (.18,.35,.60)}
    result["draws"] = [paired(p.perturbed(rng)) for _ in range(50)]
    print(result["willingness"], np.percentile(np.diff(result["draws"]), [5,50,95]))


class Routes:
    def __init__(self, service):
        self.station = [(None, service["station_walk_min"])]
        self.path = service["path"]

    def coords(self, _):
        return self.path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    result = search(args.data)
    if result["pilot"]:
        validate(result, args.data)
    (ROOT / "docs/infill.json").write_text(json.dumps(result, allow_nan=False, default=float) + "\n")
