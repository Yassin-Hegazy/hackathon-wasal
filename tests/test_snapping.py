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


def write_city(city, tmp_path, extra_candidates=(), extra_bridges=(), entrances="keep"):
    """The synthetic city plus some test candidates/footbridges, as contract files.
    entrances: "keep", None (drop the key), or a list of (dx, dy) points."""
    c = copy.copy(city)
    c.candidates = copy.deepcopy(city.candidates)
    c.candidates["candidates"] += list(extra_candidates)
    if entrances is None:
        del c.candidates["station"]["entrances"]
    elif entrances != "keep":
        c.candidates["station"]["entrances"] = [wgs(city, *e) for e in entrances]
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


# --- Chunk 2: station entrances -------------------------------------------------

def _north_building(buildings):
    """Index of the north-grid building at (100, 140): just across the arterial."""
    return int(np.flatnonzero(buildings["bldg_id"] == "B-008")[0])


def test_north_building_is_the_one_across_the_road(net, buildings):
    c = buildings.geometry.centroid.iloc[_north_building(buildings)]
    sx, sy = net.xy[net.station]
    assert (round(c.x - sx), round(c.y - sy)) == (100, 140)


def test_entrances_on_both_sides_remove_the_crossing(net, city, tmp_path, buildings):
    # With the only entrance south of the arterial, a home just north of it must
    # jaywalk (captive) or walk to a U-turn 900 m away (choice). An entrance on
    # the north side too means that home needs no crossing at all.
    i = _north_building(buildings)
    one = evaluate(CostModel(net), assign_buildings(net, buildings))
    assert one.jaywalks["captive", "08:00"][i] >= 1
    assert one.T["choice", "08:00"][i] > 20

    two_sides = load_network(write_city(city, tmp_path, entrances=[(0, 0), (0, 95)]))
    assert len(two_sides.entrances) == 2 and two_sides.entrance_errors == []
    north = two_sides.entrances[1]
    assert np.allclose(two_sides.xy[north] - two_sides.xy[two_sides.station], (0, 95), atol=0.05)
    both = evaluate(CostModel(two_sides), assign_buildings(two_sides, buildings))
    assert both.jaywalks["captive", "08:00"][i] == 0
    assert both.T["choice", "08:00"][i] < 10
    assert both.riders > one.riders


def test_every_entrance_is_a_source_in_both_layers(city, tmp_path, candidates):
    net = load_network(write_city(city, tmp_path, entrances=[(0, 0), (0, 95)]))
    model = CostModel(net, candidates=load_candidates(tmp_path))
    walk = model.route_times("choice", "08:00")
    assert all(walk.time[e] == 0 for e in net.entrances)
    scoot = model.route_times("choice", "08:00", model.overrides(["M-01"]))
    n = net.n_nodes
    assert all(scoot.time[e] == 0 for e in net.entrances)
    assert all(scoot.pred[e + n] < 0 for e in net.entrances)       # ride-layer twins: sources


def test_no_entrances_falls_back_to_nearest_node_with_a_warning(net, city, tmp_path):
    d = write_city(city, tmp_path, entrances=None)
    with pytest.warns(UserWarning, match="no station entrances given"):
        fallback = load_network(d)
    assert len(fallback.entrances) == 0 and fallback.sources == [fallback.station]
    assert np.allclose(fallback.xy[fallback.station], net.xy[net.station])


def test_entrance_off_the_streets_is_listed(city, tmp_path):
    # (-550, 150) is in the middle of a block, 50 m from any street.
    net = load_network(write_city(city, tmp_path, entrances=[(0, 0), (-550, 150)]))
    assert len(net.entrances) == 1
    assert [e["entrance"] for e in net.entrance_errors] == [1]
    with pytest.warns(UserWarning, match="no station entrance snapped"):
        load_network(write_city(city, tmp_path, entrances=[(-550, 150)]))


# --- Chunk 3: gate interventions -------------------------------------------------

def gate(city, cid, x, y, compound="C-01"):
    lon, lat = wgs(city, x, y)
    return dict(id=cid, category="gate", subtype="wall_opening", title=cid, cost_egp=60000,
                lat=lat, lon=lon, compound_id=compound, audit_pass=True,
                audit_evidence="TEST", civil_spec="TEST", target_funder="TEST")


def _compound_rows(buildings):
    return np.flatnonzero(buildings["compound_id"].fillna("") == "C-01")


def test_gate_facing_the_station_unlocks_the_compound(city, tmp_path, buildings):
    # C-01's only gate is on its north wall (600, 400), facing away from the
    # station. G-01 opens its south side towards the carriageway, 14 m away.
    d = write_city(city, tmp_path, [gate(city, "G-01", 600, 94)])
    net = load_network(d)
    model = CostModel(net, candidates=load_candidates(d))
    (g,) = model.fixes["G-01"].gates
    assert g["compound_id"] == "C-01" and g["node"] == node_at(net, 600, 80)

    a = assign_buildings(net, buildings)
    base, opened = evaluate(model, a), evaluate(model, a, ["G-01"])
    assert opened.unlocked > 0
    inside = _compound_rows(buildings)
    gained = opened.building_riders - base.building_riders
    assert (gained[inside] > 0).all()
    outside = np.setdiff1d(np.arange(len(buildings)), inside)
    assert np.allclose(gained[outside], 0)                # nobody else may use the gate
    # The walk is centroid -> opening x detour, then the outside node's time.
    i = inside[0]
    p = model.p
    walk = np.linalg.norm(a.xy[i] - g["xy"]) * p.detour_factor / p.speed_of("captive")
    t_node = model.route_times("captive", "08:00", model.overrides(["G-01"])).time[g["node"]]
    assert opened.T["captive", "08:00"][i] == pytest.approx(min(walk + t_node,
                                                                base.T["captive", "08:00"][i]))


def test_gate_for_another_compound_changes_nothing(city, tmp_path, buildings):
    d = write_city(city, tmp_path, [gate(city, "G-09", 600, 94, compound="C-99")])
    net = load_network(d)
    model = CostModel(net, candidates=load_candidates(d))
    r = evaluate(model, assign_buildings(net, buildings), ["G-09"])
    assert r.unlocked == pytest.approx(0, abs=1e-9)


def test_gate_far_from_streets_snaps_to_nothing(city, tmp_path):
    d = write_city(city, tmp_path, [gate(city, "G-08", 600, 200)])   # mid-compound
    net = load_network(d)
    with pytest.warns(UserWarning, match="G-08"):
        model = CostModel(net, candidates=load_candidates(d))
    assert "G-08" not in model.fixes                                # excluded (chunk 4)
    assert model.snap_failures == [dict(id="G-08", category="gate",
                                        reason="the wall opening is more than 15 m from any street")]


# --- Chunk 4: snap failures are excluded, and listed -------------------------------

def half_crossing(city, cid="X-07"):
    """A crossing whose north curb point is in the middle of a block (60 m from any
    street): only one of its ends snaps."""
    c = crossing(city, cid, 150)
    c["coords_wgs84"] = [wgs(city, 150, 20), wgs(city, 150, 140)]
    return c


def test_partly_snapped_candidate_is_excluded_from_wasl_and_naive(city, tmp_path, buildings):
    from wasl.optimizer import optimize
    d = write_city(city, tmp_path, [half_crossing(city)])
    net, cands = load_network(d), load_candidates(d)
    with pytest.warns(UserWarning, match="X-07"):
        model = CostModel(net, candidates=cands)
    assert "X-07" not in model.fixes
    assert model.snap_failures == [dict(id="X-07", category="crossing",
                                        reason="only one curb end is within 15 m of a street")]
    with pytest.warns(UserWarning, match="X-07"):
        r = optimize(net, buildings, cands, n_draws=0, n_cost_draws=0)
    for t in r.budgets:
        assert "X-07" not in t.wasl_selected and "X-07" not in t.naive_selected
    row = next(x for x in r.corridor_ranking if x["id"] == "X-07")
    assert row["audit_pass"] is True and row["bundle_rank"] is None
    assert row["note"] == "excluded: only one curb end is within 15 m of a street"


def test_every_kind_of_snap_failure_has_a_reason(city, tmp_path):
    lon, lat = wgs(city, -550, 150)                       # mid-block: no street within 15 m
    off = dict(subtype="t", title="t", cost_egp=1, lat=lat, lon=lon, audit_pass=True,
               audit_evidence="", civil_spec="", target_funder="")
    lost = [
        dict(off, id="X-98", category="crossing", coords_wgs84=[[lon, lat], [lon, lat]]),
        dict(off, id="SH-98", category="shade", coords_wgs84=[[lon, lat], wgs(city, -560, 160)]),
        dict(off, id="M-98", category="micromobility", coords_wgs84=[]),
        dict(off, id="M-97", category="micromobility", lat=wgs(city, 0, 1000)[1],
             lon=wgs(city, 0, 1000)[0], coords_wgs84=[wgs(city, 0, 1000), [lon, lat]]),
        dict(off, id="G-98", category="gate", compound_id="C-01"),
        dict(off, id="G-97", category="gate", lat=wgs(city, 600, 94)[1],
             lon=wgs(city, 600, 94)[0]),                  # snaps, but no compound_id
    ]
    d = write_city(city, tmp_path, lost)
    with pytest.warns(UserWarning):
        model = CostModel(load_network(d), candidates=load_candidates(d))
    reasons = {f["id"]: f["reason"] for f in model.snap_failures}
    assert reasons == {
        "X-98": "neither curb end is within 15 m of a street",
        "SH-98": "no street runs along its line (within 15 m)",
        "M-98": "the dock is more than 15 m from any street",
        "M-97": "the connector's ends don't land on two street nodes",
        "G-98": "the wall opening is more than 15 m from any street",
        "G-97": "no compound_id",
    }
    assert not set(reasons) & set(model.fixes)


def test_compound_gaps(net, buildings):
    from wasl.demand import compound_gaps
    assert compound_gaps(net, buildings) == []
    assert "no compound_id column" in compound_gaps(net, buildings.drop(columns="compound_id"))[0]
    nobody = buildings.assign(compound_id=None)
    assert "no building has a compound_id" in compound_gaps(net, nobody)[0]
    elsewhere = buildings.assign(compound_id=buildings["compound_id"].replace("C-01", "C-02"))
    assert "C-02" in compound_gaps(net, elsewhere)[0]
    no_ids = copy.copy(net)
    no_ids.gate_compound = None
    assert "carries a compound_id" in compound_gaps(no_ids, buildings)[0]


# --- Chunk 5: a route counts as scooter if it uses the ride layer anywhere ---------

def test_walk_ride_walk_between_two_docks_counts_as_scooter():
    # Walk layer 0-1-2-3-4 (0 = station); the 1-2-3 stretch is slow on foot. The
    # ride layer (node + 5) has one quick street 6-8, reached by docks at 1 and 3.
    # The ride-layer station twin (5) is isolated, so no route can START riding.
    n = 5
    u = [0, 1, 2, 3, 6, 1, 3]
    v = [1, 2, 3, 4, 8, 6, 8]
    w = [1, 10, 10, 1, 1, 0.5, 0.5]
    r = shortest_tree(2 * n, u, v, w, [False] * 7, [0, n], n_walk=n, count_jaywalks=False)
    assert r.time[4] == pytest.approx(1 + 0.5 + 1 + 0.5 + 1)
    assert r.path(4) == [4, 3, 8, 6, 1, 0]                   # walk, ride, walk
    assert r.via_scooter.tolist() == [False, False, False, True, True]


def test_single_layer_never_counts_as_scooter():
    r = shortest_tree(3, [0, 1], [1, 2], [1, 1], [False, False], [0], n_walk=3)
    assert not r.via_scooter.any()


def test_walk_across_then_ride_between_docks_on_the_synthetic_city(city, tmp_path):
    # Without X-01 the ride layer can't leave the station northwards (the arterial
    # is no place for a scooter). With a dock M-02 at the north curb, a captive
    # rider walks across, rides north and through M-01's connector, and walks
    # home from M-01: the route starts AND ends on foot, but it scoots.
    lon, lat = wgs(city, 0, 80)
    m02 = dict(id="M-02", category="micromobility", subtype="t", title="t", cost_egp=1,
               lat=lat, lon=lon, coords_wgs84=[], audit_pass=True, audit_evidence="",
               civil_spec="", target_funder="")
    d = write_city(city, tmp_path, [m02])
    net = load_network(d)
    model = CostModel(net, candidates=load_candidates(d))
    route = model.route_times("captive", "08:00", model.overrides(["M-01", "M-02"]))
    home = node_at(net, 0, 1200)
    path = route.path(home)
    assert path[-1] == net.station                            # ends on foot at the station
    assert any(i >= net.n_nodes for i in path)                # ...but rode in between
    assert route.via_scooter[home]


# --- Chunk 6: exact edges, and no crash on an empty graph ----------------------------

def test_route_knows_which_parallel_link_it_used(net, model):
    # At x = 0 the jaywalk and X-01's new crossing join the same two nodes. A
    # captive rider takes the jaywalk with no fixes, and X-01 once it's built
    # (a 0.4 min signal beats waiting 1.5 min for a gap).
    a, b = node_at(net, 0, 20), node_at(net, 0, 80)
    before = model.route_times("captive", "08:00")
    assert net.crossing_type[before.edge_between(a, b)] == "jaywalk"
    fixes = model.overrides(["X-01"])
    after = model.route_times("captive", "08:00", fixes)
    e = after.edge_between(a, b)
    assert e >= net.n_edges and model.link(fixes, e)[1] == "X-01"
    # FB-01 and its jaywalk: choice riders never jaywalk, so the footbridge.
    choice = model.route_times("choice", "08:00")
    fb = choice.edge_between(node_at(net, -800, 20), node_at(net, -800, 80))
    assert net.crossing_type[fb] == "footbridge"
    with pytest.raises(KeyError):
        before.edge_between(a, node_at(net, 0, 1200))         # not joined at all


def test_connector_route_draws_the_footbridge_not_the_jaywalk(city, tmp_path):
    # A dock on the north carriageway at FB-01: choice riders walk over the bridge,
    # whose stairs reach out to x = -810. Drawing "whatever joins these two nodes"
    # would draw the straight jaywalk at x = -800 instead.
    from wasl.optimizer import connector_routes
    lon, lat = wgs(city, -800, 80)
    m03 = dict(id="M-03", category="micromobility", subtype="t", title="t", cost_egp=1,
               lat=lat, lon=lon, coords_wgs84=[], audit_pass=True, audit_evidence="",
               civil_spec="", target_funder="")
    d = write_city(city, tmp_path, [m03])
    net = load_network(d)
    (route,) = connector_routes(CostModel(net, candidates=load_candidates(d)), ["M-03"])
    assert route["properties"]["mode"] == "walk" and route["properties"]["via"] is None
    to_utm = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    sx, sy = net.xy[net.station]
    xs = [round(to_utm.transform(lon, lat)[0] - sx) for lon, lat in
          route["geometry"]["coordinates"]]
    assert -810 in xs


def test_connector_via_names_the_new_crossing(model):
    from wasl.optimizer import connector_routes
    (route,) = connector_routes(model, ["X-01", "M-01"])
    assert route["properties"]["via"] == "X-01"


def test_shortest_tree_with_no_edges_left():
    r = shortest_tree(3, [], [], [], [], [0], n_walk=3)
    assert r.time.tolist() == [0, np.inf, np.inf]
    assert r.jaywalks.tolist() == [0, -1, -1]
    assert not r.via_scooter.any() and r.path(2) == [2]
    two = shortest_tree(6, [], [], [], [], [0, 3], n_walk=3, count_jaywalks=False)
    assert two.time.tolist() == [0, np.inf, np.inf] and two.jaywalks is None


def test_dock_connector_is_scored_along_its_street_path(city, tmp_path):
    # The sweep saves a connector's ends in coords_wgs84 and its full street path in
    # connector_wgs84. The engine must score the path: the straight line between the
    # ends cuts across blocks and was about half as long on real Narges data.
    m01 = next(c for c in city.candidates["candidates"] if c["id"] == "M-01")
    a, b = m01["coords_wgs84"][0], m01["coords_wgs84"][-1]
    to_utm = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    (ax, ay), (bx, by) = to_utm.transform(*a), to_utm.transform(*b)
    mx, my = (ax + bx) / 2 + 300, (ay + by) / 2              # a 300 m detour off the straight line
    detour = [a, list(_TO_WGS.transform(mx, my)), b]
    m05 = dict(m01, id="M-05", connector_wgs84=detour)
    d = write_city(city, tmp_path, [m05])
    model = CostModel(load_network(d), candidates=load_candidates(d))
    straight = model.overrides(["M-01"]).connectors[0]["length"]
    on_street = model.overrides(["M-05"]).connectors[0]["length"]
    expected = LineString([(ax, ay), (mx, my), (bx, by)]).length
    assert on_street == pytest.approx(expected, rel=1e-3)
    assert on_street > straight + 100
