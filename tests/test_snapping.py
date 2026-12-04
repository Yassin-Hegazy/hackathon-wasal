"""Snapping fixes and footbridges onto streets (graph.prepare_network).

Real OSM streets run 30-90 m between nodes, so these tests put points mid-block
on the synthetic arterials (nodes every 100 m) where nearest-node snapping fails.
"""

import copy

import geopandas as gpd
import numpy as np
import pytest
from pyproj import Transformer
from shapely.geometry import LineString

from conftest import node_at
from wasl.demand import assign_buildings, evaluate
from wasl.graph import CostModel, load_candidates, load_network, shortest_tree
from wasl.synthetic import CRS, write_contract_files

_TO_WGS = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)


def _origin(city):
    station = city.graph.nodes[city.station_node]
    return station["x"], station["y"]


def wgs(city, dx, dy):
    x0, y0 = _origin(city)
    lon, lat = _TO_WGS.transform(x0 + dx, y0 + dy)
    return [round(lon, 7), round(lat, 7)]


def crossing(city, cid, x, passed=True):
    """A crossing candidate across both carriageways at x (synthetic layout)."""
    lon, lat = wgs(city, x, 50)
    return dict(id=cid, category="crossing", subtype="jaywalk_arterial", title=cid,
                cost_egp=280000, lat=lat, lon=lon,
                coords_wgs84=[wgs(city, x, 20), wgs(city, x, 80)], audit_pass=passed,
                audit_evidence="TEST", civil_spec="TEST", target_funder="TEST")


def footbridge(city, fid, x, end_y=(20, 80)):
    """A stairs footbridge at x: 10 m of stairs out to the side, across, and back."""
    x0, y0 = _origin(city)
    pts = [(x, end_y[0]), (x - 10, end_y[0]), (x - 10, end_y[1]), (x, end_y[1])]
    return dict(overpass_id=fid, kind="footbridge", is_stairs=True,
                geometry=LineString([(x0 + dx, y0 + dy) for dx, dy in pts]))


def write_city(city, tmp_path, extra_candidates=(), extra_bridges=()):
    """The synthetic city plus some test candidates/footbridges, as contract files."""
    c = copy.copy(city)
    c.candidates = copy.deepcopy(city.candidates)
    c.candidates["candidates"] += list(extra_candidates)
    if extra_bridges:
        rows = city.overpasses.to_dict("records") + list(extra_bridges)
        c.overpasses = gpd.GeoDataFrame(rows, crs=CRS)
    write_contract_files(c, tmp_path)
    return tmp_path


def _street_meters(net, a, b):
    """Shortest walk in plain meters from a to b, never using a jaywalk link."""
    keep = net.crossing_type != "jaywalk"
    r = shortest_tree(net.n_nodes, net.u[keep], net.v[keep], net.length[keep],
                      np.zeros(keep.sum(), bool), [a], n_walk=net.n_nodes,
                      count_jaywalks=False)
    return r.time[b]


# --- Chunk 1: snap to streets, not nodes ---------------------------------------

def test_synthetic_city_needs_no_split(net, city):
    # Every synthetic fix sits on an existing node: preparing changes nothing.
    assert not any(str(i).startswith("split-") for i in net.node_ids)
    assert net.n_nodes == city.graph.number_of_nodes()
    assert net.footbridge_errors == []


def test_mid_block_crossing_splits_the_arterial_and_unlocks_riders(city, tmp_path, buildings):
    d = write_city(city, tmp_path, [crossing(city, "X-06", 150)])
    net = load_network(d)
    south, north = node_at(net, 150, 20), node_at(net, 150, 80)     # new nodes, 50 m mid-block
    assert {net.node_ids[south], net.node_ids[north]} <= {i for i in net.node_ids
                                                          if str(i).startswith("split-")}
    # The 100 -> 200 carriageway edge became two 50 m halves with the same attributes.
    halves = [k for k in range(net.n_edges) if south in (net.u[k], net.v[k])
              and not net.is_crossing[k]]
    assert sorted(net.length[halves]) == pytest.approx([50, 50], abs=0.01)   # 7-decimal WGS
    assert set(net.lts[halves]) == {4} and set(net.sidewalk[halves]) == {"arterial_exposed"}
    assert all(net.is_arterial[halves]) and all(net.geoms[k].length == pytest.approx(50, abs=0.01)
                                                 for k in halves)

    model = CostModel(net, candidates=load_candidates(d))
    link = model.fixes["X-06"].crossings
    assert len(link) == 1 and {link[0]["u"], link[0]["v"]} == {south, north}
    r = evaluate(model, assign_buildings(net, buildings), ["X-06"])
    assert r.unlocked > 0


def test_split_does_not_change_the_baseline(net, city, tmp_path, buildings):
    # Splitting an edge in two keeps its length and attributes, and buildings
    # only snap to graph nodes, so riders with no fixes don't depend on which
    # candidates are in the file.
    d = write_city(city, tmp_path, [crossing(city, "X-06", 150)])
    split = load_network(d)
    assert split.n_nodes == net.n_nodes + 2 and split.n_graph_nodes == net.n_nodes
    a_before, a_after = assign_buildings(net, buildings), assign_buildings(split, buildings)
    assert np.array_equal(a_before.node, a_after.node)
    for persona, time in (("captive", "08:00"), ("choice", "13:30"), ("wheelchair", "13:30")):
        t0 = CostModel(net).route_times(persona, time).time
        t1 = CostModel(split).route_times(persona, time).time
        assert t1[:net.n_nodes] == pytest.approx(t0, rel=1e-6)
    before = evaluate(CostModel(net), a_before)
    after = evaluate(CostModel(split), a_after)
    assert after.riders == pytest.approx(before.riders, rel=1e-6)


def test_mid_block_footbridge_is_no_shortcut(city, tmp_path):
    # FB-02 lands 50 m from the nearest nodes on both carriageways. Snapped to
    # nodes it would be an 80 m link from corner to corner; on the real streets,
    # going from corner to corner = 50 m + the 80 m bridge + 50 m.
    d = write_city(city, tmp_path, extra_bridges=[footbridge(city, "FB-02", -550)])
    net = load_network(d)
    assert net.footbridge_errors == []
    bridges = np.flatnonzero(net.crossing_type == "footbridge")
    assert len(bridges) == 2
    k = bridges[-1]
    ends = {tuple(np.round(net.xy[net.u[k]] - net.xy[net.station])),
            tuple(np.round(net.xy[net.v[k]] - net.xy[net.station]))}
    assert ends == {(-550, 20), (-550, 80)}
    assert net.length[k] == pytest.approx(80)
    meters = _street_meters(net, node_at(net, -600, 20), node_at(net, -600, 80))
    assert meters == pytest.approx(50 + 80 + 50)


def test_footbridge_far_from_streets_is_listed_not_linked(city, tmp_path):
    # FB-03's north end is 40 m into the grid block (x=-550 is between streets).
    d = write_city(city, tmp_path, extra_bridges=[footbridge(city, "FB-03", -550, (20, 150))])
    net = load_network(d)
    assert [e["id"] for e in net.footbridge_errors] == ["FB-03"]
    assert "15 m" in net.footbridge_errors[0]["reason"]
    assert (net.crossing_type == "footbridge").sum() == 1     # only FB-01


def test_crossing_links_are_never_split(city, tmp_path):
    # A point right on the jaywalk link at x = 0 (between the carriageways) snaps
    # to a carriageway instead: a split jaywalk would be counted twice.
    lon, lat = wgs(city, 0, 50)
    dock = dict(id="M-09", category="micromobility", subtype="t", title="t", cost_egp=1,
                lat=lat, lon=lon, coords_wgs84=[], audit_pass=True, audit_evidence="",
                civil_spec="", target_funder="")
    net = load_network(write_city(city, tmp_path, [dock]))
    assert (net.crossing_type == "jaywalk").sum() == 3
    assert not any(str(i).startswith("split-") for i in net.node_ids)
