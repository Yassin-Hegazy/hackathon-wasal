"""Shade the building model misses: tree canopy and the monorail viaduct.

shadows.py casts shade from buildings only (params.known_limitations), so every street under a tree or under the
viaduct counts as full sun at 13:30. This module adds both as shade casters, for the same sun:

  * trees    ESA WorldCover 2021 v200 (10 m, class 10 "tree cover"; free, AWS open data). Each tree pixel is a
             10 m canopy block, tree_height_m tall (Cairo street trees: ficus, casuarina, 5-8 m). Its shadow is the
             convex hull of the block and the block moved along the sun, as for a building; the ground under the
             canopy counts as shaded. 10 m pixels miss single thin trees and can merge a tree into the pixel next
             to it, so this is a screening layer, not a tree survey.
  * viaduct  OSM railway=monorail ways (the Cairo monorail, elevated through Narges; one way per track, the two
             tracks ~9-10 m apart). Each track's deck is a strip viaduct_halfwidth_m either side of its line, between viaduct_deck_m[0] and [1] above the street.
             An elevated deck's shadow does not start at its footprint: it is the hull of the deck moved by the
             bottom height and by the top height. The line is cut into ~20 m pieces first, so a curve's hull
             stays a thin strip.

Only with Params.canopy=True; off, every result is as before.
"""
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import shapely

WC_FILE = Path("data/raw/worldcover/worldcover_2021_narges.tif")
WC_URL = ("/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
          "ESA_WorldCover_10m_2021_v200_N30E030_Map.tif")
# W S E N, degrees. The tile starts at 30.0 N; the station's 1.55 km catchment reaches 30.011 N.
WC_WINDOW = (31.425, 30.0, 31.495, 30.055)
TREE_CLASS = 10
OSM_FILE = Path("data/raw/narges.osm")


def fetch_worldcover(out_path) -> Path:
    """Cut the Narges window out of the public WorldCover 2021 tile (AWS open data, no account) into out_path."""
    import rasterio
    from rasterio.windows import from_bounds

    out_path = Path(out_path)
    if out_path.exists():
        return out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(WC_URL) as src:
        win = from_bounds(*WC_WINDOW, transform=src.transform).round_offsets().round_lengths()
        a = src.read(1, window=win)
        prof = src.profile | dict(driver="GTiff", width=a.shape[1], height=a.shape[0],
                                  transform=src.window_transform(win), tiled=False, compress="deflate")
        prof.pop("blockxsize", None); prof.pop("blockysize", None)
    with rasterio.open(out_path, "w", **prof) as dst:
        dst.write(a, 1)
    return out_path


def _to_utm(lon, lat):
    from pyproj import Transformer
    tr = Transformer.from_crs("EPSG:4326", "EPSG:32636", always_xy=True)
    return tr.transform(np.asarray(lon, float), np.asarray(lat, float))


def tree_blocks(path) -> np.ndarray:
    """Tree-cover pixels as polygons in EPSG:32636; each row's runs of tree pixels are merged into one block."""
    import rasterio

    with rasterio.open(path) as src:
        a = src.read(1)
        T = src.transform
    tree = a == TREE_CLASS
    rows, starts, ends = [], [], []
    for r in np.flatnonzero(tree.any(1)):
        d = np.diff(np.r_[0, tree[r].astype(np.int8), 0])
        s, e = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        rows += [r] * len(s); starts += list(s); ends += list(e)
    if not rows:
        return np.array([], dtype=object)
    rows, starts, ends = map(np.asarray, (rows, starts, ends))
    # corners (col, row) -> lon/lat -> UTM; 4 corners per block
    cc = np.stack([np.c_[starts, rows], np.c_[ends, rows], np.c_[ends, rows + 1], np.c_[starts, rows + 1]], 1)
    lon = T.c + cc[..., 0] * T.a + cc[..., 1] * T.b
    lat = T.f + cc[..., 0] * T.d + cc[..., 1] * T.e
    x, y = _to_utm(lon.ravel(), lat.ravel())
    ring = np.stack([x, y], -1).reshape(-1, 4, 2)
    return shapely.polygons(ring)


def viaduct_lines(osm_path=OSM_FILE) -> np.ndarray:
    """OSM railway=monorail ways as linestrings in EPSG:32636."""
    root = ET.parse(osm_path).getroot()
    nodes = {n.get("id"): (float(n.get("lon")), float(n.get("lat"))) for n in root.iter("node")}
    lines = []
    for w in root.iter("way"):
        tags = {t.get("k"): t.get("v") for t in w.iter("tag")}
        if tags.get("railway") != "monorail":
            continue
        pts = [nodes[nd.get("ref")] for nd in w.iter("nd") if nd.get("ref") in nodes]
        if len(pts) >= 2:
            x, y = _to_utm(*np.array(pts).T)
            lines.append(shapely.linestrings(np.c_[x, y]))
    return np.array(lines, dtype=object)


def viaduct_pieces(lines, halfwidth: float, piece_m: float = 20.0) -> np.ndarray:
    """The deck as ~piece_m long flat-capped strips (short enough that a convex hull stays a strip)."""
    pieces = []
    for ln in lines:
        c = shapely.get_coordinates(shapely.segmentize(ln, piece_m))
        segs = shapely.linestrings(np.stack([c[:-1], c[1:]], 1))
        pieces.append(shapely.buffer(segs, halfwidth, cap_style="flat"))
    return np.concatenate(pieces) if pieces else np.array([], dtype=object)


def elevated_shadows(polys, z_bottom: float, z_top: float, sun, max_shadow_m: float) -> np.ndarray:
    """Shadow of slabs between z_bottom and z_top: hull of the slab moved by the bottom and by the top height."""
    polys = np.asarray(polys, dtype=object)
    if not sun.is_up or len(polys) == 0:
        return np.array([], dtype=object)
    tan_e = np.tan(np.radians(sun.elevation))
    az = np.radians(sun.azimuth)
    d = np.array([-np.sin(az), -np.cos(az)])
    lo, hi = min(z_bottom / tan_e, max_shadow_m), min(z_top / tan_e, max_shadow_m)
    corners, owner = shapely.get_coordinates(polys, return_index=True)
    points = np.vstack([corners + lo * d, corners + hi * d])
    owners = np.concatenate([owner, owner])
    order = np.argsort(owners, kind="stable")
    return shapely.convex_hull(shapely.multipoints(points[order], indices=owners[order]))


def canopy_shadows(sun, params, root=None) -> np.ndarray:
    """Tree + viaduct shadow polygons (EPSG:32636) for one sun position."""
    from wasl.shadows import building_shadows

    root = Path(root) if root else Path(__file__).resolve().parents[2]
    out = []
    trees = tree_blocks(fetch_worldcover(root / WC_FILE))
    if len(trees):
        out.append(building_shadows(trees, np.full(len(trees), params.tree_height_m), sun, params.max_shadow_m))
    deck = viaduct_pieces(viaduct_lines(root / OSM_FILE), params.viaduct_halfwidth_m)
    out.append(elevated_shadows(deck, *params.viaduct_deck_m, sun, params.max_shadow_m))
    out = [o for o in out if len(o)]
    return np.concatenate(out) if out else np.array([], dtype=object)
