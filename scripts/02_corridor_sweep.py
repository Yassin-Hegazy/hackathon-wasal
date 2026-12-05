"""Candidate fixes around Narges station, generated from the real network, then audited on satellite.

    python scripts/02_corridor_sweep.py sweep     # -> data/processed/candidates_sweep.json + .geojson (unaudited)
    python scripts/02_corridor_sweep.py crops     # -> data/raw/sat/cand_<id>.jpg, one satellite crop per site
    python scripts/02_corridor_sweep.py merge     # sweep + data/processed/audit_notes.json -> audited_candidates.json
    python scripts/02_corridor_sweep.py jaywalks  # baseline jaywalk links at every swept crossing site -> ground_graph

How each kind is generated
  crossing       every 150 m along South 90th (Al Tesein Southern Street), 1,050 m each way from the station: a line
                 perpendicular to the road from the first non-arterial street on one side to the first on the other
                 (the side roads, where the sidewalks are). Width = curb-to-curb length of that line.
  shade/sidewalk the streets most walkers use: every building's commuters are routed (shortest walk) to the
                 nearest station entrance; spines are traced outward from the busiest street segments.
  micromobility  homes 900 m or more from the station by street, grouped into four clusters by commuters; a dock
                 at the cluster's street node and a protected connector along the streets to the station, routed
                 off the arterials (an LTS 4 street counts 8x its length; lts4_m says how much is left on them).
  gate           walled compounds whose gates face away from the station: a new opening at the point of the wall
                 nearest the station that is within 12 m of a public street.
Baseline jaywalking: OSM maps one unsignalised crossing of South 90th, but people run across it all along (the
  frontage roads have no fence). `jaywalks` adds a jaywalk link (crossing_type "jaywalk", LTS 4) at every swept
  crossing site, passed or rejected, between the same two curb points the crossing fix uses, so each fix replaces
  a jaywalk that is there today. ASSUMED: one jaywalk line every ~150 m. The graph from 01 is kept as
  ground_graph_osm.graphml and the links are always rebuilt from it.
Costs are bottom-up per site (wasl.business.site_cost). The audit (pass / reject + evidence) is a separate,
written step: data/processed/audit_notes.json, checked on Esri World Imagery crops and our dashcam clips.
"""
import json, math, sys, xml.etree.ElementTree as ET
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
from pyproj import Transformer
from shapely import wkt
from shapely.geometry import LineString, MultiPoint, Point
from shapely.ops import linemerge, unary_union, substring

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from wasl.business import site_cost  # noqa: E402

P = REPO / "data" / "processed"
CRS = "EPSG:32636"
TO_UTM = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
TO_WGS = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
station = json.loads((P / "station.json").read_text())
SX, SY = TO_UTM.transform(station["lon"], station["lat"])


def wgs(pt):
    lon, lat = TO_WGS.transform(*pt)
    return [round(lon, 7), round(lat, 7)]


def load_graph():
    g = nx.read_graphml(P / "ground_graph.graphml")
    G = nx.Graph()
    for n, d in g.nodes(data=True):
        G.add_node(n, x=float(d["x"]), y=float(d["y"]))
    for u, v, d in g.edges(data=True):
        L = float(d["length"])
        if G.has_edge(u, v) and G[u][v]["length"] <= L:
            continue
        G.add_edge(u, v, length=L, lts=int(float(d["lts"])), sq=d["sidewalk_quality"], hw=d["highway"],
                   cross=d["is_crossing"] == "True", geom=wkt.loads(d["geometry"]))
    return G


def south90_line():
    root = ET.parse(REPO / "data" / "raw" / "narges.osm").getroot()
    nd = {n.get("id"): (float(n.get("lon")), float(n.get("lat"))) for n in root.iter("node")}
    lines = []
    for w in root.iter("way"):
        t = {x.get("k"): x.get("v") for x in w.findall("tag")}
        if t.get("highway") in ("primary", "trunk") and t.get("name:en", t.get("name", "")).startswith("Al Tesein Southern") \
                and t.get("bridge") is None:
            lines.append(LineString([TO_UTM.transform(*nd[x.get("ref")]) for x in w.findall("nd") if x.get("ref") in nd]))
    merged = linemerge(unary_union(lines))
    parts = list(merged.geoms) if merged.geom_type == "MultiLineString" else [merged]
    # the carriageway passing closest to the station, as one long line
    return min(parts, key=lambda l: l.distance(Point(SX, SY)) - 1e-3 * l.length)


def flows(G, entrances, buildings):
    """Commuters on each street if everyone walks the shortest way to the nearest entrance."""
    xy = np.array([[G.nodes[n]["x"], G.nodes[n]["y"]] for n in G])
    ids = list(G)
    from scipy.spatial import cKDTree
    tree = cKDTree(xy)
    src = [ids[tree.query(TO_UTM.transform(*e))[1]] for e in entrances]
    W = nx.Graph((u, v, {"w": d["length"] * (1.0 if not d["cross"] else 3.0)}) for u, v, d in G.edges(data=True))
    dist, path = nx.multi_source_dijkstra(W, src, weight="w")
    flow = {}
    c = buildings.geometry.centroid
    for (x, y), com in zip(zip(c.x, c.y), buildings["est_commuters"]):
        if com <= 0:
            continue
        n = ids[tree.query((x, y))[1]]
        p = path.get(n)
        if not p:
            continue
        for a, b in zip(p, p[1:]):
            k = (min(a, b), max(a, b))
            flow[k] = flow.get(k, 0) + com
    return flow, dist, src, tree, ids


def trace_spines(G, flow, dist, n_spines=8, target_m=260):
    used, spines = set(), []
    order = sorted(flow.items(), key=lambda kv: -kv[1])
    for (a, b), f in order:
        if len(spines) >= n_spines:
            break
        if (a, b) in used or G[a][b]["cross"]:
            continue
        # walk outward (away from the station) along the busiest child edge
        near, far = (a, b) if dist.get(a, 1e9) < dist.get(b, 1e9) else (b, a)
        seq, length, cur, prev = [(near, far)], G[a][b]["length"], far, near
        while length < target_m:
            nxt = [(flow.get((min(cur, m), max(cur, m)), 0), m) for m in G[cur] if m != prev
                   and dist.get(m, 0) > dist.get(cur, 0) and not G[cur][m]["cross"]]
            if not nxt or max(nxt)[0] < 0.35 * f:
                break
            fm, m = max(nxt)
            seq.append((cur, m)); length += G[cur][m]["length"]; prev, cur = cur, m
        keys = [(min(u, v), max(u, v)) for u, v in seq]
        if length < 120 or any(k in used for k in keys):
            continue
        used.update(keys)
        coords = []
        for u, v in seq:
            gm = G[u][v]["geom"]
            cs = list(gm.coords)
            if Point(cs[0]).distance(Point(G.nodes[u]["x"], G.nodes[u]["y"])) > 1:
                cs = cs[::-1]
            coords += cs if not coords else cs[1:]
        sq = [G[u][v]["sq"] for u, v in seq]
        spines.append(dict(line=LineString(coords), flow=int(f), length=length,
                           ramps_share=sum(s == "fragmented_ramps" for s in sq) / len(sq),
                           arterial_share=sum(s == "arterial_exposed" for s in sq) / len(sq)))
    return spines


def sweep():
    G = load_graph()
    bld = gpd.read_file(P / "buildings_3d.gpkg")
    flow, dist, src, tree, ids = flows(G, station["entrances"], bld)
    cands = []
    # ---- crossings along South 90th
    road = south90_line()
    s0 = road.project(Point(SX, SY))
    streets = [(d["geom"], d) for u, v, d in G.edges(data=True) if d["lts"] <= 3 and not d["cross"]]
    sidx = __import__("shapely").STRtree([g for g, _ in streets])
    k = 0
    for off in range(-1050, 1051, 150):
        s = s0 + off
        if s < 5 or s > road.length - 5:
            continue
        p, q = road.interpolate(s - 5), road.interpolate(s + 5)
        tx, ty = (q.x - p.x) / 10, (q.y - p.y) / 10
        nx_, ny_ = -ty, tx
        c = road.interpolate(s)
        ends = []
        for sign in (1, -1):
            ray = LineString([(c.x, c.y), (c.x + sign * nx_ * 90, c.y + sign * ny_ * 90)])
            hits = []
            for i in sidx.query(ray):
                inter = streets[i][0].intersection(ray)
                for pt in getattr(inter, "geoms", [inter]):
                    if pt.geom_type == "Point" and Point(c).distance(pt) > 8:
                        hits.append(pt)
            if hits:
                ends.append(min(hits, key=lambda h: Point(c).distance(h)))
        if len(ends) < 2:
            continue
        line = LineString([ends[0], ends[1]])
        k += 1
        cid = f"X-{k:02d}"
        sc = site_cost("crossing", width_m=line.length)
        cands.append(dict(id=cid, category="crossing", subtype="jaywalk_arterial",
                          title=f"Signalised refuge crossing, South 90th, {abs(off)} m {'east' if off > 0 else 'west'} of the station"
                          if off else "Signalised refuge crossing, South 90th, at the station",
                          offset_m=off, width_m=round(line.length, 1), cost_egp=round(sc["total"], -3), bill=sc["items"],
                          civil_spec=sc["spec"], lat=wgs(line.centroid.coords[0])[1], lon=wgs(line.centroid.coords[0])[0],
                          coords_wgs84=[wgs(line.coords[0]), wgs(line.coords[1])],
                          target_funder="NUCA / National Authority for Tunnels (monorail) + adjacent commercial hubs"))
    # ---- shade + sidewalk spines
    spines = trace_spines(G, flow, dist)
    for i, sp in enumerate(spines, 1):
        L = sp["line"]
        mid = wgs(L.interpolate(0.5, normalized=True).coords[0])
        sc = site_cost("shade", length_m=L.length)
        cands.append(dict(id=f"SH-{i:02d}", category="shade", subtype="tree_canopy",
                          title=f"Shade corridor {i}: {L.length:.0f} m on a walking spine ({sp['flow']} commuters/day)",
                          length_m=round(L.length), walkers=sp["flow"], cost_egp=round(sc["total"], -3), bill=sc["items"],
                          civil_spec=sc["spec"], lat=mid[1], lon=mid[0], coords_wgs84=[wgs(c) for c in L.coords],
                          target_funder="Frontage developers / universities as sponsored shade"))
        if sp["ramps_share"] + sp["arterial_share"] >= 0.5:
            sc = site_cost("sidewalk", length_m=L.length)
            cands.append(dict(id=f"SW-{i:02d}", category="sidewalk", subtype="bollard_level_ramps",
                              title=f"Continuous sidewalk {i}: {L.length:.0f} m, bollards + level driveways",
                              length_m=round(L.length), walkers=sp["flow"], cost_egp=round(sc["total"], -3),
                              bill=sc["items"], civil_spec=sc["spec"], lat=mid[1], lon=mid[0],
                              coords_wgs84=[wgs(c) for c in L.coords], target_funder="NUCA street works + frontage owners"))
    # ---- scooter docks for far homes
    c = bld.geometry.centroid
    far = []
    for (x, y), com in zip(zip(c.x, c.y), bld["est_commuters"]):
        n = ids[tree.query((x, y))[1]]
        if com > 0 and dist.get(n, 0) >= 900:
            far.append((x, y, com))
    far = np.array(far)
    if len(far) >= 8:
        from scipy.cluster.vq import kmeans2
        rng = np.random.default_rng(0)
        pts = np.repeat(far[:, :2], np.maximum(1, (far[:, 2] / far[:, 2].mean()).round().astype(int)), axis=0)
        cent, lab = kmeans2(pts, 4, seed=1, minit="++")          # M-01..M-04: the original four (ids kept)
        # more sites for the optimizer to choose from (a facility-location candidate set): the centres of finer
        # demand clusterings, kept if at least 350 m from every site already chosen. Docks that serve the same
        # homes compete, which a one-at-a-time ranking can't see and a joint search can.
        for k_ in (8, 12):
            more, _ = kmeans2(pts, k_, seed=1, minit="++")
            for m in more:
                if np.min(np.hypot(*(cent - m).T)) >= 350:
                    cent = np.vstack([cent, m])
        low = [n for n in G if any(G[n][m]["lts"] <= 2 and not G[n][m]["cross"] for m in G[n])]
        from scipy.spatial import cKDTree
        lt = cKDTree([[G.nodes[n]["x"], G.nodes[n]["y"]] for n in low])
        # connectors keep off arterials: an LTS 4 street costs 8x its length (crossing one is still allowed)
        W = nx.Graph((u, v, {"w": d["length"] * (8.0 if d["lts"] >= 4 else 1.0)}) for u, v, d in G.edges(data=True)
                     if not d["cross"])
        for j, (cx, cy) in enumerate(cent, 1):
            dock = low[lt.query((cx, cy))[1]]
            try:
                d_, p_ = nx.multi_source_dijkstra(W, src, target=dock, weight="w")
            except nx.NetworkXNoPath:
                continue
            p_ = p_[::-1]                                  # dock -> station
            coords = []
            for a, b in zip(p_, p_[1:]):
                cs = list(G[a][b]["geom"].coords)
                if Point(cs[0]).distance(Point(G.nodes[a]["x"], G.nodes[a]["y"])) > 1:
                    cs = cs[::-1]
                coords += cs if not coords else cs[1:]
            L = LineString(coords)
            lts4 = sum(G[a][b]["length"] for a, b in zip(p_, p_[1:]) if G[a][b]["lts"] >= 4)
            sc = site_cost("micromobility", length_m=L.length)
            dp = wgs((G.nodes[dock]["x"], G.nodes[dock]["y"]))
            n_home = int(far[lab == j - 1][:, 2].sum()) if False else int(far[:, 2][np.argmin(
                ((far[:, None, :2] - cent[None]) ** 2).sum(-1), axis=1) == j - 1].sum())
            cands.append(dict(id=f"M-{j:02d}", category="micromobility", subtype="lts_safe_hub",
                              title=f"E-scooter dock {j} + {L.length:.0f} m protected connector to the station",
                              length_m=round(L.length), lts4_m=round(lts4), far_commuters=n_home, cost_egp=round(sc["total"], -3),
                              bill=sc["items"], civil_spec=sc["spec"], lat=dp[1], lon=dp[0],
                              coords_wgs84=[wgs(L.coords[0]), wgs(L.coords[-1])], connector_wgs84=[wgs(x) for x in L.coords],
                              target_funder="Scooter operators (Rabbit / Baddel) + NUCA for the connector"))
    # ---- compound gates facing the station
    comp = gpd.read_file(P / "compounds.gpkg")
    pub = [d["geom"] for u, v, d in G.edges(data=True) if not d["cross"]]
    pidx = __import__("shapely").STRtree(pub)
    W = nx.Graph((u, v, {"w": d["length"]}) for u, v, d in G.edges(data=True) if not d["cross"])
    dW = nx.multi_source_dijkstra_path_length(W, src, weight="w")
    gnodes = nx.read_graphml(P / "ground_graph.graphml").nodes(data=True)
    k = 0
    for row in comp.itertuples():
        inside = bld[bld["compound_id"] == row.compound_id]
        com = int(inside["est_commuters"].sum())
        if com < 40:
            continue
        gates = [n for n, d in gnodes if d.get("compound_id") == row.compound_id and n in dW]
        best_now = min([dW[n] for n in gates], default=float("inf"))
        ring = row.geometry.exterior if row.geometry.geom_type == "Polygon" else max(row.geometry.geoms, key=lambda g: g.area).exterior
        samples = [ring.interpolate(t, normalized=True) for t in np.linspace(0, 1, 120, endpoint=False)]
        samples.sort(key=lambda p: p.distance(Point(SX, SY)))
        for p in samples[:40]:
            hit = pidx.query_nearest(p, max_distance=12)
            if len(hit):
                spot = pub[hit[0]].interpolate(pub[hit[0]].project(p))
                n = ids[tree.query((spot.x, spot.y))[1]]
                gain = best_now - (dW.get(n, 1e9) + p.distance(row.geometry.centroid) * 0.5)
                if gain > 150:
                    k += 1
                    sc = site_cost("gate")
                    w = wgs((p.x, p.y))
                    cands.append(dict(id=f"G-{k:02d}", category="gate", subtype="station_side_gate",
                                      title=f"New station-side gate, compound {row.compound_id} ({com} commuters)",
                                      compound_id=row.compound_id, commuters=com, walk_saved_m=round(gain) if math.isfinite(gain) else None, has_gate_today=math.isfinite(best_now),
                                      cost_egp=round(sc["total"], -3), bill=sc["items"], civil_spec=sc["spec"],
                                      lat=w[1], lon=w[0], coords_wgs84=[w],
                                      target_funder="Compound owners' association (NUCA approval)"))
                break
    out = dict(station=station, candidates=cands)
    (P / "candidates_sweep.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    feats = [dict(type="Feature", properties=dict(id=c["id"]),
                  geometry=dict(type="LineString", coordinates=c.get("connector_wgs84") or c["coords_wgs84"])
                  if len(c.get("connector_wgs84") or c["coords_wgs84"]) > 1 else
                  dict(type="Point", coordinates=c["coords_wgs84"][0])) for c in cands]
    (P / "candidates_sweep.geojson").write_text(json.dumps(dict(type="FeatureCollection", features=feats)))
    from collections import Counter
    print("candidates:", dict(Counter(c["category"] for c in cands)))
    for c in cands:
        print(c["id"], c["title"], "EGP", f"{c['cost_egp']:,.0f}", c.get("width_m") or c.get("length_m") or "")


def crops():
    import subprocess
    sw = json.loads((P / "candidates_sweep.json").read_text())
    for c in sw["candidates"]:
        pts = c.get("connector_wgs84") or c["coords_wgs84"]
        lon = np.mean([p[0] for p in pts]); lat = np.mean([p[1] for p in pts])
        ext = max(60.0, 0.6 * max(math.dist(TO_UTM.transform(*a), TO_UTM.transform(*b)) for a in pts for b in pts)) \
            if len(pts) > 1 else 90.0
        z = 19 if ext <= 120 else (18 if ext <= 350 else 17)
        name = f"cand_{c['id']}"
        subprocess.run([sys.executable, str(REPO / "scripts" / "sat_tiles.py"), str(lat), str(lon), str(ext), str(z), name],
                       check=True, capture_output=True)
        one = dict(type="FeatureCollection", features=[dict(type="Feature", properties=dict(id=c["id"]), geometry=(
            dict(type="LineString", coordinates=pts) if len(pts) > 1 else dict(type="Point", coordinates=pts[0])))])
        tmp = P / f"_one_{c['id']}.geojson"
        tmp.write_text(json.dumps(one))
        subprocess.run([sys.executable, str(REPO / "scripts" / "_osm_overlay.py"), name, str(tmp)], check=True,
                       capture_output=True)
        tmp.unlink()
        print("crop", name)


def merge():
    sw = json.loads((P / "candidates_sweep.json").read_text())
    notes = json.loads((P / "audit_notes.json").read_text())
    out = []
    for c in sw["candidates"]:
        n = notes.get(c["id"])
        if n is None:
            continue                                   # not audited: not in the file
        c = dict(c)
        c["audit_pass"] = bool(n["pass"])
        c["audit_evidence"] = n["evidence"]
        if not c["audit_pass"]:
            c["cost_egp"] = None
        c.pop("connector_wgs84", None) if c["category"] != "micromobility" else None
        out.append(c)
    station_out = dict(sw["station"])
    (P / "audited_candidates.json").write_text(json.dumps(dict(station=station_out, candidates=out), indent=1,
                                                          ensure_ascii=False))
    print(f"audited_candidates.json: {sum(c['audit_pass'] for c in out)} pass, {sum(not c['audit_pass'] for c in out)} rejected")


def jaywalks():
    import shutil
    src, dst = P / "ground_graph_osm.graphml", P / "ground_graph.graphml"
    if not src.exists():
        shutil.copy(dst, src)
    g = nx.read_graphml(src)
    sw = json.loads((P / "candidates_sweep.json").read_text(encoding="utf-8"))
    streets = [(u, v, k, wkt.loads(d["geometry"])) for u, v, k, d in g.edges(keys=True, data=True)
               if d.get("is_crossing") != "True"]
    added = 0

    def split_at(pt, tag):
        nonlocal streets
        best = min(streets, key=lambda e: e[3].distance(pt))
        u, v, k, geom = best
        if geom.distance(pt) > 2:
            return None
        for n in (u, v):
            if math.dist((float(g.nodes[n]["x"]), float(g.nodes[n]["y"])), (pt.x, pt.y)) <= 1.0:
                return n
        at = geom.project(pt)
        new = f"jw-{tag}"
        g.add_node(new, x=str(pt.x), y=str(pt.y), is_gate="False", compound_id="")
        d = dict(g[u][v][k])
        L = float(d["length"])
        first, second = substring(geom, 0, at), substring(geom, at, geom.length)
        for a, b, part in ((u, new, first), (new, v, second)):
            dd = dict(d, length=str(round(L * part.length / geom.length, 2)), geometry=part.wkt)
            g.add_edge(a, b, **dd)
            g.add_edge(b, a, **dict(dd, geometry=LineString(part.coords[::-1]).wkt))
        # remove both directions of the old street
        for a, b in ((u, v), (v, u)):
            for kk in [kk for kk, dd in g[a][b].items() if dd.get("geometry") in (geom.wkt,
                                                                                 LineString(geom.coords[::-1]).wkt)]:
                g.remove_edge(a, b, kk)
        streets = [e for e in streets if not (e[0] == u and e[1] == v and e[2] == k) and
                   not (e[0] == v and e[1] == u)]
        streets += [(u, new, 0, first), (new, v, 0, second)]
        return new

    for c in sw["candidates"]:
        if c["category"] != "crossing":
            continue
        a, b = (Point(TO_UTM.transform(*p)) for p in c["coords_wgs84"])
        na, nb = split_at(a, c["id"] + "-a"), split_at(b, c["id"] + "-b")
        if na is None or nb is None or na == nb:
            print("no jaywalk at", c["id"]); continue
        line = LineString([(float(g.nodes[na]["x"]), float(g.nodes[na]["y"])),
                           (float(g.nodes[nb]["x"]), float(g.nodes[nb]["y"]))])
        d = dict(highway="footway", lts="4", is_arterial="True", is_stairs="False",
                 sidewalk_quality="arterial_exposed", is_crossing="True", crossing_type="jaywalk",
                 crossing_width_m=str(round(line.length, 1)), osmid=f"sweep-jaywalk-{c['id']}",
                 length=str(round(line.length, 2)))
        g.add_edge(na, nb, geometry=line.wkt, **d)
        g.add_edge(nb, na, geometry=LineString(line.coords[::-1]).wkt, **d)
        added += 1
    nx.write_graphml(g, dst)
    print(f"ground_graph.graphml: {added} baseline jaywalk links added (from ground_graph_osm.graphml)")


if __name__ == "__main__":
    {"sweep": sweep, "crops": crops, "merge": merge, "jaywalks": jaywalks}[sys.argv[1]]()
