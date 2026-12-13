"""Contract A from real data: GlobalBuildingAtlas heights + the OSM street network around Narges station.

    python scripts/01_clip_gba_and_osm.py            # writes data/processed/{buildings_3d.gpkg, ground_graph.graphml,
                                                     #   existing_overpasses.gpkg, station.json, compounds.gpkg}

Inputs (data/raw): GBA layer 1.shp (the hackathon's GlobalBuildingAtlas tiles, EPSG:3857) and narges.osm
(OpenStreetMap extract, 2026-12-04). The audited candidates come from scripts/02_corridor_sweep.py.

Streets (ground_graph.graphml, EPSG:32636)
  * every OSM way with a walkable/drivable highway tag, split at the nodes ways share
  * dropped: highway=construction, anything elevated (bridge=yes/viaduct or layer > 0: the monorail, flyovers,
    footbridges), the stairs that only lead up to a footbridge, and private compound roads (access=private/no)
  * LTS from the highway type: footway/path/pedestrian/steps 1, residential/service/unclassified/living_street 2,
    tertiary 3, secondary/primary/trunk (+ links) 4
  * sidewalk_quality: steps -> stairs_blocked, LTS 4 -> arterial_exposed, mapped footways -> continuous, and
    residential/service/tertiary streets -> fragmented_ramps. ASSUMED from our dashcam clips C, G, H (garage ramps
    and cars on the sidewalk on every internal street we drove); a street-by-street survey would refine it.
  * OSM crossing ways (footway=crossing) that touch an LTS 4 road are crossing links: "signalized" when OSM tags a
    signal on them, else "jaywalk" (an unsignalised zebra over three or more fast lanes)
Compounds: connected groups of private roads longer than 150 m that meet a public street at least once. The
  compound is the area within 35 m of its roads; its gates are the nodes where its roads meet public streets
  (is_gate, compound_id). A group that never meets a public street (on the imagery: a construction yard on the
  eastern arterial) is not treated as a compound.
Buildings (buildings_3d.gpkg): GBA footprints whose centroid is within 1,550 m of the station, height >= 2.5 m and
  area >= 30 m2. floors = round(height / 3.3), 1-20. Residents = floors x area x 0.8 (net/gross) / 40 m2 per person
  (ASSUMED: a 160 m2 New Cairo flat for a 4-person household); est_commuters = residents x 0.33 (team share).
  Buildings inside an OSM non-residential area or tagged non-residential in OSM get est_commuters = 0 (they still
  cast shade).
Existing overpasses: the station's two elevated walkways + their stairs, as one stairs-only crossing of South
  90th (kind station_concourse), and any other pedestrian bridge in the area.
"""
import json, math, xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import pyogrio
from pyproj import Transformer
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

REPO = Path(__file__).resolve().parents[1]
RAW, OUT = REPO / "data" / "raw", REPO / "data" / "processed"
GBA = RAW / "gba" / "extracted" / "MAPS CAIRO 3D" / "Cairo Layers" / "1.shp"
CRS = "EPSG:32636"
ST_LAT, ST_LON, RADIUS = 30.025453, 31.459884, 1550.0
OSM, NAME = RAW / "narges.osm", "Narges Monorail Station"
KEEP_M = 1900.0                     # streets a little past the radius, so edge homes still route
TO_UTM = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)

LTS = {**{h: 1 for h in ("footway", "path", "pedestrian", "steps", "cycleway")},
       **{h: 2 for h in ("residential", "service", "unclassified", "living_street")},
       **{h: 3 for h in ("tertiary", "tertiary_link")},
       **{h: 4 for h in ("secondary", "secondary_link", "primary", "primary_link", "trunk", "trunk_link")}}
PRIVATE = {"private", "no"}
NON_RES_BUILDING = {"commercial", "office", "retail", "school", "hospital", "university", "college", "mosque",
                    "church", "hotel", "industrial", "warehouse", "public", "civic", "government", "kindergarten",
                    "train_station", "transportation", "supermarket", "service", "garage", "garages", "stadium",
                    "sports_hall", "construction", "religious"}
NON_RES_AREA = {("landuse", "commercial"), ("landuse", "retail"), ("landuse", "industrial"), ("landuse", "construction"),
                ("amenity", "school"), ("amenity", "hospital"), ("amenity", "university"), ("amenity", "college"),
                ("amenity", "place_of_worship"), ("amenity", "bus_station"), ("leisure", "stadium"),
                ("leisure", "sports_centre"), ("leisure", "resort"), ("railway", "station")}


def elevated(t):
    try:
        layer = int(float(t.get("layer", "0")))
    except ValueError:
        layer = 0
    return t.get("bridge") in ("yes", "viaduct") or layer > 0


def parse_osm():
    root = ET.parse(OSM).getroot()
    nodes, ntags = {}, {}
    for n in root.iter("node"):
        nodes[n.get("id")] = (float(n.get("lon")), float(n.get("lat")))
        t = {x.get("k"): x.get("v") for x in n.findall("tag")}
        if t:
            ntags[n.get("id")] = t
    ways = []
    for w in root.iter("way"):
        refs = [x.get("ref") for x in w.findall("nd") if x.get("ref") in nodes]
        if len(refs) >= 2:
            ways.append((w.get("id"), refs, {x.get("k"): x.get("v") for x in w.findall("tag")}))
    return nodes, ntags, ways


def utm(lonlat):
    return TO_UTM.transform(*lonlat)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    nodes, ntags, ways = parse_osm()
    sx, sy = TO_UTM.transform(ST_LON, ST_LAT)
    xy = {k: TO_UTM.transform(*v) for k, v in nodes.items()}
    near = lambda k: math.hypot(xy[k][0] - sx, xy[k][1] - sy) <= KEEP_M

    hw_ways = [(i, r, t) for i, r, t in ways if t.get("highway") in LTS and t.get("area") != "yes"]
    elev_nodes = {k for _, r, t in hw_ways if elevated(t) for k in r}
    # stairs whose top lands on an elevated way only lead up to a footbridge
    up_steps = {i for i, r, t in hw_ways if t["highway"] == "steps" and not elevated(t) and set(r) & elev_nodes}
    ground = [(i, r, t) for i, r, t in hw_ways if not elevated(t) and i not in up_steps]
    public = [(i, r, t) for i, r, t in ground if t.get("access") not in PRIVATE]
    private = [(i, r, t) for i, r, t in ground if t.get("access") in PRIVATE]

    # ---- compounds: groups of private roads; gates where they meet public streets
    pub_nodes = {k for _, r, _ in public for k in r}
    parent = {}
    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for _, r, _ in private:
        for k in r[1:]:
            parent[find(k)] = find(r[0])
    groups = defaultdict(list)
    for w in private:
        groups[find(w[1][0])].append(w)
    compounds, gate_of = [], {}
    for g in groups.values():
        lines = [LineString([xy[k] for k in r]) for _, r, _ in g]
        if sum(l.length for l in lines) < 150:
            continue                                   # a driveway, not a compound
        gates = sorted({k for _, r, _ in g for k in r if k in pub_nodes})
        if not gates:
            continue                                   # no way onto a public street: a yard or site, not a gated
                                                       # compound; its buildings route from the nearest street
        cid = f"C-{len(compounds) + 1:02d}"
        poly = unary_union([l.buffer(35) for l in lines])
        for k in gates:
            gate_of[k] = cid
        compounds.append(dict(compound_id=cid, n_gates=len(gates), road_m=round(sum(l.length for l in lines)),
                              geometry=poly))
    comp = gpd.GeoDataFrame(compounds, crs=CRS) if compounds else gpd.GeoDataFrame(
        columns=["compound_id", "n_gates", "road_m", "geometry"], crs=CRS)

    # ---- street graph: split public ways where they share nodes
    use = defaultdict(int)
    for _, r, _ in public:
        for k in r:
            use[k] += 1
        use[r[0]] += 1; use[r[-1]] += 1
    for k in gate_of:                                  # a compound road joins here: split the public way
        use[k] += 1
    lts4_nodes = {k for _, r, t in public if LTS[t["highway"]] == 4 for k in r}
    signal_nodes = {k for k, t in ntags.items() if t.get("highway") == "traffic_signals"
                    or t.get("crossing") in ("traffic_signals",) or t.get("crossing:signals") == "yes"}
    G = nx.MultiDiGraph(crs=CRS)
    n_cross = defaultdict(int)
    for wid, r, t in public:
        h = t["highway"]
        if not any(near(k) for k in r):
            continue
        cuts = [0] + [j for j in range(1, len(r) - 1) if use[r[j]] > 1] + [len(r) - 1]
        is_cross = t.get("footway") == "crossing" and bool(set(r) & lts4_nodes)
        for a, b in zip(cuts, cuts[1:]):
            seg = r[a:b + 1]
            geom = LineString([xy[k] for k in seg])
            if geom.length < 0.5:
                continue
            lts = LTS[h]
            if h == "steps":
                sq = "stairs_blocked"
            elif lts == 4:
                sq = "arterial_exposed"
            elif lts == 1:
                sq = "continuous"
            else:
                sq = "fragmented_ramps"
            d = dict(highway=h, lts=lts, is_arterial=lts == 4, is_stairs=h == "steps", sidewalk_quality=sq,
                     is_crossing=False, crossing_type="", crossing_width_m=0.0, osmid=wid)
            if is_cross:
                ctype = "signalized" if (t.get("crossing") == "traffic_signals" or set(seg) & signal_nodes) else "jaywalk"
                d.update(is_crossing=True, crossing_type=ctype, crossing_width_m=round(geom.length, 1),
                         lts=4 if ctype == "jaywalk" else 2, is_arterial=ctype == "jaywalk",
                         sidewalk_quality="arterial_exposed" if ctype == "jaywalk" else "continuous")
                n_cross[ctype] += 1
            for k in (seg[0], seg[-1]):
                if k not in G:
                    G.add_node(k, x=xy[k][0], y=xy[k][1], is_gate=k in gate_of, compound_id=gate_of.get(k, ""))
            G.add_edge(seg[0], seg[-1], length=round(geom.length, 2), geometry=geom, **d)
            G.add_edge(seg[-1], seg[0], length=round(geom.length, 2), geometry=LineString(geom.coords[::-1]), **d)
    # keep the biggest connected piece (plus nothing else: islands can't reach the station anyway)
    und = nx.Graph(G)
    main_cc = max(nx.connected_components(und), key=len)
    G = G.subgraph(main_cc).copy()
    # a compound whose gates all fell outside the main network can't reach the station either: not a compound
    reach = {d["compound_id"] for _, d in G.nodes(data=True) if d.get("is_gate")}
    if len(comp):
        dropped = sorted(set(comp["compound_id"]) - reach)
        comp = comp[comp["compound_id"].isin(reach)].copy()
        if dropped:
            print("compounds with no gate on the main network (not treated as compounds):", dropped)
    out = nx.MultiDiGraph(crs=CRS)
    for n, dd in G.nodes(data=True):
        out.add_node(n, **{k: str(v) for k, v in dd.items()})
    for u, v, dd in G.edges(data=True):
        out.add_edge(u, v, **{k: (val.wkt if k == "geometry" else str(val)) for k, val in dd.items()})
    nx.write_graphml(out, OUT / "ground_graph.graphml")
    (OUT / "ground_graph_osm.graphml").unlink(missing_ok=True)   # 02 jaywalks rebuilds it from this graph
    print(f"graph: {G.number_of_nodes()} nodes, {G.number_of_edges() // 2} streets, crossings {dict(n_cross)}, "
          f"gates {sum(1 for n in G if G.nodes[n]['is_gate'])}, compounds {len(comp)}")

    # ---- existing overpasses: each elevated footway group + its stairs, ground end to ground end
    foot_elev = [(i, r, t) for i, r, t in hw_ways if elevated(t) and t["highway"] in ("footway", "path", "pedestrian")]
    steps = [(i, r, t) for i, r, t in hw_ways if i in up_steps]
    E = nx.Graph()
    for _, r, t in foot_elev + steps:
        for a, b in zip(r, r[1:]):
            E.add_edge(a, b, w=math.dist(xy[a], xy[b]))
    ground_nodes = {k for _, r, _ in ground for k in r}
    overpasses, entrances, station_sides = [], [], []
    for cc in nx.connected_components(E):
        ends = [k for k in cc if k in ground_nodes and k not in elev_nodes]
        if len(ends) < 1:
            continue
        if min(Point(xy[k]).distance(Point(sx, sy)) for k in ends) < 120:
            # one of the station's walkways: its stairs are entrances on that side of South 90th
            entrances += [list(nodes[k]) for k in ends]
            station_sides.append(min(ends, key=lambda k: Point(xy[k]).distance(Point(sx, sy))))
            continue
        if len(ends) < 2:
            continue
        a, b = max(((p, q) for p in ends for q in ends if p < q), key=lambda pq: math.dist(xy[pq[0]], xy[pq[1]]))
        path = nx.shortest_path(E.subgraph(cc), a, b, weight="w")
        line = LineString([xy[k] for k in path])
        overpasses.append(dict(overpass_id=f"FB-{len(overpasses) + 1:02d}", kind="footbridge", is_stairs=True,
                               length_m=round(line.length, 1), geometry=line))
    # OSM maps the north and south station walkways separately; the concourse joins them over the road.
    # ASSUMED: the concourse can be crossed without a ticket (stairs up, across, stairs down).
    if len(station_sides) >= 2:
        a, b = sorted(station_sides, key=lambda k: xy[k][1])[0], sorted(station_sides, key=lambda k: xy[k][1])[-1]
        line = LineString([xy[a], (sx, sy), xy[b]])
        overpasses.append(dict(overpass_id=f"FB-{len(overpasses) + 1:02d}", kind="station_concourse",
                               is_stairs=True, length_m=round(line.length + 2 * 9.0, 1), geometry=line))
    ov = gpd.GeoDataFrame(overpasses, crs=CRS) if overpasses else gpd.GeoDataFrame(
        columns=["overpass_id", "kind", "is_stairs", "length_m", "geometry"], crs=CRS)
    ov.to_file(OUT / "existing_overpasses.gpkg", driver="GPKG")
    print("overpasses:", [(o["overpass_id"], o["kind"], o["length_m"]) for o in overpasses])

    # ---- buildings
    tb = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    mx, my = tb.transform(ST_LON, ST_LAT)
    r_m = RADIUS / math.cos(math.radians(ST_LAT)) * 1.05
    gba = pyogrio.read_dataframe(GBA, bbox=(mx - r_m, my - r_m, mx + r_m, my + r_m))
    gba = gba.set_crs("EPSG:3857", allow_override=True).to_crs(CRS)
    gba = gba[gba.geometry.centroid.distance(Point(sx, sy)) <= RADIUS]
    gba["area_m2"] = gba.geometry.area
    gba = gba[(gba["height"] >= 2.5) & (gba["area_m2"] >= 30)].copy()
    # non-residential: OSM-tagged buildings or areas
    nonres = []
    for _, r, t in ways:
        if r[0] != r[-1] or len(r) < 4:
            continue
        tag_hit = (t.get("building") in NON_RES_BUILDING or any((k, v) in NON_RES_AREA for k, v in t.items())
                   or ("amenity" in t and "building" in t))
        if tag_hit:
            nonres.append(Point(0, 0).buffer(0) if False else
                          __import__("shapely.geometry", fromlist=["Polygon"]).Polygon([xy[k] for k in r]).buffer(0))
    nonres_u = unary_union(nonres) if nonres else None
    cen = gba.geometry.centroid
    is_nonres = cen.within(nonres_u) if nonres_u is not None else np.zeros(len(gba), bool)
    floors = np.clip(np.round(gba["height"] / 3.3), 1, 20).astype(int)
    residents = floors * gba["area_m2"] * 0.8 / 40.0
    gba["floors"] = floors
    gba["est_commuters"] = np.where(is_nonres, 0, np.round(residents * 0.33)).astype(int)
    gba["height_m"] = gba["height"].astype(float)
    gba["height_var"] = gba["var"].astype(float)
    gba["source_layer"] = "GlobalBuildingAtlas"
    gba["bldg_id"] = gba["id"].astype(str)
    gba["compound_id"] = None
    if len(comp):
        j = gpd.sjoin(gpd.GeoDataFrame(geometry=cen, crs=CRS), comp[["compound_id", "geometry"]],
                      predicate="within", how="left")
        j = j[~j.index.duplicated()]
        gba["compound_id"] = j["compound_id"].where(j["compound_id"].notna(), None)
    gba["non_residential"] = is_nonres.values if hasattr(is_nonres, "values") else is_nonres
    cols = ["bldg_id", "height_m", "height_var", "area_m2", "floors", "est_commuters", "source_layer", "compound_id",
            "non_residential", "geometry"]
    gba[cols].to_file(OUT / "buildings_3d.gpkg", driver="GPKG")
    comp.to_file(OUT / "compounds.gpkg", driver="GPKG")
    print(f"buildings: {len(gba)} (non-residential {int(gba['non_residential'].sum())}), commuters "
          f"{int(gba['est_commuters'].sum())}, in compounds {int(gba['compound_id'].notna().sum())}, "
          f"median height {gba['height_m'].median():.1f} m")
    (OUT / "station.json").write_text(json.dumps(dict(
        name=NAME, lat=ST_LAT, lon=ST_LON, radius_m=RADIUS,
        entrances=[[round(a, 7), round(b, 7)] for a, b in entrances]), indent=1))
    print("station entrances:", entrances)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--osm", type=Path); ap.add_argument("--lat", type=float); ap.add_argument("--lon", type=float)
    ap.add_argument("--name"); ap.add_argument("--out", type=Path)
    ap.add_argument("--gba", type=Path, help="a pre-clipped building layer (EPSG:3857), faster than the Cairo tile")
    a = ap.parse_args()
    OSM, NAME, OUT, GBA = a.osm or OSM, a.name or NAME, a.out or OUT, a.gba or GBA
    ST_LAT, ST_LON = a.lat or ST_LAT, a.lon or ST_LON
    main()
