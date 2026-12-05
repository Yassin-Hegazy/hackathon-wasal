"""shadows.py: sun position, building shadows and the shaded share of streets."""

import numpy as np
import pytest
import shapely
from shapely.geometry import LineString, box

from wasl.params import Params
from wasl.shadows import (Sun, building_shadows, halfwidth, shade_at, street_sigma,
                          sun_positions)
from wasl.synthetic import STATION_LAT, STATION_LON


@pytest.fixture(scope="module")
def suns():
    return sun_positions(STATION_LAT, STATION_LON)


def east_sun(elevation=45.0) -> Sun:
    """A made-up sun due east (azimuth 90) at the given elevation."""
    return Sun("08:00", None, elevation, 90.0)


# --- the sun --------------------------------------------------------------------------

def test_sun_on_a_july_day_at_narges(suns):
    assert suns["13:30"].elevation > 70                      # nearly overhead
    morning = suns["08:00"]
    assert 15 <= morning.elevation <= 40
    assert 60 <= morning.azimuth <= 120                      # in the east


def test_timestamps_are_cairo_summer_time(suns):
    for t, sun in suns.items():
        assert sun.timestamp.utcoffset().total_seconds() == 3 * 3600, t
        assert sun.timestamp.strftime("%H:%M") == t


def test_wrong_time_zone_data_warns_loudly(monkeypatch):
    # Pretend the installed tzdata forgot Egypt's summer time.
    monkeypatch.setattr("wasl.shadows.SUMMER_UTC_OFFSET_H", 2)
    with pytest.warns(UserWarning, match="hour off"):
        sun_positions(STATION_LAT, STATION_LON)


# --- one building's shadow ------------------------------------------------------------

def test_shadow_points_away_from_the_sun():
    # 10 m tall, sun in the east at 45 degrees: a 10 m shadow to the WEST.
    shadow = building_shadows([box(0, 0, 10, 10)], [10.0], east_sun(45), 300)[0]
    assert shadow.bounds == pytest.approx((-10, 0, 10, 10))
    assert shadow.area == pytest.approx(200)


def test_shadow_length_is_capped():
    # Sun 1 degree up: 10 / tan(1 deg) = 573 m, capped at 300 m.
    shadow = building_shadows([box(0, 0, 10, 10)], [10.0], east_sun(1), 300)[0]
    assert shadow.bounds[0] == pytest.approx(-300)


def test_buildings_without_height_cast_nothing():
    shadows = building_shadows([box(0, 0, 10, 10), box(20, 0, 30, 10)], [0.0, np.nan],
                               east_sun(), 300)
    assert len(shadows) == 0


# --- shade on streets -----------------------------------------------------------------

def test_halfwidths_by_street_type():
    table = Params().shade_halfwidth_m
    assert halfwidth("primary", table) == 15 and halfwidth("trunk_link", table) == 15
    assert halfwidth("secondary", table) == 12 and halfwidth("tertiary", table) == 8
    assert halfwidth("residential", table) == 5 and halfwidth("footway", table) == 2
    assert halfwidth("['service', 'footway']", table) == 5      # OSMnx merged ways
    assert halfwidth(["path", "residential"], table) == 2
    assert halfwidth("steps", table) == 5 and halfwidth(None, table) == 5


def test_west_side_shaded_at_8_east_side_not(suns):
    # A 30 m tall block, 20 x 20 m; footways 5 m west and 5 m east of it.
    sun = suns["08:00"]                                       # low, in the east
    building = box(0, 0, 20, 20)
    west, east = LineString([(-5, 0), (-5, 20)]), LineString([(25, 0), (25, 20)])
    sigma, shadows = shade_at(sun, [west, east], ["footway", "footway"], [building], [30.0])
    assert len(shadows) == 1
    assert sigma[0] > 0.8                                     # mostly shaded
    assert sigma[1] == 0                                      # in full sun


def test_overlapping_shadows_count_once():
    street = LineString([(-5, 0), (-5, 10)])
    one = street_sigma([street], ["footway"], building_shadows(
        [box(0, 0, 10, 10)], [20.0], east_sun(), 300))
    two = street_sigma([street], ["footway"], building_shadows(
        [box(0, 0, 10, 10), box(0, 0, 10, 10)], [20.0, 20.0], east_sun(), 300))
    assert two == pytest.approx(one)
    assert 0 < one[0] <= 1


def test_sigma_always_between_0_and_1(suns):
    rng = np.random.default_rng(1)
    corners = rng.uniform(-200, 200, (60, 2))
    buildings = [box(x, y, x + rng.uniform(5, 40), y + rng.uniform(5, 40)) for x, y in corners]
    heights = rng.uniform(3, 60, 60)
    streets = [LineString(rng.uniform(-250, 250, (2, 2))) for _ in range(80)]
    kinds = rng.choice(["primary", "residential", "footway", "unclassified"], 80)
    for sun in suns.values():
        sigma, _ = shade_at(sun, streets, kinds, buildings, heights)
        assert ((sigma >= 0) & (sigma <= 1)).all(), sun.time


def test_sun_down_shades_everything():
    sigma, shadows = shade_at(Sun("19:30", None, -2.0, 290.0),
                              [LineString([(0, 0), (50, 0)])] * 3, ["primary"] * 3,
                              [box(100, 100, 110, 110)], [10.0])
    assert (sigma == 1).all() and len(shadows) == 0


def test_a_street_with_no_shadows_near_it_is_unshaded():
    far = building_shadows([box(1000, 1000, 1010, 1010)], [10.0], east_sun(), 300)
    assert street_sigma([LineString([(0, 0), (50, 0)])], ["primary"], far)[0] == 0
    assert shapely.area(far[0]) > 0


# --- on the synthetic city, through load_network ----------------------------------------

@pytest.fixture(scope="module")
def shaded_net(contract_dir, buildings):
    from wasl.graph import load_network
    return load_network(contract_dir, buildings=buildings)


def mean_street_sigma(net, time):
    return net.sigma[time][~net.is_crossing].mean()


def test_official_mean_shade_at_1330_is_lower_than_at_0800(shaded_net):
    # WORK_SPLIT pass test: the midday sun is high, so shadows are short.
    assert mean_street_sigma(shaded_net, "13:30") < mean_street_sigma(shaded_net, "08:00")


def test_every_edge_gets_shade_in_0_to_1(shaded_net):
    for t, sigma in shaded_net.sigma.items():
        assert len(sigma) == shaded_net.n_edges, t                 # split halves included
        assert ((sigma >= 0) & (sigma <= 1)).all(), t
    assert set(shaded_net.shadows) == {"08:00", "13:30", "19:30"}
    assert "footbridge" in set(shaded_net.highway)                # FB-01, added by the loader


def test_split_halves_get_their_own_shade(city, buildings, tmp_path):
    # A mid-block crossing at x = 150 splits both carriageways (see test_snapping.py).
    # Shade is computed after the split, so each half is measured on its own strip.
    from test_snapping import crossing, write_city
    from wasl.graph import load_network
    from wasl.shadows import street_sigma
    net = load_network(write_city(city, tmp_path, [crossing(city, "X-06", 150)]),
                       buildings=buildings)
    halves = [e for e in range(net.n_edges) if not net.is_crossing[e]
              and any(str(net.node_ids[n]).startswith("split-") for n in (net.u[e], net.v[e]))]
    assert len(halves) == 4                                   # two per carriageway
    for t in ("08:00", "13:30", "19:30"):
        alone = street_sigma([net.geoms[e] for e in halves], net.highway[halves],
                             net.shadows[t])
        assert net.sigma[t][halves] == pytest.approx(alone), t
    assert net.sigma["19:30"][halves].max() > 0          # the low evening sun reaches them


def test_no_buildings_or_shadows_off_keeps_the_old_zeros(contract_dir, buildings, net):
    from wasl.graph import load_network
    off = load_network(contract_dir, Params(use_shadows=False), buildings=buildings)
    for n in (net, off):                     # conftest's net is loaded without buildings
        assert all((s == 0).all() for s in n.sigma.values())
        assert n.shadows is None


def test_shade_fix_still_reaches_90_percent(shaded_net, candidates):
    from wasl.graph import CostModel, combine_fixes
    model = CostModel(shaded_net, candidates=candidates)
    changed, rows = model._fixed_rows(combine_fixes(model.fixes, ["SH-01"]))
    before = shaded_net.sigma["13:30"][changed]
    assert rows["sigma"]["13:30"] == pytest.approx(np.maximum(before, 0.9))
    assert rows["sigma"]["08:00"] == pytest.approx(shaded_net.sigma["08:00"][changed])


def test_priced_lighting_changes_evening_impedance_only(shaded_net, candidates):
    from dataclasses import replace
    from wasl.graph import CostModel
    proposal = next(c for c in candidates if c["id"] == "SH-01")
    unmeasured = replace(shaded_net, zones=None, social=np.full_like(shaded_net.social, 10))
    model = CostModel(unmeasured,
                      candidates=[dict(proposal, lighting_scenario=True, bill={"solar_led_pole": 1})])
    fixes = model.overrides([proposal["id"]])
    edges = fixes.lighting
    assert edges.size
    for time in ("08:00", "19:30"):
        baseline = model.edge_costs("evening_female", time)
        improved = model.edge_costs("evening_female", time, fixes)
        if time == "19:30":
            assert (improved.cost[edges] < baseline.cost[edges]).all()
        else:
            assert improved.cost[edges] == pytest.approx(baseline.cost[edges])


def test_shade_only_helps(shaded_net, net, candidates, buildings):
    from wasl.demand import assign_buildings, evaluate
    from wasl.graph import CostModel
    riders = {}
    for name, n in (("shadows", shaded_net), ("no shadows", net)):
        riders[name] = evaluate(CostModel(n, candidates=candidates),
                                assign_buildings(n, buildings)).riders
    assert riders["shadows"] >= riders["no shadows"]


# --- exports ------------------------------------------------------------------------------

def coords_of(fc) -> np.ndarray:
    """Every [lon, lat] in a FeatureCollection."""
    return np.vstack([shapely.get_coordinates(shapely.geometry.shape(f["geometry"]))
                      for f in fc["features"]])


def near_narges(xy) -> bool:
    lon, lat = xy[:, 0], xy[:, 1]
    return bool(((31.40 < lon) & (lon < 31.52) & (29.97 < lat) & (lat < 30.09)).all())


def test_streets_geojson_for_the_web_map(shaded_net, tmp_path):
    import json
    import geopandas as gpd
    from wasl.shadows import streets_geojson
    fc = streets_geojson(shaded_net)
    assert fc["type"] == "FeatureCollection" and len(fc["features"]) == shaded_net.n_edges
    assert near_narges(coords_of(fc))
    assert all(f["geometry"]["type"] == "LineString" for f in fc["features"])
    first = fc["features"][0]["properties"]
    assert set(first) == {"edge", "highway", "sigma_08", "sigma_13", "sigma_19", "lts",
                          "social_band", "dog_band", "crossing_type"}
    bands = {"safe", "risk", "danger", "grave_danger"}
    for f in fc["features"]:
        pr = f["properties"]
        assert all(0 <= pr[k] <= 1 for k in ("sigma_08", "sigma_13", "sigma_19"))
        assert pr["social_band"] in bands and pr["dog_band"] in bands
    # The synthetic zones: one grave social danger, one dog risk, the rest safe.
    social = {f["properties"]["social_band"] for f in fc["features"]}
    assert {"safe", "grave_danger"} <= social
    # At most 6 decimals, and GDAL reads it back as WGS84 GeoJSON.
    xy = coords_of(fc)
    assert np.allclose(xy, np.round(xy, 6))
    path = tmp_path / "streets.geojson"
    path.write_text(json.dumps(fc), encoding="utf-8")
    back = gpd.read_file(path)
    assert len(back) == shaded_net.n_edges and back.crs.to_epsg() == 4326


def test_shadows_geojson_per_time(shaded_net):
    from wasl.shadows import shadows_geojson
    for t, polygons in shaded_net.shadows.items():
        fc = shadows_geojson(polygons, t)
        assert len(fc["features"]) == len(polygons) > 0, t
        assert all(f["geometry"]["type"] == "Polygon" for f in fc["features"])
        assert near_narges(coords_of(fc)), t
    assert shadows_geojson(np.array([], dtype=object), "19:30")["features"] == []


def test_band_names():
    from wasl.shadows import band_name
    bands = Params().bands
    assert [band_name(s, bands) for s in (10, 8, 7, 5, 4, 2, 1, 0)] == [
        "safe", "safe", "risk", "risk", "danger", "danger", "grave_danger", "grave_danger"]


# --- timing ----------------------------------------------------------------------------

from real_size import WALK_GRAPH  # noqa: E402


@pytest.mark.skipif(not WALK_GRAPH.exists(), reason="data/processed/walk_graph.graphml missing")
def test_timing_shadows_real_size(tmp_path, capsys):
    # The real OSM walk graph with ~7,255 fake 10 x 10 m buildings of random heights.
    # Shade is computed once per run; a cache is only worth it above ~30 s.
    import time
    import warnings
    from real_size import real_size_city
    from wasl.graph import load_network
    from wasl.shadows import compute_shade
    buildings = real_size_city(tmp_path)
    buildings["height_m"] = np.random.default_rng(5).uniform(3, 60, len(buildings))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")                       # fake data: snap warnings
        net = load_network(tmp_path)
    start = time.perf_counter()
    sigma, shadows, _ = compute_shade(net.geoms, net.highway, buildings,
                                      STATION_LAT, STATION_LON)
    seconds = time.perf_counter() - start
    street = ~net.is_crossing
    means = ", ".join(f"{t} {s[street].mean():.3f}" for t, s in sigma.items())
    with capsys.disabled():
        print(f"\n[timing] shadows real size ({net.n_edges} edges, {len(buildings)} buildings, "
              f"3 times): {seconds:.1f} s\n  mean street sigma: {means}")
    assert all(((s >= 0) & (s <= 1)).all() for s in sigma.values())
