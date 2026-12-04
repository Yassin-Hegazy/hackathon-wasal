"""Synthetic "mini-Narges": a tiny fake study area in the exact Contract A shapes.

Why this exists: Teammate 2 has to build and test the engine before Teammate 1's
real files land (Gate 1). Each pass test in WORK_SPLIT.md has a trap built into
this layout on purpose, so a passing test means the model really handles it.

Layout in meters from the station (+x = east, +y = north):

    far-north cluster  y 1000-1200    too far to walk; scooter country
         | LTS 3 collector y 500-1000: scooters need M-01's protected connector
    M-01 scooter dock (0, 1000)
    north grid         y 80-500       the "stranded" homes: 60 m away, wall-blocked
    walled compound C-01, x 480-720 / y 110-360, east of the grid: no streets inside,
        its only gate at (600, 400) on the north wall, facing away from the station
    ===== north carriageway  y = 80  (LTS 4) =====
          monorail median. Ways across: far-end U-turns at x = +-900,
          jaywalk links at x = 0 and 300 (people run across at the station),
          existing stairs footbridge FB-01 at x = -800, with a jaywalk link
          right under it (same two nodes: the loader must keep both)
    ===== south carriageway  y = 20  (LTS 4) =====
    station (0, 0)
         | garage-ramp spine x = 0 (blocks wheelchairs) + a stairs shortcut
    south cluster      y -150 to -350
"""

from dataclasses import dataclass
from pathlib import Path
import json

import geopandas as gpd
import networkx as nx
from pyproj import Transformer
from shapely.geometry import LineString, Point, box

STATION_LAT, STATION_LON = 30.025453, 31.459884
CRS = "EPSG:32636"

# Edge attribute presets, one per street type (Contract A, ground_graph.graphml).
_NOT_CROSSING = dict(is_crossing=False, crossing_type="", crossing_width_m=0.0)
ARTERIAL = dict(highway="primary", lts=4, is_arterial=True, is_stairs=False,
                sidewalk_quality="arterial_exposed", **_NOT_CROSSING)
COLLECTOR = dict(highway="tertiary", lts=3, is_arterial=False, is_stairs=False,
                 sidewalk_quality="continuous", **_NOT_CROSSING)
RESIDENTIAL = dict(highway="residential", lts=2, is_arterial=False, is_stairs=False,
                   sidewalk_quality="continuous", **_NOT_CROSSING)
RAMP_SPINE = dict(highway="residential", lts=2, is_arterial=False, is_stairs=False,
                  sidewalk_quality="fragmented_ramps", **_NOT_CROSSING)
FOOTWAY = dict(highway="footway", lts=1, is_arterial=False, is_stairs=False,
               sidewalk_quality="continuous", **_NOT_CROSSING)
STAIRS = dict(highway="steps", lts=1, is_arterial=False, is_stairs=True,
              sidewalk_quality="stairs_blocked", **_NOT_CROSSING)
JAYWALK = dict(highway="primary", lts=4, is_arterial=True, is_stairs=False,
               sidewalk_quality="arterial_exposed", is_crossing=True,
               crossing_type="jaywalk", crossing_width_m=60.0)


@dataclass
class City:
    graph: nx.MultiDiGraph       # nodes have x, y in EPSG:32636
    buildings: gpd.GeoDataFrame  # Contract A columns
    overpasses: gpd.GeoDataFrame
    safety_zones: gpd.GeoDataFrame
    candidates: dict             # same shape as audited_candidates.json
    station_node: int


class _Builder:
    """Collects nodes/edges by local (dx, dy) offsets so the layout reads like a map."""

    def __init__(self, x0, y0):
        self.x0, self.y0 = x0, y0
        self.g = nx.MultiDiGraph(crs=CRS)
        self._ids = {}

    def xy(self, dx, dy):
        return (self.x0 + dx, self.y0 + dy)

    def node(self, dx, dy):
        key = (round(dx), round(dy))
        if key not in self._ids:
            nid = len(self._ids) + 1
            self._ids[key] = nid
            self.g.add_node(nid, x=self.x0 + dx, y=self.y0 + dy, is_gate=False)
        return self._ids[key]

    def _edge(self, u, v, length, attrs, geometry=None):
        extra = {"geometry": geometry} if geometry is not None else {}
        # OSMnx graphs are directed with both directions stored; we mirror that.
        self.g.add_edge(u, v, length=length, **attrs, **extra)
        self.g.add_edge(v, u, length=length, **attrs, **extra)

    def line(self, points, attrs, step=100):
        """Add a polyline as two-way edges, split every `step` m like OSM intersections.

        Split points restart at every vertex, so pass cross-street positions as
        vertices to make sure streets share a node where they meet.
        """
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            seg_len = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
            n = max(1, round(seg_len / step))
            for i in range(n):
                u = self.node(ax + (bx - ax) * i / n, ay + (by - ay) * i / n)
                v = self.node(ax + (bx - ax) * (i + 1) / n, ay + (by - ay) * (i + 1) / n)
                self._edge(u, v, seg_len / n, attrs)

    def curved_edge(self, points, attrs):
        """One edge whose shape bends (OSMnx stores this as a `geometry` attribute)."""
        geom = LineString([self.xy(*p) for p in points])
        self._edge(self.node(*points[0]), self.node(*points[-1]), geom.length, attrs, geom)


def build_city() -> City:
    to_utm = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    to_wgs = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
    x0, y0 = to_utm.transform(STATION_LON, STATION_LAT)
    b = _Builder(x0, y0)

    # --- Streets -------------------------------------------------------------
    station = b.node(0, 0)
    b.line([(0, 0), (0, 20)], FOOTWAY)                      # station exit
    b.line([(-900, 20), (900, 20)], ARTERIAL)               # south carriageway
    b.line([(-900, 80), (900, 80)], ARTERIAL)               # north carriageway
    b.line([(-900, 20), (-900, 80)], ARTERIAL)              # far-end U-turns:
    b.line([(900, 20), (900, 80)], ARTERIAL)                # the only legal link
    for x in (-800, 0, 300):                                # where people jaywalk
        b.line([(x, 20), (x, 80)], JAYWALK)

    grid_ys = (80, 200, 300, 400, 500)
    for x in (-400, -200, 0, 200, 400):                     # north grid
        b.line([(x, y) for y in grid_ys], RESIDENTIAL)
    for y in grid_ys[1:]:
        b.line([(-400, y), (400, y)], RESIDENTIAL)
    b.line([(400, 400), (600, 400)], RESIDENTIAL)           # lane to compound C-01's gate

    b.line([(0, 500), (0, 1000)], COLLECTOR)                # busy collector to far north
    b.line([(0, 1000), (0, 1200)], RESIDENTIAL)
    for y in (1000, 1200):
        b.line([(-200, y), (200, y)], RESIDENTIAL)

    b.line([(0, 0), (0, -400)], RAMP_SPINE)                 # south garage-ramp spine
    b.line([(-200, -300), (200, -300)], RAMP_SPINE)
    b.curved_edge([(0, 0), (-40, -100), (-100, -300)], STAIRS)   # stairs shortcut
    gate = b.g.nodes[b.node(600, 400)]                      # C-01's only gate
    gate["is_gate"], gate["compound_id"] = True, "C-01"

    # --- Buildings (one per block, heights vary so shadows vary) -------------
    # North-grid blocks are 160 x 60 m apartment rows that front their streets
    # (20 m from the nearest street line): low morning and evening sun throws
    # their shadows across the sidewalks, the 13:30 sun barely leaves the
    # building. The rest are 40 x 40 m. Only the centroids matter for demand.
    north_grid = 16                                         # the first 16 centers
    rows = []
    centers = (
        [(x, y) for x in (-300, -100, 100, 300) for y in (140, 250, 350, 450)]  # north grid
        + [(x, y) for x in (-100, 100) for y in (1050, 1150)]                   # far north
        + [(x, y) for x in (-100, 100) for y in (-150, -250, -350)]             # south
    )
    compound = [(x, y) for x in (530, 670) for y in (160, 300)]                # inside C-01
    for i, (cx, cy) in enumerate(centers + compound):
        floors = 3 + (i * 5) % 4                            # 3-6 floors, deterministic
        hx, hy = (80, 30) if i < north_grid else (20, 20)    # half sizes, meters
        foot = box(x0 + cx - hx, y0 + cy - hy, x0 + cx + hx, y0 + cy + hy)
        rows.append(dict(
            bldg_id=f"B-{i:03d}", height_m=floors * 3.2, height_var=0.0,
            area_m2=foot.area, floors=floors,
            est_commuters=floors * 12,                      # placeholder density
            source_layer="GlobalBuildingAtlas",
            compound_id="C-01" if (cx, cy) in compound else None, geometry=foot,
        ))
    buildings = gpd.GeoDataFrame(rows, crs=CRS)

    # --- Existing infrastructure ---------------------------------------------
    overpasses = gpd.GeoDataFrame(
        [dict(overpass_id="FB-01", kind="footbridge", is_stairs=True,
              # Stairs up and down make it 80 m: longer than the 60 m jaywalk below it.
              geometry=LineString([b.xy(-800, 20), b.xy(-810, 20),
                                   b.xy(-810, 80), b.xy(-800, 80)]))],
        crs=CRS,
    )

    # --- Safety zones: small circles on one street segment each --------------
    def zone(kind, deduction, at, verified, reason):
        return dict(kind=kind, deduction=deduction, reason=reason, verified=verified,
                    evidence="SYNTHETIC", geometry=Point(b.xy(*at)).buffer(8))

    safety_zones = gpd.GeoDataFrame([
        zone("social", 7, (200, 250), True, "danger: harassment reports, empty lot"),
        zone("social", 10, (0, 450), True, "grave danger: unlit underpass-like gap"),
        zone("dogs", 4, (0, -150), True, "risk: stray dog pack near garage ramps"),
        zone("social", 10, (-200, 350), False, "unverified social media report"),
    ], crs=CRS)

    # --- Audited candidates (Contract A JSON shape, WGS84 coordinates) -------
    def wgs(dx, dy):
        lon, lat = to_wgs.transform(*b.xy(dx, dy))
        return [round(lon, 7), round(lat, 7)]

    def cand(cid, category, subtype, title, cost, pts, passed, evidence, spec, funder,
             pin=None):
        lon, lat = wgs(*(pin or pts[len(pts) // 2]))    # default pin: middle point
        return dict(id=cid, category=category, subtype=subtype, title=title,
                    cost_egp=cost, lat=lat, lon=lon,
                    coords_wgs84=[wgs(*p) for p in pts], audit_pass=passed,
                    audit_evidence=evidence, civil_spec=spec, target_funder=funder)

    crossing_spec = ("Perpendicular raised HAWK refuge crossing, 2.5m median island, "
                     "1:12 ADA ramps, 2m protected e-scooter crossing strip.")
    funder = "NUCA / Monorail Authority"
    candidates = {
        # One entrance, on the south side at the station node: the north side has
        # none, which is what makes the arterial a wall (see the layout above).
        "station": dict(name="Narges Monorail Station", lat=STATION_LAT,
                        lon=STATION_LON, radius_m=1550, entrances=[wgs(0, 0)]),
        "candidates": [
            cand("X-01", "crossing", "jaywalk_arterial", "HAWK Refuge Crossing - Station Axis",
                 280000, [(0, 20), (0, 80)], True, "SYNTHETIC: open curbs both sides.",
                 crossing_spec, funder),
            cand("X-02", "crossing", "jaywalk_arterial", "HAWK Refuge Crossing - East",
                 280000, [(300, 20), (300, 80)], True, "SYNTHETIC: open curbs both sides.",
                 crossing_spec, funder),
            cand("X-03", "crossing", "jaywalk_arterial", "HAWK Refuge Crossing - West",
                 280000, [(-300, 20), (-300, 80)], True, "SYNTHETIC: open curbs both sides.",
                 crossing_spec, funder),
            cand("X-04", "crossing", "jaywalk_arterial", "HAWK Refuge Crossing - Far East",
                 280000, [(600, 20), (600, 80)], False,
                 "SYNTHETIC: rejected, monorail pillar in the median.", crossing_spec, funder),
            cand("X-05", "crossing", "jaywalk_arterial", "HAWK Refuge Crossing - Far West",
                 280000, [(-750, 20), (-750, 80)], False,
                 "SYNTHETIC: rejected, 50 m from existing footbridge FB-01 (<110 m).",
                 crossing_spec, funder),
            cand("SH-01", "shade", "tree_canopy", "Shade Corridor - North Spine",
                 180000, [(0, 80), (0, 500)], True, "SYNTHETIC: 3m verge available.",
                 "Drought-tolerant trees + solar shade canopy.", "Adjacent compounds"),
            cand("SW-01", "sidewalk", "bollard_level_ramps", "Continuous Sidewalk - South Spine",
                 220000, [(0, 0), (0, -400)], True, "SYNTHETIC: 4 garage ramps, cars on curb.",
                 "Anti-parking bollards + level walkway across garage ramps.", "Developers"),
            cand("M-01", "micromobility", "lts_safe_hub", "E-Scooter Dock - Far North",
                 150000, [(0, 1000), (0, 500)], True,
                 "SYNTHETIC: quiet street at dock, LTS 3 collector needs delineators.",
                 "15-unit solar e-scooter dock + protected connector along the collector.",
                 "Rabbit / Baddel", pin=(0, 1000)),
        ],
    }

    return City(b.g, buildings, overpasses, safety_zones, candidates, station)


def _as_osmnx_strings(g: nx.MultiDiGraph) -> nx.MultiDiGraph:
    """OSMnx saves every attribute as a string ("False", "60.0", WKT geometry).

    We do the same so the loader is tested against what Teammate 1 will really send.
    """
    out = nx.MultiDiGraph(**{k: str(v) for k, v in g.graph.items()})
    for n, d in g.nodes(data=True):
        out.add_node(n, **{k: str(v) for k, v in d.items()})
    for u, v, d in g.edges(data=True):
        out.add_edge(u, v, **{k: (val.wkt if k == "geometry" else str(val))
                              for k, val in d.items()})
    return out


def write_contract_files(city: City, out_dir) -> None:
    """Write the city as Teammate 1's real files, so loaders are tested on the same path."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    nx.write_graphml(_as_osmnx_strings(city.graph), out / "ground_graph.graphml")
    city.buildings.to_file(out / "buildings_3d.gpkg", driver="GPKG")
    city.overpasses.to_file(out / "existing_overpasses.gpkg", driver="GPKG")
    city.safety_zones.to_file(out / "safety_zones.gpkg", driver="GPKG")
    (out / "audited_candidates.json").write_text(json.dumps(city.candidates, indent=2))
