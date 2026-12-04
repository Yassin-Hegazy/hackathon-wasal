"""A real-size test city for the timing tests: the OSM walk graph's real size,
with FAKE attributes, buildings, gates and candidates (only the sizes are real)."""

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
from pyproj import Transformer
from shapely.geometry import box

WALK_GRAPH = Path(__file__).resolve().parents[1] / "data" / "processed" / "walk_graph.graphml"


def real_size_city(out: Path, n_buildings=7255, seed=3, many_candidates=False):
    """Contract files from the OSM walk graph with FAKE attributes, plus fake
    buildings, gates and candidates: only the sizes are real."""
    import osmnx as ox
    rng = np.random.default_rng(seed)
    g = ox.project_graph(ox.load_graphml(WALK_GRAPH), to_crs="EPSG:32636")
    lts_of = {"primary": 4, "secondary": 4, "trunk": 4, "tertiary": 3}
    for _, _, d in g.edges(data=True):
        hw = d["highway"] if isinstance(d["highway"], str) else d["highway"][0]
        d.update(lts=lts_of.get(hw, 2 if hw in ("residential", "service", "unclassified") else 1),
                 is_arterial=lts_of.get(hw) == 4, is_stairs=hw == "steps",
                 sidewalk_quality="stairs_blocked" if hw == "steps" else "continuous")
    nodes = list(g.nodes)
    xy = np.array([[g.nodes[n]["x"], g.nodes[n]["y"]] for n in nodes])
    for n in nodes:
        g.nodes[n]["is_gate"] = False
    to_wgs = Transformer.from_crs("EPSG:32636", "EPSG:4326", always_xy=True)
    lat, lon = 30.025453, 31.459884
    sx, sy = Transformer.from_crs("EPSG:4326", "EPSG:32636", always_xy=True).transform(lon, lat)
    dist = np.hypot(xy[:, 0] - sx, xy[:, 1] - sy)

    # Buildings spread over the 1,550 m catchment; 25 compounds with one gate each.
    r, ang = 1550 * np.sqrt(rng.random(n_buildings)), rng.random(n_buildings) * 2 * np.pi
    cx, cy = sx + r * np.cos(ang), sy + r * np.sin(ang)
    compound = np.full(n_buildings, None, dtype=object)
    for k, gi in enumerate(rng.choice(np.flatnonzero(dist < 1500), 25, replace=False)):
        g.nodes[nodes[gi]].update(is_gate=True, compound_id=f"C-{k:02d}")
        near = (np.hypot(cx - xy[gi, 0], cy - xy[gi, 1]) < 120) & (compound == None)  # noqa: E711
        compound[near] = f"C-{k:02d}"
    buildings = gpd.GeoDataFrame(dict(
        bldg_id=[f"F-{i}" for i in range(n_buildings)],
        est_commuters=rng.integers(1, 12, n_buildings), compound_id=compound,
        geometry=[box(x - 5, y - 5, x + 5, y + 5) for x, y in zip(cx, cy)]), crs="EPSG:32636")
    ox.save_graphml(g, out / "ground_graph.graphml")

    # One fix of each kind, snapped onto real nodes.
    wgs = lambda i: list(to_wgs.transform(*xy[i]))
    near_station = np.argsort(dist)
    a = near_station[0]
    b = near_station[(np.abs(np.hypot(*(xy[near_station] - xy[a]).T) - 60)).argmin()]
    index = {n: i for i, n in enumerate(nodes)}
    street = [wgs(a), wgs(index[next(iter(g.neighbors(nodes[a])))])]   # a street leaving a
    dock = int(np.argmax(np.where(dist < 1550, dist, 0)))
    toward = xy[dock] + 0.4 * (np.array([sx, sy]) - xy[dock])
    hub = int(np.hypot(*(xy - toward).T).argmin())
    cand = lambda cid, cat, pts, pin=None: dict(
        id=cid, category=cat, subtype="fake", title=cid, cost_egp=100000,
        lon=(pin or pts[0])[0], lat=(pin or pts[0])[1], coords_wgs84=pts, audit_pass=True,
        audit_evidence="FAKE", civil_spec="", target_funder="")
    cands = [cand("X-F", "crossing", [wgs(a), wgs(b)]),
             cand("SW-F", "sidewalk", street), cand("SH-F", "shade", street),
             cand("M-F", "micromobility", [wgs(dock), wgs(hub)])]
    if many_candidates:
        cands = _twelve_candidates(g, nodes, xy, dist, wgs, cand, rng)
    (out / "audited_candidates.json").write_text(json.dumps({
        "station": dict(name="Narges", lat=lat, lon=lon, radius_m=1550), "candidates": cands}))
    return buildings


COSTS = {"crossing": 280_000, "sidewalk": 220_000, "shade": 180_000, "micromobility": 150_000}


def _twelve_candidates(g, nodes, xy, dist, wgs, cand, rng):
    """5 crossings (>= 250 m apart), 3 sidewalks, 2 shade lines, 2 docks, at real costs."""
    index = {n: i for i, n in enumerate(nodes)}
    out, anchors = [], []
    for i in rng.permutation(np.flatnonzero((dist > 150) & (dist < 1200))):
        if len(anchors) == 10:
            break
        if all(np.hypot(*(xy[i] - xy[j])) > 250 for j in anchors):
            anchors.append(i)
    for k, i in enumerate(anchors[:5]):                    # crossing: to a node 40-80 m away
        gap = np.hypot(*(xy - xy[i]).T)
        ring = np.flatnonzero((gap > 40) & (gap < 80))
        j = int(ring[0]) if ring.size else int(np.argsort(gap)[1])
        out.append(cand(f"X-{k}", "crossing", [wgs(i), wgs(j)]))
    for k, i in enumerate(anchors[5:10]):                  # streets leaving the anchor
        street = [wgs(i), wgs(index[next(iter(g.neighbors(nodes[i])))])]
        out.append(cand(f"SW-{k}" if k < 3 else f"SH-{k - 3}",
                        "sidewalk" if k < 3 else "shade", street))
    far = np.argsort(-np.where(dist < 1550, dist, 0))
    for k, dock in enumerate((far[0], far[len(far) // 50])):
        toward = xy[dock] + 0.4 * (xy[np.argmin(dist)] - xy[dock])
        hub = int(np.hypot(*(xy - toward).T).argmin())
        out.append(cand(f"M-{k}", "micromobility", [wgs(dock), wgs(hub)]))
    for c in out:
        c["cost_egp"] = COSTS[c["category"]]
    return out
