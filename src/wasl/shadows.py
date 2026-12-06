"""Building shadows: how much of each street is shaded at 08:00, 13:30 and 19:30.

Before this, every street's shaded share (sigma) was 0, so the 13:30 heat penalty
hit every street in full and a shade fix was the only shade in town. Here the
GlobalBuildingAtlas heights cast real shadows:

1. Sun position (pvlib) at the station on params.shadow_date (a hot July day), at
   the three times, in Cairo local time. Egypt is on summer time (UTC+3) in July;
   if the installed time-zone data says otherwise we warn loudly, because the sun
   would then be an hour off.
2. One building's shadow: the sun at elevation e casts a shadow of length
   L = height / tan(e) (capped at params.max_shadow_m, so a sun near the horizon
   doesn't paint kilometre-long shadows), pointing AWAY from the sun. With the
   azimuth a measured clockwise from north and EPSG:32636's x = east, y = north:
       dx = -L sin(a),  dy = -L cos(a)
   The shadow is the convex hull of the footprint and the footprint moved by
   (dx, dy). APPROXIMATION: for an L- or U-shaped footprint the hull also fills the
   notch, so concave buildings cast slightly too much shadow.
   Sun down (elevation <= 0): no sun, no heat, so sigma = 1 everywhere.
3. Shade on a street: people walk along its sides, not its centerline, so each
   edge is widened by a half-width that depends on its highway type
   (params.shade_halfwidth_m, flat ends). sigma = shaded area of that strip /
   its area, in [0, 1]. Shadows are found per edge with an STRtree, never one
   giant union.

Only buildings cast shade: trees and the monorail viaduct are not modeled (see
params.known_limitations).

Exports (written by scripts/03_run_optimization.py): the shadow polygons per time
for QGIS and the video's shadow sweep (shadows_geojson), and every street with its
shade, LTS and safety bands for the web map (streets_geojson). Both in WGS84.
"""

import ast
from dataclasses import dataclass
import warnings

import numpy as np
import pandas as pd
import pvlib
from pyproj import Transformer
import shapely
import shapely.geometry
from shapely import STRtree

from wasl.params import TIMES, Params

TIMEZONE = "Africa/Cairo"
SUMMER_UTC_OFFSET_H = 3          # Egypt's summer time, late April to late October


@dataclass
class Sun:
    time: str                    # "08:00" | "13:30" | "19:30"
    timestamp: pd.Timestamp      # local, tz-aware
    elevation: float             # degrees above the horizon (with refraction)
    azimuth: float               # degrees clockwise from north

    @property
    def is_up(self) -> bool:
        return self.elevation > 0


def sun_positions(lat: float, lon: float, params: Params = None, times=TIMES) -> dict:
    """{time: Sun} at (lat, lon) on params.shadow_date, Cairo local time."""
    p = params or Params()
    stamps = pd.DatetimeIndex([pd.Timestamp(f"{p.shadow_date} {t}") for t in times])
    stamps = stamps.tz_localize(TIMEZONE)
    offset_h = stamps[0].utcoffset().total_seconds() / 3600
    if stamps[0].month in (5, 6, 7, 8, 9) and offset_h != SUMMER_UTC_OFFSET_H:
        warnings.warn(
            f"!!! {TIMEZONE} on {p.shadow_date} is UTC{offset_h:+.0f} in the installed "
            f"time-zone data, but Egypt is on summer time (UTC+{SUMMER_UTC_OFFSET_H}) then. "
            f"Every shadow will be an hour off: update tzdata (pip install -U tzdata). !!!")
    pos = pvlib.solarposition.get_solarposition(stamps, lat, lon)
    return {t: Sun(t, s, float(pos["apparent_elevation"].iloc[i]), float(pos["azimuth"].iloc[i]))
            for i, (t, s) in enumerate(zip(times, stamps))}


def building_shadows(footprints, heights, sun: Sun, max_shadow_m: float) -> np.ndarray:
    """One shadow polygon per building (see the module docstring, step 2).

    footprints: shapely polygons in EPSG:32636; heights: meters. Buildings with no
    height or no footprint cast nothing. Returns an empty array when the sun is down."""
    footprints = np.asarray(footprints, dtype=object)
    heights = np.asarray(heights, dtype=float)
    keep = (heights > 0) & ~shapely.is_empty(footprints) & ~shapely.is_missing(footprints)
    if not sun.is_up or not keep.any():
        return np.array([], dtype=object)
    footprints, heights = footprints[keep], heights[keep]

    length = np.minimum(heights / np.tan(np.radians(sun.elevation)), max_shadow_m)
    az = np.radians(sun.azimuth)
    shift = np.column_stack([-length * np.sin(az), -length * np.cos(az)])
    # Every corner of every footprint, then the same corners moved along the shadow;
    # one multipoint per building, and its convex hull is the shadow.
    corners, owner = shapely.get_coordinates(footprints, return_index=True)
    points = np.vstack([corners, corners + shift[owner]])
    owners = np.concatenate([owner, owner])
    order = np.argsort(owners, kind="stable")       # shapely wants each building's points together
    return shapely.convex_hull(shapely.multipoints(points[order], indices=owners[order]))


def halfwidth(highway, table: dict) -> float:
    """Shade half-width in meters for an OSM highway value.

    "primary_link" counts as "primary". OSMnx writes a street merged from several
    ways as a list, read back from graphml as the string "['residential', 'service']":
    the first type counts. Anything not in the table gets table["default"]."""
    if isinstance(highway, str) and highway.startswith("["):
        try:
            highway = ast.literal_eval(highway)
        except (ValueError, SyntaxError):
            pass
    if isinstance(highway, (list, tuple)):
        highway = highway[0] if highway else ""
    hw = str(highway or "").strip().removesuffix("_link")
    return float(table.get(hw, table["default"]))


def street_sigma(edge_geoms, highways, shadows, params: Params = None) -> np.ndarray:
    """Shaded share (0-1) of each edge's walking strip under the given shadows."""
    p = params or Params()
    geoms = np.asarray(edge_geoms, dtype=object)
    widths = np.array([halfwidth(h, p.shade_halfwidth_m) for h in highways])
    strips = shapely.buffer(geoms, widths, cap_style="flat")
    area = shapely.area(strips)
    sigma = np.zeros(len(geoms))
    if len(shadows) == 0 or len(geoms) == 0:
        return sigma

    # (edge, shadow) pairs that touch, grouped by edge.
    edge, shadow = STRtree(shadows).query(strips, predicate="intersects")
    if len(edge) == 0:
        return sigma
    order = np.argsort(edge, kind="stable")
    edge, shadow = edge[order], shadow[order]
    pieces = shapely.intersection(strips[edge], shadows[shadow])
    starts = np.flatnonzero(np.r_[True, edge[1:] != edge[:-1]])
    for group in np.split(np.arange(len(edge)), starts[1:]):
        e = edge[group[0]]
        # One shadow: its piece. Several: union them, or overlaps would count twice.
        shaded = (shapely.area(pieces[group[0]]) if len(group) == 1
                  else shapely.area(shapely.union_all(pieces[group])))
        if area[e] > 0:
            sigma[e] = shaded / area[e]
    return np.clip(sigma, 0.0, 1.0)


def shade_at(sun: Sun, edge_geoms, highways, footprints, heights, params: Params = None):
    """(sigma per edge, shadow polygons) for one time of day. Sun down: all 1."""
    p = params or Params()
    if not sun.is_up:
        return np.ones(len(edge_geoms)), np.array([], dtype=object)
    shadows = building_shadows(footprints, heights, sun, p.max_shadow_m)
    return street_sigma(edge_geoms, highways, shadows, p), shadows


def compute_shade(edge_geoms, highways, buildings, lat: float, lon: float,
                  params: Params = None) -> tuple:
    """({time: sigma per edge}, {time: shadow polygons}, {time: Sun}) for every time.

    buildings: Contract A buildings (GeoDataFrame with height_m), any CRS."""
    p = params or Params()
    b = buildings.to_crs("EPSG:32636")
    footprints, heights = b.geometry.values, b["height_m"].astype(float).fillna(0).values
    suns = sun_positions(lat, lon, p)
    sigma, shadows = {}, {}
    for t, sun in suns.items():
        if getattr(p, "canopy", False) and sun.is_up:
            # trees + monorail viaduct on top of the buildings (wasl.canopy; opt-in)
            from wasl.canopy import canopy_shadows
            sh = np.concatenate([building_shadows(footprints, heights, sun, p.max_shadow_m), canopy_shadows(sun, p)])
            sigma[t], shadows[t] = street_sigma(edge_geoms, highways, sh, p), sh
        else:
            sigma[t], shadows[t] = shade_at(sun, edge_geoms, highways, footprints, heights, p)
    return sigma, shadows, suns


# --- Exports for the map and the video ---------------------------------------------------

_TO_WGS = Transformer.from_crs("EPSG:32636", "EPSG:4326", always_xy=True)
DECIMALS = 6                     # ~0.1 m: plenty for a map, and keeps the files small
BAND_NAMES = ("safe", "risk", "danger", "grave_danger")    # params.bands, in order


def _to_wgs84(geoms) -> np.ndarray:
    """EPSG:32636 geometries -> WGS84 [lon, lat], rounded to DECIMALS."""
    def convert(xy):
        lon, lat = _TO_WGS.transform(xy[:, 0], xy[:, 1])
        return np.round(np.column_stack([lon, lat]), DECIMALS)
    return shapely.transform(np.asarray(geoms, dtype=object), convert)


def _collection(geoms, properties: list) -> dict:
    return dict(type="FeatureCollection", features=[
        dict(type="Feature", geometry=shapely.geometry.mapping(g), properties=props)
        for g, props in zip(_to_wgs84(geoms), properties)])


def shadows_geojson(polygons, time: str) -> dict:
    """One time's shadow polygons as a WGS84 FeatureCollection (empty: sun down)."""
    return _collection(polygons, [dict(time=time)] * len(polygons))


def band_name(score: int, bands) -> str:
    """A 0-10 safety score's band: "safe" (8-10), "risk", "danger", "grave_danger" (0-1)."""
    for (lowest, _), name in zip(bands, BAND_NAMES):
        if score >= lowest:
            return name
    return BAND_NAMES[-1]


def streets_geojson(net, params: Params = None) -> dict:
    """Every edge as a WGS84 LineString with what the web map colors it by:
    sigma_08/13/19 (shaded share), lts, social and dog band, crossing_type."""
    p = params or Params()
    sigma = {t: net.sigma[t] for t in TIMES}
    props = [dict(edge=e, highway=str(net.highway[e]) if net.highway is not None else "",
                  sigma_08=round(float(sigma["08:00"][e]), 3),
                  sigma_13=round(float(sigma["13:30"][e]), 3),
                  sigma_19=round(float(sigma["19:30"][e]), 3),
                  lts=int(net.lts[e]),
                  social_band=band_name(int(net.social[e]), p.bands),
                  dog_band=band_name(int(net.dogs[e]), p.bands),
                  crossing_type=str(net.crossing_type[e]))
             for e in range(net.n_edges)]
    return _collection(net.geoms, props)
