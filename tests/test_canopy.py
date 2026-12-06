"""Tree + viaduct shade (wasl.canopy): off by default, shadows fall where the sun puts them."""
import numpy as np
import pandas as pd
import pytest
import shapely

from wasl.canopy import TREE_CLASS, elevated_shadows, tree_blocks, viaduct_lines, viaduct_pieces
from wasl.params import Params
from wasl.shadows import Sun


def _sun(elevation, azimuth):
    return Sun("13:30", pd.Timestamp("2026-07-15 13:30", tz="Africa/Cairo"), elevation, azimuth)


def test_canopy_off_by_default():
    assert Params().canopy is False


def test_elevated_deck_shadow_starts_away_from_the_deck():
    deck = shapely.box(0, -1.5, 20, 1.5)                    # 20 m of deck along x, 3 m wide
    sun = _sun(45.0, 180.0)                                 # due south, 45 deg: shadow falls north, 1 m per m of height
    sh = elevated_shadows([deck], 10.0, 13.0, sun, max_shadow_m=200.0)
    assert len(sh) == 1
    s = sh[0]
    assert not s.contains(shapely.Point(10, 0))             # nothing straight under a 10 m deck at 45 deg
    assert s.contains(shapely.Point(10, 11.5))              # the shadow is 10-13 m north, plus the deck's width
    assert s.bounds[1] == pytest.approx(8.5) and s.bounds[3] == pytest.approx(14.5)


def test_elevated_shadows_sun_down_is_empty():
    assert len(elevated_shadows([shapely.box(0, 0, 1, 1)], 10.0, 13.0, _sun(-5.0, 270.0), 200.0)) == 0


def test_viaduct_pieces_cover_the_line():
    line = shapely.linestrings([[0, 0], [100, 0]])
    pieces = viaduct_pieces([line], halfwidth=1.5, piece_m=20.0)
    assert len(pieces) == 5
    assert shapely.area(shapely.union_all(pieces)) == pytest.approx(100 * 3.0, rel=1e-6)   # flat caps: no overhang


def test_viaduct_lines_reads_only_monorail(tmp_path):
    osm = tmp_path / "x.osm"
    osm.write_text("""<osm>
      <node id="1" lat="30.02" lon="31.45"/><node id="2" lat="30.021" lon="31.45"/><node id="3" lat="30.02" lon="31.451"/>
      <way id="10"><nd ref="1"/><nd ref="2"/><tag k="railway" v="monorail"/></way>
      <way id="11"><nd ref="1"/><nd ref="3"/><tag k="highway" v="primary"/></way>
    </osm>""", encoding="utf-8")
    lines = viaduct_lines(osm)
    assert len(lines) == 1
    assert shapely.length(lines[0]) == pytest.approx(110.9, abs=1.0)    # 0.001 deg of latitude


def test_tree_blocks_merge_runs(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    from rasterio.transform import from_origin

    a = np.zeros((3, 6), np.uint8)
    a[0, 1:4] = TREE_CLASS                                  # one run of three pixels
    a[2, 0] = a[2, 5] = TREE_CLASS                          # two single pixels
    a[1, 2] = 50                                            # built-up: not a tree
    path = tmp_path / "wc.tif"
    with rasterio.open(path, "w", driver="GTiff", width=6, height=3, count=1, dtype="uint8", crs="EPSG:4326",
                       transform=from_origin(31.45, 30.02, 1e-4, 1e-4)) as dst:
        dst.write(a, 1)
    blocks = tree_blocks(path)
    assert len(blocks) == 3
    areas = sorted(shapely.area(blocks))
    assert areas[2] == pytest.approx(3 * areas[0], rel=0.01)        # the run is one block, three pixels wide
