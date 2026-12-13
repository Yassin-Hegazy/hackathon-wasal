"""Pack the replay and a small vector map into one offline review page."""
import json
from pathlib import Path
from shapely.geometry import LineString, box
import runpy

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'web'
DATA = WEB / 'data'


def point(coord):
    # Local equirectangular map around Narges. One SVG unit represents 5 m.
    lon, lat = coord
    return (round(310 + (lon-31.459884)*19280), round(266 - (lat-30.025453)*22170))


def line(coords):
    return 'M' + ' '.join('%d,%d' % xy for xy in coords)


def pack():
    results = json.loads((DATA/'narges_replay.json').read_text())
    if not results['robustness']['demand_retention'].get('reoptimized'):
        raise ValueError("The review page requires a fresh search in each demand scenario")
    replay = runpy.run_path(str(ROOT/'scripts/16_replay_narges.py'))
    net, _, candidates, original = replay['replay']()
    if results['meta']['source_timestamp'] != original['meta']['generated_at']:
        raise ValueError("Mismatched replay")
    model = replay['CostModel'](net, candidates=candidates)
    from pyproj import Transformer
    project = Transformer.from_crs(32636, 4326, always_xy=True).transform
    streets = json.loads((DATA/'streets.geojson').read_text())
    roads = ['', '']
    frame = box(0, 0, 620, 532)
    for f in streets['features']:
        road = LineString(list(map(point, f['geometry']['coordinates']))).simplify(1)
        if road.intersects(frame):
            roads[int(f['properties']['lts'] == 4)] += line(road.coords)
    plan = {}
    for c in candidates:
        cid = c['id']
        if not c['audit_pass']:
            continue
        pts = c.get('connector_wgs84') or c.get('coords_wgs84')
        if cid in model.services:
            pts = [project(*xy) for xy in model.services[cid].coordinates]
        if pts:
            plan[cid] = dict(path=line(map(point, pts)), pos=point((c['lon'], c['lat'])))
    checks = json.loads((DATA/'wfeo_checks.json').read_text())
    reference = next(t for t in results['budgets'] if t['budget_egp'] == 5_000_000)
    if checks['revised_ids'] != reference['wasl_selected']:
        raise ValueError("Refresh the fixed plan checks with script 18 first")
    summary = dict(checks=checks, plans=plan, tiers=results['budgets'], lines=results['lines'],
                   robustness=results['robustness']['demand_retention']['tiers'])
    html = (ROOT/'scripts/wfeo_template.html').read_text()
    html = html.replace('LOCAL_ROADS', roads[0]).replace('MAIN_ROADS', roads[1])
    (WEB/'wfeo.html').write_text(html.replace('BUDGET_DATA', json.dumps(summary, separators=(',', ':'))))


if __name__ == '__main__':
    pack()
