"""Reconstruct a sensitivity scenario from the frozen GIW26 public map layers.

Rounded geometry loses the node IDs and compound gates. Never overwrite the
full-data results or use this as a replacement for a field-validated forecast.
"""
import json
import logging
import argparse
from pathlib import Path
import runpy
import sys
import time

import geopandas as gpd
import numpy as np
from scipy.spatial import cKDTree
from shapely import STRtree
from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from wasl.graph import Network, _utm, CRS, CostModel
from wasl.params import Params
from wasl.optimizer import optimize
from wasl.demand import assign_buildings, evaluate
from wasl.planning import NARGES_BUS_STOPS

DATA = ROOT / 'web/data'
GAPS = ["Rounded map endpoints and shade. Four station approaches inferred from the bridge and routes.",
        "Compound membership and gate IDs absent. Nearest street access replaces gate routing.",
        "Scenario uses existing candidate modules and exported building centroids. No new site audit."]


def replay():
    original = json.loads((DATA / 'wasl_results.json').read_text())
    catch = json.loads((DATA / 'catchment.json').read_text())
    if catch['generated_at'] != '2026-12-05T17:25:48+00:00' or catch['generated_at'] != original['meta']['generated_at']:
        raise ValueError('Mixed map vintages')
    x, y, commuters = np.array(catch['buildings']).T
    buildings = gpd.GeoDataFrame(dict(est_commuters=commuters, bldg_id=np.arange(len(x)), compound_id=''),
                                 geometry=gpd.points_from_xy(x, y), crs=4326).to_crs(CRS)
    features = json.loads((DATA / 'streets.geojson').read_text())['features']
    lines = [f['geometry']['coordinates'] for f in features]
    prop = lambda k: np.array([f['properties'][k] for f in features])
    h, cross, lts = prop('highway'), prop('crossing_type'), prop('lts')
    if len(lines) != 3641 or h[-1] != 'footbridge' or commuters.sum() != 17488:
        raise ValueError('Replay requires the December 5 GIW26 map exports')
    # Only the appended split segments begin at artificial candidate nodes.
    # Final 14 start on degree-two candidate cuts before the last bridge.
    ends = {tuple(line[i]) for line in lines[:-1] for i in (0, -1)}
    cuts = {tuple(line[0]) for line in lines[3626:-1]}
    nodes = sorted(ends - cuts) + sorted(cuts)
    index = {pt: i for i, pt in enumerate(nodes)}
    xy = np.array([_utm(*pt) for pt in nodes])
    tree = cKDTree(xy)
    nearest = lambda pts: tree.query([_utm(*pt) for pt in pts])[1]
    segments = [LineString([_utm(*pt) for pt in line]) for line in lines]
    stairs = np.isin(h, ['steps', 'footbridge'])
    sw = np.select([stairs, lts == 4, lts == 1], ['stairs_blocked', 'arterial_exposed', 'continuous'],
                   default='fragmented_ramps').astype(object)
    entries = nearest([lines[-1][0], lines[-1][-1], (31.4608674, 30.0257295), (31.4607591, 30.0252229)])
    u, v = [np.array([index[tuple(line[i])] for line in lines]) for i in (0, -1)]
    net = Network(node_ids=nodes, xy=xy, node_tree=tree, n_graph_nodes=len(nodes)-len(cuts),
                  is_gate=np.zeros(len(nodes), bool), station=int(entries[0]), entrances=entries,
                  u=u, v=v, length=np.array([g.length for g in segments]), lts=lts, is_arterial=lts == 4,
                  is_stairs=stairs, sidewalk=sw, is_crossing=cross != '', crossing_type=cross.astype(object),
                  social=np.full(len(lines), 10), dogs=np.full(len(lines), 10), highway=h,
                  sigma={t: prop('sigma_' + t[:2]) for t in ('08:00', '13:30', '19:30')},
                  geoms=segments, edge_tree=STRtree(segments), transit_stops=tuple(nearest(NARGES_BUS_STOPS.values())))
    return net, buildings, original['candidates'], original


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers', type=int, default=1)
    args = parser.parse_args()
    runner = runpy.run_path(str(ROOT / 'scripts/03_run_optimization.py'))
    net, buildings, candidates, old = replay()
    p = Params(budget_tiers=runner['REAL_TIERS'], headline_budget=5_000_000, scooter_willing=.35,
               robustness_top_k=10)
    model = CostModel(net, p, candidates)
    if model.snap_failures:
        raise ValueError(model.snap_failures)
    start = time.perf_counter()
    logging.basicConfig(level=logging.INFO)
    result = optimize(net, buildings, candidates, p, n_draws=50, seed=0, reoptimize=True, workers=args.workers)
    station = dict(name="Narges (map reconstruction)", lat=old['meta']['lat'], lon=old['meta']['lon'])
    out = runner['build_results'](result, p, station, buildings, candidates, False, time.perf_counter()-start,
                                  data_gaps=GAPS)
    out['meta'].update(reconstructed=True, source_timestamp=old['meta']['generated_at'])
    assignment = assign_buildings(net, buildings, p)
    def audit(ids):
        score = evaluate(model, assignment, ids)
        return dict(added=round(score.unlocked, 2), loads=score.shuttle_loads)
    out['lines'] = {cid: dict(cycle_m=s.cycle_m, cycle_min=s.cycle_min, wait_min=s.wait_min,
                              seats_per_hour=s.seats_per_hour, stops=len(s.stops), **audit([cid]))
                    for cid, s in model.services.items()}
    old_tier = next(t for t in old['budgets'] if t['budget_egp'] == p.headline_budget)
    out['old_plan'] = audit(old_tier['wasl_selected'])
    for row in out['budgets']:
        row['shuttle_loads'] = audit(row['wasl_selected'])['loads']
        del row['connector_routes_geojson']
    summary = {key: out[key] for key in ('meta', 'data_gaps', 'baseline', 'budgets', 'robustness', 'lines', 'old_plan')}
    summary['assumptions'] = out['assumptions']
    summary['meta']['mock_note'] = 'Reconstruction from GIW26 exports. See data_gaps.'
    (DATA / 'narges_replay.json').write_text(json.dumps(summary, ensure_ascii=False, allow_nan=False, indent=1)+'\n')


if __name__ == '__main__':
    main()
