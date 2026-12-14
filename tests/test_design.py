"""The network designer: its fast model must say exactly what the engine says, and its rules must hold."""
import numpy as np
import pytest

from conftest import wgs_at
from wasl import design as D
from wasl.demand import assign_buildings, evaluate
from wasl.graph import CostModel
from wasl.params import Params


@pytest.fixture(scope="module")
def params():
    return Params(scooter_willing=0.35, scooter_footways=False)


@pytest.fixture(scope="module")
def world(net, buildings, params):
    return D.FastWorld(CostModel(net, params), assign_buildings(net, buildings, params), spacing_m=40.0)


def line(world, stops, legs, vans=2, peak=False):
    """A loop with made-up legs, timed by the same rule as LineDesigner.line."""
    p = world.p
    cycle = sum(legs) / p.shuttle_speed_m_per_min + (len(stops) + 1) * p.shuttle_dwell_min
    minutes = [cycle / vans / 2 + sum(legs[i + 1:]) / p.shuttle_speed_m_per_min + (len(stops) - i) * p.shuttle_dwell_min
               for i in range(len(stops))]
    return D.Line(tuple(stops), np.array(minutes, np.float32), cycle, float(sum(legs)), vans, peak, 0)


def service(world, ln, legs):
    hubs = [D._lonlat(world.net, world.stops[s]) for s in ln.stops]
    return dict(id="SH", category="shuttle", audit_pass=True, cost_egp=ln.cost, first_year_service_egp=ln.service_egp,
                lon=hubs[0][0], lat=hubs[0][1], coords_wgs84=[], hub_coords_wgs84=hubs,
                service=dict(legs_m=legs, vans=ln.vans, peak_only=ln.peak, station_walk_min=0.0,
                             path=[wgs_at(world.net, 0, 0), *hubs, wgs_at(world.net, 0, 0)]))


def far_stops(world, k):
    d = np.linalg.norm(world.net.xy[world.stops] - world.net.xy[world.net.station], axis=1)
    return [int(i) for i in np.argsort(-d)[:k]]


def test_fast_baseline_is_the_engine_baseline(world):
    assert world.score(objective=False) == pytest.approx(world.base.riders, rel=1e-5)


def test_docks_score_the_same_in_both_models(world, params):
    reachable = [k for k, e in enumerate(world.lane_edges) if e is not None]
    docks = reachable[:: max(1, len(reachable) // 3)][:3]
    new = D.to_candidates(world, docks, full=True)
    model = CostModel(world.net, params, new)
    assert not model.snap_failures
    got = evaluate(model, world.a, [c["id"] for c in new])
    assert got.riders == pytest.approx(world.score(docks, objective=False), rel=2e-3)


@pytest.mark.parametrize("peak", [False, True])
@pytest.mark.parametrize("seats", [8, 0.02])
def test_shuttles_score_the_same_in_both_models_even_when_full(net, buildings, peak, seats):
    p = Params(scooter_willing=0.35, scooter_footways=False, shuttle_seats=seats)
    w = D.FastWorld(CostModel(net, p), assign_buildings(net, buildings, p), spacing_m=40.0)
    stops, legs = far_stops(w, 2), [900.0, 250.0, 700.0]
    ln = line(w, stops, legs, peak=peak)
    model = CostModel(net, p, [service(w, ln, legs)])
    assert not model.snap_failures
    got = evaluate(model, w.a, ["SH"])
    assert got.riders > w.base.riders
    assert got.riders == pytest.approx(w.score(lines=[ln], objective=False), rel=1e-3)
    if seats < 1:
        assert got.shuttle_loads["SH"]["08:00"]["served"] < got.shuttle_loads["SH"]["08:00"]["requested"]


def test_peak_only_service_offers_no_midday_seats(world, params):
    legs = [900.0, 700.0]
    ln = line(world, far_stops(world, 1), legs, peak=True)
    model = CostModel(world.net, params, [service(world, ln, legs)])
    loads = evaluate(model, world.a, ["SH"]).shuttle_loads["SH"]
    assert loads["13:30"] == dict(requested=0.0, seats=0.0, served=0.0)
    assert loads["08:00"]["seats"] > 0


def test_designed_timetable_uses_the_given_legs(world, params):
    legs = [1000.0, 500.0, 750.0]
    ln = line(world, far_stops(world, 2), legs, vans=3)
    s = CostModel(world.net, params, [service(world, ln, legs)]).services["SH"]
    assert s.cycle_min == pytest.approx(2250 / 250 + 3 * params.shuttle_dwell_min)
    assert s.wait_min == pytest.approx(s.cycle_min / 6)
    assert s.minutes[-1] == pytest.approx(s.wait_min + 750 / 250 + params.shuttle_dwell_min)
    assert s.seats_per_hour == pytest.approx(60 * 8 * 3 / s.cycle_min)


def test_a_dock_needs_its_lanes(world, params):
    """Scooters stay off busy streets and footways unless the plan pays for a lane there."""
    need = [k for k, e in enumerate(world.lane_edges) if e]
    if not need:
        pytest.skip("no stop in the synthetic city needs a lane")
    new = D.to_candidates(world, [need[0]], full=False)
    model = CostModel(world.net, params, new)
    dock = next(c["id"] for c in new if c["category"] == "micromobility")
    assert evaluate(model, world.a, [dock]).scooter_riders == pytest.approx(0)
    both = evaluate(model, world.a, [c["id"] for c in new])
    assert both.scooter_riders >= 0 and both.riders >= world.base.riders - 1e-9


def test_costs_add_up(world):
    docks = [k for k, e in enumerate(world.lane_edges) if e is not None][:2]
    for full in (False, True):
        new = D.to_candidates(world, docks, full=full)
        assert sum(c["cost_egp"] for c in new) == pytest.approx(world.cost(docks, full=full), abs=3)
    units = world.units(docks).sum()
    assert world.cost(docks, full=True) - world.cost(docks) == pytest.approx(units * D.SCOOTER_EGP_YEAR)


def test_grow_respects_the_budget(world):
    for budget in (200_000, 500_000, 1_500_000):
        docks = world.grow(budget)
        assert world.cost(docks) <= budget
        assert world.score(docks) >= world.score() - 1e-6


def test_vans_go_round_the_block_instead_of_turning_in_the_street(tmp_path):
    """A straight two-way road forces a turn at its far stop; a ring road does not."""
    from types import SimpleNamespace as NS
    from pyproj import Transformer
    back = Transformer.from_crs(32636, 4326, always_xy=True)
    x0, y0 = 351_000.0, 3_322_000.0

    def osm(points, ways):
        rows = ["<osm>"]
        for k, (x, y) in points.items():
            lon, lat = back.transform(x0 + x, y0 + y)
            rows.append(f'<node id="{k}" lon="{lon:.9f}" lat="{lat:.9f}"/>')
        for k, refs in enumerate(ways):
            rows.append(f'<way id="w{k}">' + "".join(f'<nd ref="{r}"/>' for r in refs) + '<tag k="highway" v="residential"/></way>')
        path = tmp_path / f"m{len(ways)}_{len(points)}.osm"
        path.write_text("\n".join(rows + ["</osm>"]))
        return path

    def designer(path, stop):
        xy = np.array([[x0, y0], [x0 + stop[0], y0 + stop[1]]])
        w = NS(p=Params(), net=NS(xy=xy, sources=[0]), stops=np.array([0, 1]))
        return D.LineDesigner(w, D.DriveNet(path, (x0, y0)))

    road = designer(osm({"a": (0, 0), "b": (300, 0), "c": (600, 0)}, [["a", "b", "c"]]), (600, 0))
    ring = designer(osm({"a": (0, 0), "b": (300, 0), "c": (300, 300), "d": (0, 300)},
                        [["a", "b"], ["b", "c"], ["c", "d"], ["d", "a"]]), (300, 300))
    straight = road.line([1], 0, 2, False)
    assert straight.cycle_m == pytest.approx(1200 + 2 * D.TURN_M, abs=1)      # one turn out there, one at the station
    assert sum(straight.legs) == pytest.approx(straight.cycle_m)
    assert ring.line([1], 0, 2, False).cycle_m >= 1200 - 1
