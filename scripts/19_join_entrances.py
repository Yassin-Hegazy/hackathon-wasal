"""Join each station entrance to the street it stands on.

    python scripts/19_join_entrances.py            # data/processed/ground_graph.graphml (kept: ground_graph_before_join.graphml)

OpenStreetMap ends the south stairs of Narges station 3 m from the frontage road and never joins the two, so the
model sent everyone living south of the station on a detour of up to 4 minutes. Dashcam clip F (frames 88-97) shows
the El-Narges entrance at street level on the strip between South 90th and that frontage road, with no fence.

Rule, for every entrance in station.json: if a street it is not already joined to passes within MAX_M metres, split
that street at the nearest point and add a footway link of that length. The link may not cross another street.
"""
import argparse, json, shutil
from pathlib import Path

import networkx as nx
import numpy as np
from pyproj import Transformer
from shapely import wkt
from shapely.geometry import LineString, Point
from shapely.ops import substring

MAX_M = 12.0
REPO = Path(__file__).resolve().parents[1]
UTM = Transformer.from_crs(4326, 32636, always_xy=True)


def join(data_dir: Path) -> list:
    path, keep = data_dir / "ground_graph.graphml", data_dir / "ground_graph_before_join.graphml"
    if not keep.exists():
        shutil.copy(path, keep)
    g = nx.read_graphml(keep)
    xy = {n: (float(d["x"]), float(d["y"])) for n, d in g.nodes(data=True)}
    out = []
    for lon, lat in json.loads((data_dir / "station.json").read_text(encoding="utf-8")).get("entrances", []):
        p = Point(UTM.transform(lon, lat))
        node = min(xy, key=lambda n: p.distance(Point(xy[n])))
        if p.distance(Point(xy[node])) > 2:
            continue
        here = Point(xy[node])
        edges = {}
        for u, v, k, d in g.edges(keys=True, data=True):
            if node in (u, v) or d["is_stairs"] == "True" or d["is_crossing"] == "True" or d["highway"] in ("footway", "path"):
                continue
            geom = wkt.loads(d["geometry"])
            gap = geom.distance(here)
            if gap <= MAX_M and frozenset((u, v)) not in edges:
                edges[frozenset((u, v))] = (gap, u, v, geom)
        for gap, u, v, geom in sorted(edges.values(), key=lambda q: q[0])[:1]:
            at = geom.project(here)
            spot = geom.interpolate(at)
            link = LineString([here, spot])
            cut = [1 for a, b, d in g.edges(data=True) if node not in (a, b) and frozenset((a, b)) != frozenset((u, v))
                   and d["is_crossing"] != "True" and link.crosses(wkt.loads(d["geometry"]))]
            if cut or nx.has_path(g, node, u) and nx.shortest_path_length(g.to_undirected(), node, u, weight=None) == 1:
                continue
            new = f"join-{node}"
            g.add_node(new, x=str(spot.x), y=str(spot.y), is_gate="False", compound_id="")
            xy[new] = (spot.x, spot.y)
            for a, b in ((u, v), (v, u)):
                for k in list(g[a].get(b, {})):
                    d = dict(g[a][b][k])
                    line = wkt.loads(d["geometry"])
                    if abs(line.length - geom.length) > 0.5 or line.distance(spot) > 0.5:
                        continue
                    s = line.project(spot)
                    g.remove_edge(a, b, k)
                    for x, y, part in ((a, new, substring(line, 0, s)), (new, b, substring(line, s, line.length))):
                        if part.length > 0.01:
                            g.add_edge(x, y, **{**d, "length": str(round(part.length, 2)), "geometry": part.wkt})
            foot = dict(highway="footway", lts="1", is_arterial="False", is_stairs="False", sidewalk_quality="continuous",
                        is_crossing="False", crossing_type="", crossing_width_m="0.0", osmid="join", length=str(round(gap, 2)))
            g.add_edge(node, new, geometry=link.wkt, **foot)
            g.add_edge(new, node, geometry=LineString(link.coords[::-1]).wkt, **foot)
            out.append((node, round(gap, 1)))
    nx.write_graphml(g, path)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=REPO / "data" / "processed")
    print("joined (entrance node, metres):", join(ap.parse_args().data_dir))
