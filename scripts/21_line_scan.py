"""The same network design at other East Nile monorail stations, to see where the next pound helps most.

    python scripts/21_line_scan.py prepare <slug>          # OSM + GBA -> data/processed/line/<slug>/
    python scripts/21_line_scan.py design <slug> 2 3.5 5   # best plan per budget (EGP M), everything on the bill

Same model, same unit costs and same rules as Narges (docs/DESIGN_RULES.md). Differences, stated on every output:
  * nobody has checked these sites, streets or entrances: it is a ranking aid, not a plan
  * each home belongs to its nearest monorail station, so neighbouring catchments are not counted twice
  * other rail (Metro line 3 near Cairo Stadium) is not modelled, so stations close to it look better than they are
Map data: OpenStreetMap contributors (ODbL), GlobalBuildingAtlas (CC BY-NC 4.0).
"""
import importlib.util, json, math, subprocess, sys, time, warnings
from pathlib import Path

import geopandas as gpd
import numpy as np
from pyproj import Transformer

warnings.filterwarnings("ignore")
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
RAW, OUT = REPO / "data" / "raw" / "line", REPO / "data" / "processed" / "line"
UTM = Transformer.from_crs(4326, 32636, always_xy=True)
NAMES = {"stadium": "Cairo Stadium", "hesham-barakat": "Hesham Barakat", "azhar-university": "El Azhar University",
         "seventh-district": "The Seventh District", "ahmed-ismail": "El Musheer Ahmed Ismail",
         "jehan-el-sadat": "Jehan el Sadat", "one-ninety": "One Ninety", "air-force-hospital": "Air Force Hospital",
         "narges": "Narges", "investors": "Investors", "lotus": "Al Lotus", "golden-square": "Golden Square"}
# the neighbours that are not scanned still claim their own homes
OTHERS = {"moushir-tantawi": (30.01921, 31.38332), "beit-el-watan": (30.02688, 31.56058)}


def stations():
    st = {k: tuple(v) for k, v in json.loads((RAW / "stations.json").read_text()).items()}
    st["narges"] = (30.025453, 31.459884)
    return st


def osm(slug):
    return REPO / "data" / "raw" / "narges.osm" if slug == "narges" else RAW / f"{slug}.osm"


def assumed_entrances(d, lat, lon):
    """OpenStreetMap has no entrances for this station: assume one on each side of the road under the line, at the
    nearest street node 8-150 m away on that side (Narges is built that way)."""
    import networkx as nx
    from shapely import wkt
    from shapely.geometry import Point
    g = nx.read_graphml(d / "ground_graph.graphml")
    s = np.array(UTM.transform(lon, lat))
    xy = {n: np.array([float(q["x"]), float(q["y"])]) for n, q in g.nodes(data=True)}
    busy = [(wkt.loads(q["geometry"]).distance(Point(s)), wkt.loads(q["geometry"])) for _, _, q in g.edges(data=True)
            if q["is_arterial"] == "True"]
    gap, road = min(busy, key=lambda q: q[0])
    if gap < 120:
        k = road.project(Point(s))
        a, b = np.array(road.interpolate(max(0, k - 25)).coords[0]), np.array(road.interpolate(min(road.length, k + 25)).coords[0])
        along = (b - a) / max(np.linalg.norm(b - a), 1e-6)
    else:
        along = np.array([1.0, 0.0])
    across = np.array([-along[1], along[0]])
    walk = {n for u, v, q in g.edges(data=True) if q["is_stairs"] != "True" for n in (u, v)}
    back = Transformer.from_crs(32636, 4326, always_xy=True)
    out = []
    for side in (1, -1):
        near = [(np.linalg.norm(xy[n] - s), n) for n in walk if side * float((xy[n] - s) @ across) > 8
                and np.linalg.norm(xy[n] - s) < 150]
        if near:
            out.append([round(v, 7) for v in back.transform(*xy[min(near)[1]])])
    return out


def prepare(slug):
    lat, lon = stations()[slug]
    d = OUT / slug
    d.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(REPO / "scripts" / "01_clip_gba_and_osm.py"), "--osm", str(osm(slug)), "--lat", str(lat),
                    "--lon", str(lon), "--name", f"{NAMES[slug]} Monorail Station", "--out", str(d),
                    "--gba", str(RAW / "gba_line.gpkg")], check=True)
    st = json.loads((d / "station.json").read_text(encoding="utf-8"))
    if not st["entrances"]:
        st["entrances"], st["entrances_assumed"] = assumed_entrances(d, lat, lon), True
        (d / "station.json").write_text(json.dumps(st), encoding="utf-8")
        print(slug, "ASSUMED entrances", st["entrances"], flush=True)
    (d / "audited_candidates.json").write_text(json.dumps(dict(station=st, candidates=[])), encoding="utf-8")
    spec = importlib.util.spec_from_file_location("join", REPO / "scripts" / "19_join_entrances.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    (d / "ground_graph_before_join.graphml").unlink(missing_ok=True)
    print(slug, "joined", m.join(d), flush=True)
    b = gpd.read_file(d / "buildings_3d.gpkg")
    c = b.geometry.centroid
    xy = np.column_stack([c.x, c.y])
    all_st = {**stations(), **OTHERS}
    dist = {k: np.hypot(*(xy - np.array(UTM.transform(v[1], v[0]))).T) for k, v in all_st.items()}
    mine = dist[slug] <= np.min(np.column_stack(list(dist.values())), axis=1) + 1e-6
    before = int(b["est_commuters"].sum())
    b.loc[~mine, "est_commuters"] = 0
    b.to_file(d / "buildings_3d.gpkg", driver="GPKG")
    print(slug, "commuters", before, "-> own", int(b["est_commuters"].sum()), flush=True)


def design(slug, budgets, full=True):
    from wasl import design as D
    from wasl.demand import assign_buildings, evaluate
    from wasl.graph import CostModel
    from wasl.params import REAL_SCOOTER_WILLING, Params
    spec = importlib.util.spec_from_file_location("run03", REPO / "scripts" / "03_run_optimization.py")
    run = importlib.util.module_from_spec(spec); spec.loader.exec_module(run)
    d = OUT / slug
    done = d / ("plans.json" if full else "plans_operator.json")
    if done.exists() and {p["budget_egp"] for p in json.loads(done.read_text())["plans"]} >= {int(B * 1e6) for B in budgets}:
        print(slug, "already designed", flush=True)
        return
    p = Params(scooter_willing=REAL_SCOOTER_WILLING, scooter_footways=False)
    t0 = time.time()
    net, b, _, station = run.load_inputs(d, p)
    cm, a = CostModel(net, p, []), assign_buildings(net, b, p)
    grounds = D.private_grounds(osm(slug))
    w = D.FastWorld(cm, a, spacing_m=60.0, grounds=grounds)
    L = D.LineDesigner(w, D.DriveNet(osm(slug), net.xy[net.station], grounds=grounds))
    base = evaluate(cm, a)
    out = dict(slug=slug, name=NAMES[slug], lat=station["lat"], lon=station["lon"], commuters=int(a.commuters.sum()),
               base_riders=round(base.riders, 1), access=base.access_15m_pct, plans=[])
    J = D.JointDesigner(w, L, vans=(1, 2, 3, 4), seeds=8, max_stops=5)
    for B in budgets:
        docks, lines, _ = J.design(B * 1e6, full=full, rounds=1)
        new = D.to_candidates(w, docks, lines, L, full=full)
        m = CostModel(net, p, new)
        e = evaluate(m, a, [c["id"] for c in new])
        out["plans"].append(dict(
            budget_egp=int(B * 1e6), cost_egp=int(sum(c["cost_egp"] for c in new)), riders=round(e.unlocked, 1),
            docks=len(docks), vans=sum(x.vans for x in lines), lines=len(lines), access=e.access_15m_pct,
            unlocked_by_persona=e.unlocked_by_persona, candidates=new, failures=m.snap_failures))
        print(slug, f"EGP {B}M +{e.unlocked:.0f} on {base.riders:.0f}; docks {len(docks)} lines",
              [(x.vans, x.peak, len(x.stops)) for x in lines], f"{time.time() - t0:.0f}s", flush=True)
        (d / ("plans.json" if full else "plans_operator.json")).write_text(json.dumps(out), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        for s in sys.argv[2:]:
            prepare(s)
    else:
        design(sys.argv[2], [float(x) for x in sys.argv[3:]])
