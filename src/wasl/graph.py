"""The street network and how long each street *feels* to walk.

THE COST OF ONE STREET SEGMENT (edge), in perceived minutes
-----------------------------------------------------------
    cost = walking time x (1 + penalty) + fixed waits + crossing risk

* walking time  = length / speed of the persona (75 m/min on foot, 51.67 m/min in
  a wheelchair, 233.3 m/min on a scooter).
* penalty       = how much worse than a perfect street this one feels. It adds up:
      heat      - only at 13:30, and only for the unshaded part of the street
      sidewalk  - broken or exposed sidewalk (0 = continuous, 1 = ramps/stairs)
      social    - feeling unsafe (harassment, empty lots), full strength at night
      dogs      - stray dogs, full strength at night
  Each part = how much this persona cares (level 1/3/5 x a unit) x how bad the
  street is (0-1). The total is capped at 2.5, so a street never feels more than
  3.5x its real walking time.
* fixed waits   = 0.4 min at a signal, 1.5 min waiting for a gap to jaywalk.
* crossing risk = extra minutes for every jaywalk link a persona uses (10 min for
  a woman walking in the evening, 0 for a captive rider: they jaywalk anyway, so
  we count their jaywalks instead, as crash risk).

Some edges are simply left out of a persona's network ("blocked"): jaywalking for
choice riders, wheelchairs and scooters; stairs for
wheelchairs; grave social danger for a woman walking at 19:30. We never use
infinite costs.

Two streets can join the same two corners (a jaywalk link right under a
footbridge). We keep both, and routing picks whichever is cheapest *for that
persona*: the jaywalk for a captive rider, the footbridge for a choice rider.

All the numbers live in params.py.
"""

import copy
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import json
import math
import warnings

import geopandas as gpd
import networkx as nx
import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely import STRtree, wkt
from shapely.geometry import LineString, Point
from shapely.ops import substring

from wasl.params import BLOCK, Params

CRS = "EPSG:32636"
_TO_UTM = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)


# ---------------------------------------------------------------------------
# Network: plain numpy arrays, one slot per edge (the "edge index")
# ---------------------------------------------------------------------------

@dataclass
class Network:
    # Nodes (index 0..n-1)
    node_ids: list               # original graphml ids
    xy: np.ndarray               # (n, 2) meters, EPSG:32636
    is_gate: np.ndarray          # (n,) bool
    station: int                 # node index of the station (its first entrance)
    # Edges (index 0..m-1). Undirected; one pair of nodes may have several parallel links.
    u: np.ndarray
    v: np.ndarray
    length: np.ndarray           # meters walked (curb-to-curb width for crossings)
    lts: np.ndarray              # 1-4
    is_arterial: np.ndarray
    is_stairs: np.ndarray
    sidewalk: np.ndarray         # sidewalk_quality strings
    is_crossing: np.ndarray
    crossing_type: np.ndarray    # "jaywalk" | "footbridge" | "signalized" | ""
    social: np.ndarray           # safety score 0-10 (10 = safe)
    dogs: np.ndarray
    sigma: dict                  # time -> shaded share 0-1 per edge
    geoms: list                  # shapely LineStrings, for snapping fixes
    # Which walled compound each gate node opens (str, "" for none). None if the
    # graph carries no compound_id at all (compound data missing).
    gate_compound: np.ndarray = None
    zones: gpd.GeoDataFrame = None   # safety zones in use, to score new edges
    edge_tree: STRtree = field(default=None, repr=False)
    node_tree: cKDTree = field(default=None, repr=False)
    # Filled by prepare_network: the node each snapped point landed on, keyed by
    # rounded (lon, lat), and footbridges that could not be placed (with why).
    snapped: dict = field(default_factory=dict)
    footbridge_errors: list = field(default_factory=list)
    # Nodes 0..n_graph_nodes-1 come from the graph file; split nodes follow.
    # Buildings snap to graph nodes only, so the no-fix baseline doesn't depend on
    # which candidates happen to be in the file.
    n_graph_nodes: int = None
    # Station entrances (node indices): every route may end at any of them. Empty
    # = none given in the file, so the station is the single node `station`.
    entrances: np.ndarray = field(default_factory=lambda: np.array([], dtype=int))
    entrance_errors: list = field(default_factory=list)
    # OSM highway type per edge ("footbridge" for the ones added from the overpasses
    # file): sets how wide a strip of street the shadows are measured on.
    highway: np.ndarray = None
    # Filled when load_network computes building shadows: {time: shadow polygons}
    # and {time: shadows.Sun}, for the exports. None when shadows are off.
    shadows: dict = field(default=None, repr=False)
    suns: dict = None
    transit_stops: tuple = ()
    scooter_hubs: tuple = ()
    grade: np.ndarray = None     # |slope| per edge, filled by load_network when params.terrain

    @property
    def sources(self) -> list:
        """Where routes end: every station entrance, or the station node."""
        return [int(i) for i in self.entrances] if len(self.entrances) else [self.station]

    @property
    def n_nodes(self):
        return len(self.node_ids)

    @property
    def n_edges(self):
        return len(self.u)


# graphml (as saved by OSMnx) stores every value as a string: convert back.
def _to_bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return bool(value)


def clean_id(value) -> str:
    """A missing id read back from graphml or a GeoPackage (None, NaN, "None") -> ""."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    value = str(value).strip()
    return "" if value.lower() in ("", "none", "nan", "null") else value


_BOOL_ATTRS = ("is_arterial", "is_stairs", "is_crossing")
_FLOAT_ATTRS = ("length", "crossing_width_m", "sigma_08", "sigma_13", "sigma_19")
_DEFAULTS = dict(is_crossing=False, crossing_type="", crossing_width_m=0.0,
                 sigma_08=0.0, sigma_13=0.0, sigma_19=0.0)
_REQUIRED = ("length", "highway", "lts", "is_arterial", "is_stairs", "sidewalk_quality")
_SIGMA_KEYS = {"08:00": "sigma_08", "13:30": "sigma_13", "19:30": "sigma_19"}


def _clean_edge(data: dict) -> dict:
    missing = [k for k in _REQUIRED if k not in data]
    if missing:
        raise KeyError(f"ground_graph edge is missing required attributes {missing}")
    d = {**_DEFAULTS, **data}
    for k in _BOOL_ATTRS:
        d[k] = _to_bool(d[k])
    for k in _FLOAT_ATTRS:
        d[k] = float(d[k])
    d["lts"] = int(float(d["lts"]))
    d["crossing_type"] = str(d["crossing_type"]) if d["is_crossing"] else ""
    return d


def load_network(data_dir, params: Params = None, include_unverified: bool = False,
                 buildings=None, candidates=None, transit_stops=()) -> Network:
    """Read Teammate 1's contract files into a Network.

    Steps: coerce graphml strings to real types and make the graph undirected
    (_read_graph); split streets where the audited candidates and the existing
    footbridges touch them, and add the footbridges (prepare_network); with
    buildings given (and params.use_shadows), compute every edge's shaded share
    from building shadows (shadows.py), replacing any sigma_* in the graphml;
    score every edge for social/dog safety; find the station node. Parallel links
    are all kept (see the module docstring).

    Shade is computed after the split, so each half of a split street gets its own
    value, and once per load: every bundle and robustness draw reuses it.
    """
    params = params or Params()
    data_dir = Path(data_dir)
    net = _read_graph(data_dir / "ground_graph.graphml")
    station = json.loads((data_dir / "audited_candidates.json").read_text())["station"]
    entrances = station.get("entrances") or []
    net = prepare_network(net, load_candidates(data_dir) if candidates is None else candidates,
                          _read_footbridges(data_dir), params, entrances=[*entrances, *transit_stops])
    if transit_stops:
        if len(net.entrances) != len(entrances) + len(transit_stops):
            raise ValueError("The station entrances and bus stops must snap to distinct street nodes")
        net.transit_stops = tuple(int(node) for node in net.entrances[len(entrances):])
        net.entrances = net.entrances[:len(entrances)]
    if buildings is not None and params.use_shadows:
        from wasl.shadows import compute_shade      # pvlib is only needed here
        net.sigma, net.shadows, net.suns = compute_shade(
            net.geoms, net.highway, buildings, station["lat"], station["lon"], params)
    net.zones = _load_zones(data_dir, include_unverified)
    net.social, net.dogs = safety_scores(net, net.geoms, params)
    net.station = _find_station(net, station, params)
    if params.terrain:
        from wasl.terrain import DEM_FILE, edge_grades, fetch_dem, ground_heights
        dem = Path(__file__).resolve().parents[2] / DEM_FILE       # repo root
        net.grade = edge_grades(net, ground_heights(fetch_dem(dem), net.xy), params.min_grade_run)
    return net


def _read_graph(path: Path) -> Network:
    """The street graph alone: no footbridges, no safety scores, no station yet."""
    g = nx.read_graphml(path, force_multigraph=True)

    # --- nodes ---------------------------------------------------------------
    node_ids = list(g.nodes)
    index = {nid: i for i, nid in enumerate(node_ids)}
    xy = np.array([[float(g.nodes[n]["x"]), float(g.nodes[n]["y"])] for n in node_ids])
    is_gate = np.array([_to_bool(g.nodes[n].get("is_gate", False)) for n in node_ids])
    gate_compound = None
    if any("compound_id" in g.nodes[n] for n in node_ids):
        gate_compound = np.array([clean_id(g.nodes[n].get("compound_id")) if is_gate[i]
                                  else "" for i, n in enumerate(node_ids)], dtype=object)

    # --- edges: undirected, every distinct parallel link kept ------------------
    # OSMnx stores a two-way street twice (a->b and b->a). Drop that mirror copy,
    # but keep links that really differ, e.g. a jaywalk under a footbridge.
    edges, seen = [], set()
    for a, b, data in g.edges(data=True):
        i, j = index[a], index[b]
        if i == j:
            continue                                   # self-loops never help routing
        d = _clean_edge(data)
        twin = (min(i, j), max(i, j), round(d["length"], 1), d["crossing_type"],
                d["sidewalk_quality"], d["is_stairs"], d["lts"])
        if twin in seen:
            continue
        seen.add(twin)
        d["geometry"] = (wkt.loads(data["geometry"]) if "geometry" in data
                         else LineString([xy[i], xy[j]]))
        edges.append({**d, "u": i, "v": j})

    col = lambda k, dtype=None: np.array([e[k] for e in edges], dtype=dtype)
    length = col("length", float)
    width = col("crossing_width_m", float)
    is_crossing = col("is_crossing", bool)
    # Crossing links are walked curb to curb, so use the measured width when we have it.
    walked = np.where(is_crossing & (width > 0), width, length)
    geoms = [e["geometry"] for e in edges]
    return Network(
        node_ids=node_ids, xy=xy, is_gate=is_gate, station=-1,
        u=col("u", int), v=col("v", int), length=walked, lts=col("lts", int),
        is_arterial=col("is_arterial", bool), is_stairs=col("is_stairs", bool),
        sidewalk=col("sidewalk_quality", object), is_crossing=is_crossing,
        crossing_type=col("crossing_type", object),
        social=None, dogs=None, highway=col("highway", object),
        sigma={t: col(k, float) for t, k in _SIGMA_KEYS.items()},
        geoms=geoms, gate_compound=gate_compound,
        edge_tree=STRtree(geoms), node_tree=cKDTree(xy), n_graph_nodes=len(node_ids),
    )


def _read_footbridges(data_dir: Path):
    path = data_dir / "existing_overpasses.gpkg"
    return gpd.read_file(path).to_crs(CRS) if path.exists() else None


# ---------------------------------------------------------------------------
# Snapping points to streets: split the street there, once, at load time
# ---------------------------------------------------------------------------

_EDGE_ARRAYS = ("u", "v", "length", "lts", "is_arterial", "is_stairs", "sidewalk",
                "is_crossing", "crossing_type", "highway")
_ON_NODE_M = 1.0          # a point this close to an existing node just uses that node


def _point_key(lon, lat) -> tuple:
    return (round(float(lon), 7), round(float(lat), 7))


def candidate_points(c: dict) -> list:
    """[lon, lat] points of a candidate that must land on a street node:
    crossing ends, a dock and its connector's ends, a new compound gate. Lines
    along a street (shade, sidewalk) are matched to whole edges instead."""
    cat, line = c["category"], c.get("coords_wgs84") or []
    if cat == "crossing" or c.get("parent_id"):
        return [line[0], line[-1]] if line else []
    if cat == "gate":
        return [[c["lon"], c["lat"]]]
    if cat == "micromobility":
        return [[c["lon"], c["lat"]]] + ([line[0], line[-1]] if len(line) >= 2 else [])
    if cat == "shuttle":
        hubs = c.get("hub_coords_wgs84") or [[c["lon"], c["lat"]]]
        return list(hubs) + ([line[0], line[-1]] if len(line) >= 2 else [])
    return []


def prepare_network(net: Network, candidates: list, footbridges=None,
                    params: Params = None, entrances=()) -> Network:
    """A copy of net with streets split where fixes and footbridges touch them.

    Real streets run 30-90 m between OSM nodes, so a crossing's curb or a dock
    is usually mid-block: snapping it to the nearest NODE would move it, or miss.
    Instead each point goes to the nearest street EDGE within snap_tol_m. If that
    spot is more than 1 m from an existing node, the edge is split there: both
    halves keep every attribute, with the length shared in proportion. Crossing
    links are never split (half a jaywalk would count as two).

    Done once at load time, so node and edge indices stay fixed for every bundle
    and robustness draw. Existing footbridges are added here too, joined to the
    real points where their stairs land; one whose end is not within snap_tol_m
    of a street is left out and listed in net.footbridge_errors. Station
    entrances ([lon, lat] each) are snapped the same way into net.entrances;
    ones that don't snap are listed in net.entrance_errors.
    """
    p = params or Params()
    net = copy.copy(net)
    for name in _EDGE_ARRAYS + ("xy", "is_gate", "node_ids", "geoms", "gate_compound"):
        value = getattr(net, name)
        setattr(net, name, None if value is None else copy.copy(value))
    net.sigma = dict(net.sigma)
    net.snapped, net.footbridge_errors, net.entrance_errors = {}, [], []

    found = []
    for k, (lon, lat) in enumerate(entrances):
        node = _snap_to_street(net, _utm(lon, lat), p.snap_tol_m)
        if node is None:
            net.entrance_errors.append(dict(
                entrance=k, lon=lon, lat=lat,
                reason=f"more than {p.snap_tol_m:.0f} m from any street"))
        elif node not in found:
            found.append(node)
    net.entrances = np.array(found, dtype=int)

    for c in validate_candidates(candidates)[0]:      # no street splits for unusable fixes
        if c.get("audit_pass"):
            for lon, lat in candidate_points(c):
                node = _snap_to_street(net, _utm(lon, lat), p.snap_tol_m)
                if node is not None:
                    net.snapped[_point_key(lon, lat)] = node
    if footbridges is not None:
        for row in footbridges.itertuples():
            _add_footbridge(net, row, p)

    net.edge_tree, net.node_tree = STRtree(net.geoms), cKDTree(net.xy)
    return net


def _snap_to_street(net: Network, xy, tol: float):
    """Node index where point xy meets the nearest street, splitting it if needed.
    None if no street (non-crossing edge) is within tol meters."""
    street = np.flatnonzero(~net.is_crossing)
    pt = Point(xy)
    hit = STRtree([net.geoms[k] for k in street]).query_nearest(pt, max_distance=tol)
    if len(hit) == 0:
        return None
    e = int(street[hit[0]])
    geom = net.geoms[e]
    at = geom.project(pt)
    spot = np.array(geom.interpolate(at).coords[0])
    dist, near = cKDTree(net.xy).query(spot)
    if dist <= _ON_NODE_M:
        return int(near)
    a, b = int(net.u[e]), int(net.v[e])
    if np.hypot(*(np.array(geom.coords[0]) - net.xy[a])) > \
            np.hypot(*(np.array(geom.coords[0]) - net.xy[b])):
        a, b = b, a                                  # the geometry runs b -> a
    return _split_edge(net, e, at, spot, a, b)


def _split_edge(net: Network, e: int, at: float, spot, a: int, b: int) -> int:
    """Split edge e (a -> b along its geometry) at `at` meters; return the new node."""
    k = len(net.node_ids)
    net.node_ids.append(f"split-{k}")
    net.xy = np.vstack([net.xy, spot])
    net.is_gate = np.append(net.is_gate, False)
    if net.gate_compound is not None:
        net.gate_compound = np.append(net.gate_compound, "")

    geom, total = net.geoms[e], net.geoms[e].length
    first, second = substring(geom, 0, at), substring(geom, at, total)
    full_length = net.length[e]
    for name in _EDGE_ARRAYS:                        # the second half copies every attribute
        arr = getattr(net, name)
        setattr(net, name, np.append(arr, arr[e:e + 1]))
    net.sigma = {t: np.append(v, v[e]) for t, v in net.sigma.items()}
    net.u[e], net.v[e], net.length[e] = a, k, full_length * first.length / total
    net.u[-1], net.v[-1], net.length[-1] = k, b, full_length * second.length / total
    net.geoms[e] = first
    net.geoms.append(second)
    return k


def _add_footbridge(net: Network, row, p: Params) -> None:
    """Add one existing footbridge between the streets its two ends land on."""
    geom = row.geometry
    fid = getattr(row, "overpass_id", "?")
    ends = [_snap_to_street(net, xy, p.snap_tol_m) for xy in (geom.coords[0], geom.coords[-1])]
    if None in ends:
        net.footbridge_errors.append(dict(
            id=fid, reason=f"an end is more than {p.snap_tol_m:.0f} m from any street"))
        return
    if ends[0] == ends[1]:
        net.footbridge_errors.append(dict(id=fid, reason="both ends land on the same node"))
        return
    stairs = _to_bool(getattr(row, "is_stairs", True))
    values = dict(u=ends[0], v=ends[1], length=geom.length, lts=1, is_arterial=False,
                  is_stairs=stairs, sidewalk="stairs_blocked" if stairs else "continuous",
                  is_crossing=True, crossing_type="footbridge", highway="footbridge")
    for name in _EDGE_ARRAYS:
        arr = getattr(net, name)
        setattr(net, name, np.append(arr, np.array([values[name]], dtype=arr.dtype)))
    net.sigma = {t: np.append(v, 0.0) for t, v in net.sigma.items()}
    net.geoms.append(geom)


def _load_zones(data_dir: Path, include_unverified: bool):
    path = data_dir / "safety_zones.gpkg"
    if not path.exists():
        return None
    zones = gpd.read_file(path).to_crs(CRS)
    zones["verified"] = zones["verified"].map(_to_bool)
    if not include_unverified:      # field records only: the desk-estimated CPTED layer is a map lens, not a model input
        zones = zones[zones["verified"]]
    return zones.reset_index(drop=True)


def safety_scores(net: Network, geoms, params: Params):
    """Social and dog scores (0-10, 10 = safe) for a list of edge geometries.

    Every edge starts at 10 per kind; each zone it touches takes off its deduction
    once. Used at load time and again for brand-new crossing edges.
    """
    social = np.full(len(geoms), params.score_start, dtype=int)
    dogs = social.copy()
    if net.zones is None or len(net.zones) == 0 or len(geoms) == 0:
        return social, dogs
    tree = STRtree(geoms)
    for z in net.zones.itertuples():
        hit = tree.query(z.geometry, predicate="intersects")   # each zone once per edge
        target = social if z.kind == "social" else dogs
        target[hit] -= int(z.deduction)
    return np.maximum(social, 0), np.maximum(dogs, 0)


def _find_station(net: Network, station: dict, params: Params) -> int:
    """The station's node: its first snapped entrance, else (with a warning) the
    graph node nearest the station point."""
    if len(net.entrances):
        return int(net.entrances[0])
    given = len(station.get("entrances") or [])
    warnings.warn("no station entrance snapped to a street" if given else
                  "no station entrances given: routes end at the single node nearest "
                  "the station point")
    n_graph = net.n_graph_nodes if net.n_graph_nodes is not None else net.n_nodes
    point = _TO_UTM.transform(station["lon"], station["lat"])
    dist, i = cKDTree(net.xy[:n_graph]).query(point)
    if dist > params.station_warn_m:
        warnings.warn(f"station is {dist:.0f} m from the nearest ground node")
    return int(i)


def load_candidates(data_dir) -> list:
    return json.loads((Path(data_dir) / "audited_candidates.json").read_text())["candidates"]


def nearest_node(net: Network, x: float, y: float) -> int:
    return int(net.node_tree.query((x, y))[1])


# ---------------------------------------------------------------------------
# Costs: perceived minutes per edge, for one persona at one time of day
# ---------------------------------------------------------------------------

def _take(table: dict, idx) -> dict:
    """The rows `idx` of an edge table (sigma is a dict per time, so slice inside it)."""
    return {k: ({t: a[idx] for t, a in v.items()} if isinstance(v, dict) else v[idx])
            for k, v in table.items()}


FOOTWAYS = ("footway", "path", "pedestrian", "cycleway", "steps", "footbridge")


@dataclass
class EdgeCosts:
    """Everything routing needs: base edges, then new crossings, then new connectors."""
    u: np.ndarray
    v: np.ndarray
    cost: np.ndarray        # perceived minutes, always finite
    keep: np.ndarray        # False = blocked for this persona/time
    jaywalk: np.ndarray     # True = a jaywalk link (counted for crash risk)
    ride: np.ndarray        # True = a scooter may ride it (see _ride_mask)


class CostModel:
    """A Network plus a set of Params: turns streets into perceived minutes.

    The base cost of every edge is computed once per (persona, time) and cached;
    fixes then only recompute the handful of edges they touch. Pass the audited
    candidates to have them snapped once here; overrides(ids) then switches any
    set of them on.
    """

    def __init__(self, net: Network, params: Params = None, candidates: list = None):
        self.net = net
        self.p = params or Params()
        # {id: Overrides}; candidates that don't snap fully are left out and listed.
        self.fixes, self.snap_failures = snap_candidates(net, candidates or [], self.p)
        self.services = {}
        from wasl.shuttle import designed, streets, schedule
        roads = None
        for cid, fix in list(self.fixes.items()):
            if not fix.shuttle_hubs.size:
                continue
            # In the combined scenario vans serve the rail station only.
            # Do not allocate the same fleet again to each bus destination.
            if net.scooter_hubs is not None and len(net.scooter_hubs):
                continue
            if roads is None:
                roads = streets(net)
            try:
                self.services[cid] = (designed(net, fix, self.p) if fix.service else schedule(net, roads, fix, self.p))
            except ValueError as exc:
                self.snap_failures.append(dict(id=cid, category="shuttle", reason=str(exc)))
                del self.fixes[cid]
        social = net.social.copy()
        if net.zones is None:
            # Planning assumption for the explicitly costed lighting proposals only.
            for fix in self.fixes.values():
                social[fix.lighting] = np.minimum(social[fix.lighting], 6)
        self.table = self._table(
            length=net.length, sigma=net.sigma, sidewalk=net.sidewalk,
            is_stairs=net.is_stairs, crossing_type=net.crossing_type, lts=net.lts,
            social=social, dogs=net.dogs,
            grade=net.grade if net.grade is not None else np.zeros(len(net.length)),
            foot=(np.isin(net.highway, FOOTWAYS) if net.highway is not None else np.zeros(len(net.length), bool)))
        self._base = {}
        self._demand_routes = lru_cache(maxsize=192)(self._route_with_ids)

    def overrides(self, active_ids) -> "Overrides":
        """The snapped fixes for these candidate ids (unknown/rejected ids are ignored)."""
        return combine_fixes(self.fixes, active_ids)

    def demand_route(self, persona, time, fixes, walk_only: bool = False):
        """Reuse a routed layer when its active street attributes are identical.
        walk_only: the same fixes with no scooter docks (for commuters who won't scoot)."""
        relevant = []
        for cid in fixes.used if fixes is not None else ():
            fix = self.fixes[cid]
            if (fix.crossings or fix.sidewalk.size or (fix.shade.size and self.p.heat_on[time])
                    or (fix.lighting.size and time == "19:30")
                    or ((fix.docks.size or fix.lanes.size) and persona in self.p.scooter_personas and not walk_only)
                    or fix.shuttle_hubs.size):              # the EV shuttle is open to every persona
                relevant.append(cid)
        return self._demand_routes(persona, time, tuple(sorted(relevant)), walk_only)

    def _route_with_ids(self, persona, time, ids, walk_only=False):
        fixes = self.overrides(ids) if ids else None
        if walk_only and fixes is not None:
            fixes = copy.copy(fixes)
            fixes.docks = fixes.lanes = _EMPTY()
        return self.route_times(persona, time, fixes)

    def _table(self, **cols) -> dict:
        cols["phi"] = np.array([self.p.phi[s] for s in cols["sidewalk"]], dtype=float)
        return cols

    def _band(self, score: np.ndarray) -> np.ndarray:
        """Safety score 0-10 -> penalty 0 (safe) .. 1 (grave danger), using params.bands."""
        *upper, (_, worst) = self.p.bands
        return np.select([score >= low for low, _ in upper], [val for _, val in upper],
                         default=worst)

    def _cost_and_keep(self, persona: str, time: str, t: dict):
        """The formula from the module docstring, on a whole table of edges at once."""
        p = self.p
        w = {f: p.weight(persona, f) for f in ("heat", "sidewalk", "social", "dogs", "crossing")}
        social_v, dogs_v = self._band(t["social"]), self._band(t["dogs"])

        penalty = (w["heat"] * p.heat_on[time] * (1 - t["sigma"][time])
                   + w["sidewalk"] * t["phi"]
                   + w["social"] * p.night[time] * social_v
                   + w["dogs"] * p.night[time] * dogs_v)
        if persona == "wheelchair":
            penalty += p.fragmented_penalty * (t["sidewalk"] == "fragmented_ramps")
        walk = t["length"] / p.speed_of(persona) * (1 + np.minimum(penalty, p.penalty_cap))
        steep = None
        if p.terrain and persona == "wheelchair" and "grade" in t:
            walk = walk * (1 + p.grade_wheel_k * np.maximum(t["grade"] - p.grade_ok, 0.0))
            steep = t["grade"] > p.grade_block

        jay = t["crossing_type"] == "jaywalk"
        waits = (np.where(t["crossing_type"] == "signalized", p.wait["signalized"], 0.0)
                 + np.where(jay, p.wait["jaywalk_gap"], 0.0))
        blocked_crossing = w["crossing"] == BLOCK
        risk = np.where(jay, 0.0 if blocked_crossing else w["crossing"], 0.0)

        keep = np.ones(len(walk), dtype=bool)
        if blocked_crossing:
            keep &= ~jay
        bad_sidewalks = p.sidewalk_block.get(persona)
        if bad_sidewalks:
            keep &= ~t["is_stairs"] & ~np.isin(t["sidewalk"], bad_sidewalks)
        if (persona, time) in p.grave_social_block:
            keep &= social_v < 1.0
        if steep is not None:
            keep &= ~steep
        return walk + waits + risk, keep

    def base(self, persona: str, time: str):
        """(cost, keep) for every base edge, with no fixes. Cached."""
        key = (persona, time)
        if key not in self._base:
            self._base[key] = self._cost_and_keep(persona, time, self.table)
        return self._base[key]

    def _ride_mask(self, t: dict, keep_scooter: np.ndarray) -> np.ndarray:
        """Edges a scooter may ride: quiet streets (LTS 1-2) and signalized crossings.

        Never an LTS 3-4 road, a jaywalk link, a footbridge or stairs. Busy roads
        only become rideable through a micromobility fix's own connector links.
        """
        ctype = t["crossing_type"]
        quiet_street = (ctype == "") & (t["lts"] <= 2)
        if not self.p.scooter_footways:
            quiet_street = quiet_street & ~t["foot"]
        return keep_scooter & ~t["is_stairs"] & (quiet_street | (ctype == "signalized"))

    def _base_ride(self, time: str) -> np.ndarray:
        key = ("ride", time)
        if key not in self._base:
            self._base[key] = self._ride_mask(self.table, self.base("scooter", time)[1])
        return self._base[key]

    def _fixed_rows(self, fixes: "Overrides", time: str = "13:30"):
        """Edge indices touched by fixes, and their attribute rows after the fix."""
        lit_edges = fixes.lighting if time == "19:30" else _EMPTY()   # lighting acts after dark only
        changed = np.unique(np.concatenate([fixes.shade, fixes.sidewalk, lit_edges]))
        rows = _take(self.table, changed)
        shaded = np.isin(changed, fixes.shade)
        paved = np.isin(changed, fixes.sidewalk)
        lit = np.isin(changed, lit_edges)
        rows["sigma"] = {**rows["sigma"], "13:30": np.where(
            shaded, np.maximum(rows["sigma"]["13:30"], self.p.shade_fix_sigma),
            rows["sigma"]["13:30"])}
        rows["sidewalk"] = np.where(paved, "continuous", rows["sidewalk"]).astype(object)
        rows["phi"] = np.where(paved, self.p.phi["continuous"], rows["phi"])
        rows["is_stairs"] = rows["is_stairs"] & ~paved
        # Lighting changes perceived evening impedance (an assumed planning effect, not measured);
        # it does not remove recorded severe safety blocks (social < 2) or change a street's dog score.
        covered = lit & (rows["social"] >= 2)
        rows["social"] = np.where(covered, np.maximum(rows["social"], getattr(self.p, "lighting_fix_social", 8)),
                                  rows["social"])
        return changed, rows

    def _new_rows(self, links: list, crossing_type: str, lts: int) -> dict:
        """Attribute rows for brand-new links built by a fix (smooth, unshaded)."""
        n = len(links)
        return self._table(
            length=np.array([c["length"] for c in links], dtype=float),
            sigma={t: np.zeros(n) for t in self.net.sigma},
            sidewalk=np.full(n, "continuous", dtype=object),
            is_stairs=np.zeros(n, dtype=bool),
            crossing_type=np.full(n, crossing_type, dtype=object),
            lts=np.full(n, lts, dtype=int),
            social=np.array([c["social"] for c in links], dtype=int),
            dogs=np.array([c["dogs"] for c in links], dtype=int),
            grade=np.zeros(n),                     # new links are built to standard
            foot=np.zeros(n, dtype=bool))

    def edge_costs(self, persona: str, time: str, fixes: "Overrides" = None) -> EdgeCosts:
        """Costs of every edge for this persona/time, with the given fixes applied.

        The cached base arrays are never changed: we copy them, recompute only the
        edges a fix touches, and append new links at the end: signalized crossings
        (open to everyone) and scooter connectors (ride layer only, keep=False).
        """
        cost, keep = (a.copy() for a in self.base(persona, time))
        ride = self._base_ride(time).copy()
        u, v = self.net.u, self.net.v
        jay = self.table["crossing_type"] == "jaywalk"
        if fixes is None:
            return EdgeCosts(u, v, cost, keep, jay, ride)

        changed, rows = self._fixed_rows(fixes, time)
        if changed.size:
            cost[changed], keep[changed] = self._cost_and_keep(persona, time, rows)
            _, scooter_keep = self._cost_and_keep("scooter", time, rows)
            ride[changed] = self._ride_mask(rows, scooter_keep)
        if fixes.lanes.size:                         # protected lanes on existing busy streets
            t, lanes = self.table, fixes.lanes
            ride[lanes] = self.base("scooter", time)[1][lanes] & ~t["is_stairs"][lanes] & (t["crossing_type"][lanes] != "jaywalk")

        for links, ctype, lts, walkable in ((fixes.crossings, "signalized", 1, True),
                                            (fixes.connectors, "", 2, False)):
            if not links:
                continue
            rows = self._new_rows(links, ctype, lts)
            n_cost, n_keep = self._cost_and_keep(persona, time, rows)
            _, n_scooter = self._cost_and_keep("scooter", time, rows)
            u = np.concatenate([u, [c["u"] for c in links]])
            v = np.concatenate([v, [c["v"] for c in links]])
            cost = np.concatenate([cost, n_cost])
            keep = np.concatenate([keep, n_keep & walkable])
            jay = np.concatenate([jay, np.zeros(len(links), dtype=bool)])
            ride = np.concatenate([ride, self._ride_mask(rows, n_scooter)])
        return EdgeCosts(u, v, cost, keep, jay, ride)

    def route_times(self, persona: str, time: str, fixes: "Overrides" = None) -> "RouteResult":
        """Perceived minutes from every node to the station, for this persona/time/fixes.

        Captive and choice riders may also scoot. We then stack two copies of the
        network: a walk layer (node i) and a ride layer (node i + n). The layers only
        touch at active docks (1.5 min to unlock), and both start at every station
        entrance at time 0, so one Dijkstra finds, for every home, the better of
        "walk all the way" and "walk to a dock, then ride". Jaywalks are only
        counted for captive riders.
        """
        n, p = self.net.n_nodes, self.p
        walk = self.edge_costs(persona, time, fixes)
        k = walk.keep
        parts = [(walk.u[k], walk.v[k], walk.cost[k], walk.jaywalk[k])]
        edge_of_row = [np.flatnonzero(k)]          # each row's EdgeCosts index

        docks = fixes.docks if fixes is not None else _EMPTY()
        shuttle_hubs = fixes.shuttle_hubs if fixes is not None else _EMPTY()
        two_layer = docks.size > 0 and persona in p.scooter_personas
        has_shuttle = shuttle_hubs.size > 0
        sources = self.net.sources                  # every station entrance, at time 0
        next_offset = n
        scooter_end = n
        if two_layer:
            ride = self.edge_costs("scooter", time, fixes)
            r = ride.ride                       # quiet streets, signals, connectors only
            no_jay = lambda size: np.zeros(size, dtype=bool)
            parts += [
                (ride.u[r] + next_offset, ride.v[r] + next_offset, ride.cost[r], no_jay(r.sum())),
                (docks, docks + next_offset, np.full(docks.size, p.wait["scooter_unlock"]),
                 no_jay(docks.size)),
            ]
            sources = sources + [s + next_offset for s in self.net.sources]   # or hand the scooter back there
            edge_of_row += [np.flatnonzero(r), np.full(docks.size, -1)]
            # Optional scooter hubs (e.g. the monorail station's dock when the destination is a bus stop):
            # a rider may also hand the scooter back there and walk on. Off unless net.scooter_hubs is set.
            hubs = getattr(self.net, "scooter_hubs", None)
            hubs = np.asarray([] if hubs is None else hubs, dtype=int)
            if hubs.size:
                parts.append((hubs, hubs + next_offset, np.full(hubs.size, p.wait["scooter_unlock"]), no_jay(hubs.size)))
                edge_of_row.append(np.full(hubs.size, -1))
            next_offset += n
            scooter_end = next_offset
        # A separate terminal source per service. Each stop has just its
        # scheduled remaining time, so no routing shortcut or reverse trip.
        terminals = {}
        if has_shuttle:
            for cid in sorted(fixes.used):
                service = self.services.get(cid)
                if service is None or (service.peak_only and time == "13:30"):
                    continue
                size = len(service.stops)
                parts.append((np.array(service.stops), np.full(size, next_offset),
                              np.array(service.minutes), np.zeros(size, bool)))
                edge_of_row.append(np.full(size, -1))
                terminals[next_offset] = cid
                sources = sources + [next_offset]
                next_offset += 1
        u, v, w, jay = (np.concatenate(col) for col in zip(*parts))
        result = shortest_tree(next_offset, u, v, w, jay, sources, n_walk=n,
                               count_jaywalks=persona in p.jaywalk_count_personas,
                               epsilon=p.epsilon, scooter_end=scooter_end)
        if terminals:
            result.shuttle = {cid: result.origin == node for node, cid in terminals.items()}
        result.row_edge = np.concatenate(edge_of_row)
        return result

    def link(self, fixes: "Overrides", e: int):
        """(geometry, fix id or None) of EdgeCosts index e under these fixes: a base
        street, or one of the new links edge_costs appends (crossings, then connectors)."""
        if e < self.net.n_edges:
            return self.net.geoms[e], None
        new = (fixes.crossings if fixes.crossings else []) + (fixes.connectors or [])
        c = new[e - self.net.n_edges]
        return c["geometry"], c["fix_id"]


# ---------------------------------------------------------------------------
# Fixes: audited candidates turned into overrides on top of the base network
# ---------------------------------------------------------------------------

_EMPTY = lambda: np.array([], dtype=int)


@dataclass
class Overrides:
    """What a set of active fixes changes. The Network itself is never edited."""
    shade: np.ndarray = field(default_factory=_EMPTY)       # edges -> 13:30 shade >= 0.9
    sidewalk: np.ndarray = field(default_factory=_EMPTY)    # edges -> continuous, no stairs
    lighting: np.ndarray = field(default_factory=_EMPTY)    # assumed evening lighting coverage
    crossings: list = field(default_factory=list)           # new signalized links (dicts)
    connectors: list = field(default_factory=list)          # new ride-only links (dicts)
    lanes: np.ndarray = field(default_factory=_EMPTY)       # existing edges that get a protected scooter lane
    docks: np.ndarray = field(default_factory=_EMPTY)       # nodes with an active scooter dock
    service: dict = None                                    # a designed shuttle service (wasl.design.Line)
    shuttle_link: dict = None
    shuttle_hubs: np.ndarray = field(default_factory=_EMPTY)  # nodes with an accessible EV shuttle bay
    # New compound gates: dicts with compound_id, node (the street node just
    # outside) and xy (the wall opening, EPSG:32636). Used by demand.evaluate.
    gates: list = field(default_factory=list)
    used: list = field(default_factory=list)                # candidate ids applied


def _utm(lon, lat):
    return _TO_UTM.transform(lon, lat)


def _snap_node(net: Network, lon, lat, tol):
    """The node prepare_network put this point on; else the nearest node within tol."""
    known = net.snapped.get(_point_key(lon, lat))
    if known is not None:
        return known
    dist, i = net.node_tree.query(_utm(lon, lat))
    return int(i) if dist <= tol else None


def _edges_along(net: Network, coords, tol) -> np.ndarray:
    """Edges running along a line: at least half their length within `tol` meters of it.

    "Half their length" stops cross streets that merely touch the line from counting.
    Flat end caps stop the fix from leaking past its ends onto short edges beyond.
    """
    if len(coords) < 2:
        return _EMPTY()
    buf = LineString([_utm(*c) for c in coords]).buffer(tol, cap_style="flat")
    near = net.edge_tree.query(buf, predicate="intersects")
    along = [i for i in near if net.geoms[i].intersection(buf).length >= 0.5 * net.geoms[i].length]
    return np.array(sorted(along), dtype=int)


def _new_link(net: Network, a: int, b: int, geom: LineString, params: Params,
              fix_id: str) -> dict:
    """A link fix `fix_id` builds between nodes a and b, scored against the safety zones."""
    social, dogs = safety_scores(net, [geom], params)
    return dict(u=a, v=b, length=geom.length, social=int(social[0]), dogs=int(dogs[0]),
                geometry=geom, fix_id=fix_id)


def _snap_one(net: Network, c: dict, params: Params):
    """(Overrides, None) for a candidate that snaps fully, or (Overrides, reason)
    for one that snaps to nothing or only partly (e.g. one curb of a crossing)."""
    tol, cat = params.snap_tol_m, c["category"]
    far = f"more than {tol:.0f} m from any street"
    fx = Overrides(used=[c["id"]])
    reason = None
    if cat == "crossing":
        line = c.get("coords_wgs84") or []
        a, b = ((_snap_node(net, *p, tol) for p in (line[0], line[-1])) if line
                else (None, None))
        if a is None and b is None:
            reason = f"neither curb end is within {tol:.0f} m of a street"
        elif a is None or b is None:
            reason = f"only one curb end is within {tol:.0f} m of a street"
        elif a == b:
            reason = "both curb ends land on the same street node"
        else:
            fx.crossings = [_new_link(net, a, b, LineString([net.xy[a], net.xy[b]]), params,
                                      c["id"])]
    elif cat in ("shade", "sidewalk", "lighting"):
        edges = _edges_along(net, c.get("coords_wgs84") or [], tol)
        if edges.size == 0:
            reason = f"no street runs along its line (within {tol:.0f} m)"
        setattr(fx, cat, edges)
        if c.get("lighting_scenario") and c.get("bill", {}).get("solar_led_pole"):
            fx.lighting = edges
    elif cat in ("micromobility", "shuttle"):
        line = c.get("coords_wgs84") or []
        if cat == "micromobility":
            dock = _snap_node(net, c["lon"], c["lat"], tol)
            if dock is None:
                reason = f"the dock is {far}"
            else:
                fx.docks = np.array([dock])
        else:
            hub_pts = c.get("hub_coords_wgs84") or [[c["lon"], c["lat"]]]
            snapped_hubs = list(dict.fromkeys(_snap_node(net, *pt, tol) for pt in hub_pts))
            if None in snapped_hubs or len(snapped_hubs) != len(hub_pts):
                reason = "missing or duplicate shuttle stop"
            else:
                fx.shuttle_hubs = np.array(snapped_hubs, dtype=int)
                fx.service = c.get("service")
        if len(line) >= 2:          # the protected connector: one new ride-only link
            a, b = (_snap_node(net, *p, tol) for p in (line[0], line[-1]))
            if a is None or b is None or a == b:
                reason = reason or "the connector's ends don't land on two street nodes"
            else:
                # the connector follows streets: score its full saved path, not the straight
                # line between its ends (that cut across blocks and was ~half as long)
                path = c.get("connector_wgs84") or line
                geom = LineString([_utm(*pt) for pt in path])
                link = _new_link(net, a, b, geom, params, c["id"])
                if cat == "shuttle":
                    fx.shuttle_link = link
                else:
                    fx.connectors = [link]
    elif cat == "lane":
        # a shared lane network: every listed piece must sit on a street of its own
        found = [_edges_along(net, piece, 2.0) for piece in c.get("segments_wgs84") or []]
        if not found or any(e.size == 0 for e in found):
            reason = "a lane piece does not run along a street"
        else:
            fx.lanes = np.unique(np.concatenate(found))
    elif cat == "gate":
        compound = clean_id(c.get("compound_id"))
        node = _snap_node(net, c["lon"], c["lat"], tol)
        if not compound:
            reason = "no compound_id"
        elif node is None:
            reason = f"the wall opening is {far}"
        else:
            fx.gates = [dict(compound_id=compound, node=node,
                             xy=np.array(_utm(c["lon"], c["lat"])))]
    else:
        raise ValueError(f"{c['id']}: unknown category {cat!r}")

    if reason:
        warnings.warn(f"candidate {c['id']} ({cat}) excluded: {reason}")
    return fx, reason


def candidate_cost(c: dict):
    """An approved candidate's cost_egp as a finite number > 0, or None.

    Accepts numbers and numeric strings ("280000"); None, missing, 0, negative,
    NaN, infinity, booleans and text are all None. Only ever called for approved
    candidates: a rejected site's cost is never read."""
    value = c.get("cost_egp")
    if isinstance(value, bool):
        return None
    try:
        cost = float(value)
    except (TypeError, ValueError):
        return None
    return cost if math.isfinite(cost) and cost > 0 else None


def validate_candidates(candidates: list) -> tuple:
    """(valid, errors): the candidates the engine may use, and why others can't be.

    An approved candidate (audit_pass true) needs a usable cost_egp (see
    candidate_cost); one without is left out of `valid` and reported as
    {"id", "category", "reason"}, like a snap failure. Rejected candidates (audit_pass
    false or missing) stay in `valid` whatever their cost_egp says: the corridor table
    and the JSON still show them, and nothing ever reads their cost."""
    valid, errors = [], []
    for c in candidates:
        if c.get("audit_pass") and candidate_cost(c) is None:
            shown = "missing" if "cost_egp" not in c else json.dumps(c["cost_egp"], default=str)
            errors.append(dict(id=c["id"], category=c["category"],
                               reason=f"missing/invalid cost_egp: {shown}"))
        else:
            valid.append(c)
    return valid, errors


def snap_candidates(net: Network, candidates: list, params: Params = None) -> tuple:
    """Snap every audited (audit_pass) candidate with a valid cost once.

    Returns ({id: Overrides} for the ones that snapped fully, [failures]).
    A failure is {"id", "category", "reason"}: an approved candidate with a missing
    or invalid cost_egp (validate_candidates), or one that snapped to nothing or only
    partly. It is left out, so neither WASL nor the naive planner can pick it.
    Rejected candidates are left out too, so they can never be switched on later.
    """
    params = params or Params()
    valid, failures = validate_candidates(candidates)
    fixes = {}
    for c in valid:
        if not c.get("audit_pass"):
            continue
        fx, reason = _snap_one(net, c, params)
        if reason:
            failures.append(dict(id=c["id"], category=c["category"], reason=reason))
        else:
            fixes[c["id"]] = fx
    return fixes, failures


def snap_fixes(net: Network, candidates: list, params: Params = None) -> dict:
    """{id: Overrides} for the audited candidates that snap (see snap_candidates)."""
    return snap_candidates(net, candidates, params)[0]


def combine_fixes(snapped: dict, active_ids) -> Overrides:
    """Merge the snapped fixes whose ids are active. Unknown/rejected ids are ignored."""
    active = [snapped[i] for i in active_ids if i in snapped]
    cat = lambda name: np.unique(np.concatenate([_EMPTY()] + [getattr(f, name) for f in active]))
    return Overrides(
        shade=cat("shade"), sidewalk=cat("sidewalk"), lighting=cat("lighting"),
        crossings=[c for f in active for c in f.crossings],
        connectors=[c for f in active for c in f.connectors], docks=cat("docks"),
        shuttle_hubs=cat("shuttle_hubs"), lanes=cat("lanes"),
        gates=[g for f in active for g in f.gates], used=[i for f in active for i in f.used])


def fix_overrides(net: Network, candidates: list, active_ids, params: Params = None) -> Overrides:
    """One-shot version: snap the candidates and merge the active ones.

    The optimizer should call snap_fixes once and combine_fixes many times instead.
    """
    return combine_fixes(snap_fixes(net, candidates, params), active_ids)


# ---------------------------------------------------------------------------
# Routing: one Dijkstra from the station gives every node's time to it
# ---------------------------------------------------------------------------

@dataclass
class RouteResult:
    """Best route from every node to the station (arrays indexed by node)."""
    time: np.ndarray         # perceived minutes; inf = can't get there at all
    jaywalks: np.ndarray     # jaywalk links on that route; -1 = can't get there.
                             # None unless counted (captive riders only)
    via_scooter: np.ndarray  # True = the best route rides a scooter part of the way
    pred: np.ndarray         # next node towards the station (-9999 = none), incl. ride layer
    # The link the tree uses between each pair of nodes: pair_key (sorted) ->
    # pair_row, a row of the u/v/w arrays given to shortest_tree. route_times
    # adds row_edge: that row's edge index in EdgeCosts (-1 = a dock link).
    n_total: int = 0
    pair_key: np.ndarray = None
    pair_row: np.ndarray = None
    row_edge: np.ndarray = None
    origin: np.ndarray = None
    shuttle: dict = field(default_factory=dict)

    def path(self, node: int) -> list:
        """Nodes from `node` to the station. Ride-layer nodes are >= n_nodes."""
        out = [node]
        while self.pred[out[-1]] >= 0:
            out.append(int(self.pred[out[-1]]))
        return out

    def row_between(self, a: int, b: int) -> int:
        """The row (in shortest_tree's u/v/w) of the cheapest link joining a and b:
        the one the route really uses when it steps from a to b."""
        key = min(a, b) * self.n_total + max(a, b)
        i = int(np.searchsorted(self.pair_key, key))
        if i == len(self.pair_key) or self.pair_key[i] != key:
            raise KeyError(f"no link between nodes {a} and {b}")
        return int(self.pair_row[i])

    def edge_between(self, a: int, b: int) -> int:
        """EdgeCosts index of the link used from a to b (-1 = a dock link)."""
        return int(self.row_edge[self.row_between(a, b)])


def shortest_tree(n_total: int, u, v, w, jaywalk, sources, n_walk: int,
                  count_jaywalks: bool = True, epsilon: float = 1e-6,
                  scooter_end: int = None) -> RouteResult:
    """Undirected Dijkstra from `sources` (the station entrances, and their ride-layer
    twins when the two-layer graph is on).

    Nodes n_walk and up are the ride layer (n_total > n_walk means it is on).
    `via_scooter` = the best route uses at least one ride-layer node. Where the
    route started isn't enough: a route can leave the station on foot, ride
    between two docks and walk home. So, like the jaywalk count, it comes from
    a walk over the tree, and only when there is a ride layer at all.

    Two traps with sparse matrices, handled here:
    * a zero weight means "no edge", so every weight is at least `epsilon`;
    * duplicate (i, j) entries are ADDED together, so we keep only the cheapest.
      This is also where parallel links get resolved per persona.
    """
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra

    sources = list(sources)
    two_layer = n_total > n_walk
    if scooter_end is None:
        scooter_end = n_total
    u, v = np.asarray(u, dtype=np.int64), np.asarray(v, dtype=np.int64)
    if u.size == 0:                                   # nothing left to walk on
        dist = np.full(n_total, np.inf)
        dist[sources] = 0.0
        pred = np.full(n_total, -9999)
        return RouteResult(time=dist[:n_walk],
                           jaywalks=(np.where(np.isfinite(dist[:n_walk]), 0, -1)
                                     if count_jaywalks else None),
                           via_scooter=np.zeros(n_walk, dtype=bool), pred=pred,
                           n_total=n_total, pair_key=np.array([], dtype=np.int64),
                           pair_row=np.array([], dtype=np.int64))
    w = np.maximum(np.asarray(w, dtype=float), epsilon)
    lo, hi = np.minimum(u, v), np.maximum(u, v)
    key = lo * n_total + hi
    order = np.lexsort((w, key))                      # by pair, cheapest first
    first = np.r_[True, key[order][1:] != key[order][:-1]]
    pick = order[first]

    graph = csr_matrix((w[pick], (lo[pick], hi[pick])), shape=(n_total, n_total))
    dist, pred, origin = dijkstra(graph, directed=False, indices=sources, return_predecessors=True,
                          min_only=True)

    jaywalks, via_scooter = None, np.zeros(n_walk, dtype=bool)
    if count_jaywalks or two_layer:
        # Walk the tree outward from the station, nearest nodes first, so a node's
        # predecessor is always done before the node itself.
        jay_pairs = set(key[pick][np.asarray(jaywalk, dtype=bool)[pick]].tolist())
        count = [-1] * n_total
        rode = [False] * n_total                      # route so far used the ride layer
        for s in sources:
            count[s], rode[s] = 0, (n_walk <= s < scooter_end)
        reached = np.flatnonzero(np.isfinite(dist))
        preds = pred.tolist()                         # plain lists: much faster in a loop
        for node in reached[np.argsort(dist[reached], kind="stable")].tolist():
            p = preds[node]
            if p < 0:
                continue                              # a source
            if count_jaywalks:
                count[node] = count[p] + (min(p, node) * n_total + max(p, node) in jay_pairs)
            rode[node] = rode[p] or (n_walk <= node < scooter_end)
        if count_jaywalks:
            jaywalks = np.array(count[:n_walk])
        if two_layer:
            via_scooter = np.array(rode[:n_walk])
    return RouteResult(time=dist[:n_walk], jaywalks=jaywalks, via_scooter=via_scooter,
                       pred=pred, origin=origin[:n_walk], n_total=n_total, pair_key=key[pick], pair_row=pick)
