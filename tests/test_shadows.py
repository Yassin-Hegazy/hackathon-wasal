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
